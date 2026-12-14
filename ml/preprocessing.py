"""Text cleaning, URL article extraction, and image OCR extraction utilities."""

from __future__ import annotations

import ipaddress
import os
import re
import subprocess
import tempfile
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

URL_PATTERN = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
WHITESPACE_PATTERN = re.compile(r"\s+")
ZERO_WIDTH_PATTERN = re.compile(r"[\u200b\u200c\u200d\ufeff]")


class _ReadableHTMLParser(HTMLParser):
    """Lightweight HTML parser extracting title, headings, and paragraph text."""

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._capture_tag: str | None = None
        self.title_parts: list[str] = []
        self.body_parts: list[str] = []
        self.meta_descriptions: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        if tag_lower in {"script", "style", "noscript", "svg", "footer", "nav"}:
            self._skip_depth += 1
            return
        if tag_lower == "meta":
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            if attr_map.get("name", "").lower() in {"description", "og:description"} or attr_map.get("property", "").lower() in {"og:title", "og:description"}:
                content = attr_map.get("content", "").strip()
                if content:
                    self.meta_descriptions.append(content)
        if self._skip_depth == 0 and tag_lower in {"title", "h1", "h2", "p", "article"}:
            self._capture_tag = tag_lower

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if tag_lower in {"script", "style", "noscript", "svg", "footer", "nav"} and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if self._capture_tag == tag_lower:
            self._capture_tag = None

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        text = data.strip()
        if not text:
            return
        if self._capture_tag == "title":
            self.title_parts.append(text)
        elif self._capture_tag in {"h1", "h2", "p", "article"}:
            self.body_parts.append(text)


def clean_text(text: str) -> str:
    """
    Normalize and clean multilingual text (English, Hindi, Gujarati, Hinglish).
    Preserves Devanagari and Gujarati Unicode scripts while removing URLs and excess noise.
    """
    if not text:
        return ""
    cleaned = unicodedata.normalize("NFC", text)
    cleaned = ZERO_WIDTH_PATTERN.sub("", cleaned)
    cleaned = URL_PATTERN.sub(" ", cleaned)
    # Remove noisy control characters while keeping letters, digits, marks, and basic punctuation
    cleaned = "".join(
        ch for ch in cleaned
        if unicodedata.category(ch)[0] in {"L", "N", "M", "Z"} or ch in ".,!?;:'\"()-/%*"
    )
    cleaned = WHITESPACE_PATTERN.sub(" ", cleaned).strip()
    return cleaned


def _is_safe_public_url(url: str) -> bool:
    """Validate URL scheme and reject private/loopback IP literals."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    hostname = parsed.hostname or ""
    if hostname.lower() in {"localhost", "127.0.0.1", "::1"}:
        return False
    try:
        ip = ipaddress.ip_address(hostname)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return False
    except ValueError:
        pass
    return True


def extract_text_from_url(url: str, timeout: int = 10) -> dict[str, Any]:
    """Fetch an article URL using Requests and extract headline/body text."""
    url = (url or "").strip()
    if not _is_safe_public_url(url):
        raise ValueError("Invalid or unsupported URL. Please enter a valid public http(s) URL.")

    headers = {
        "User-Agent": "FactMatchIndia/1.0 (+https://github.com/factmatch-india)"
    }
    resp = requests.get(url, headers=headers, timeout=timeout)
    resp.raise_for_status()

    content_type = resp.headers.get("Content-Type", "").lower()
    if "html" not in content_type and "text" not in content_type:
        raise ValueError(f"URL returned non-text content type: {content_type}")

    parser = _ReadableHTMLParser()
    parser.feed(resp.text[:250_000])

    segments: list[str] = []
    if parser.title_parts:
        segments.append(" ".join(parser.title_parts))
    if parser.meta_descriptions:
        segments.append(parser.meta_descriptions[0])
    if parser.body_parts:
        segments.append(" ".join(parser.body_parts[:8]))

    combined = clean_text(" ".join(segments))
    if len(combined) < 10:
        raise ValueError("Could not extract sufficient readable news text from the provided URL.")

    return {
        "extracted_text": combined[:2000],
        "title": " ".join(parser.title_parts).strip(),
        "url": url,
    }


def _extract_png_text_chunks(image_bytes: bytes) -> str:
    """Inspect standard PNG tEXt metadata chunks if present."""
    if not image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return ""
    idx = 8
    texts: list[str] = []
    while idx + 8 <= len(image_bytes):
        length = int.from_bytes(image_bytes[idx:idx + 4], "big")
        chunk_type = image_bytes[idx + 4:idx + 8]
        data_start = idx + 8
        data_end = data_start + length
        if data_end + 4 > len(image_bytes):
            break
        if chunk_type == b"tEXt":
            raw = image_bytes[data_start:data_end]
            if b"\x00" in raw:
                _, val = raw.split(b"\x00", 1)
                decoded = val.decode("utf-8", errors="ignore").strip()
                if decoded:
                    texts.append(decoded)
        idx = data_end + 4
    return " ".join(texts).strip()


MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB upload safety limit


def _has_valid_image_header(image_bytes: bytes, suffix: str) -> bool:
    """Validate basic image file magic bytes matching the declared extension."""
    if suffix == ".png":
        return image_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    if suffix in {".jpg", ".jpeg"}:
        return image_bytes.startswith(b"\xff\xd8\xff")
    if suffix == ".bmp":
        return image_bytes.startswith(b"BM")
    if suffix == ".webp":
        return len(image_bytes) >= 12 and image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP"
    if suffix == ".tiff":
        return image_bytes.startswith((b"II*\x00", b"MM\x00*"))
    return False


def extract_text_from_image(image_bytes: bytes, filename: str = "upload.png") -> dict[str, Any]:
    """
    Extract text from an uploaded image.
    Uses Windows built-in WinRT OCR when running on Windows, with PNG text-chunk inspection fallback.
    On Linux/Vercel, Windows.Media.Ocr is unavailable and PNG metadata fallback is used safely.
    """
    if not image_bytes:
        raise ValueError("Uploaded image file is empty.")

    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Uploaded image exceeds the 5 MB size limit. Please upload a smaller image.")

    suffix = Path(filename or "upload.png").suffix.lower()
    if suffix not in {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tiff"}:
        raise ValueError("Unsupported image format. Please upload PNG, JPG, JPEG, BMP, WEBP, or TIFF.")

    if not _has_valid_image_header(image_bytes, suffix):
        raise ValueError("Invalid or corrupted image file header. Please upload a valid PNG or JPEG image.")

    # Attempt Windows.Media.Ocr on Windows
    if os.name == "nt":
        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(image_bytes)
                tmp_path = tmp.name

            ps_script = (
                "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
                "$null = [Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]; "
                "$null = [Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]; "
                "$null = [Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]; "
                "$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]; "
                "Function Await($WinRtTask, $ResultType) { $netTask = $asTaskGeneric.MakeGenericMethod($ResultType).Invoke($null, @($WinRtTask)); $netTask.Wait(-1) | Out-Null; $netTask.Result }; "
                f"$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync('{tmp_path}')) ([Windows.Storage.StorageFile]); "
                "$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream]); "
                "$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder]); "
                "$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap]); "
                "$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages(); "
                "if ($null -eq $engine) { exit 2 }; "
                "$ocrResult = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult]); "
                "Write-Output $ocrResult.Text"
            )
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                extracted = clean_text(proc.stdout.strip())
                if extracted:
                    return {
                        "extracted_text": extracted,
                        "method": "Windows.Media.Ocr",
                        "ocr_available": True,
                    }
        except Exception:
            pass
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    # Fallback: check embedded PNG tEXt metadata if present
    meta_text = clean_text(_extract_png_text_chunks(image_bytes))
    if meta_text:
        return {
            "extracted_text": meta_text,
            "method": "PNG Metadata",
            "ocr_available": True,
        }

    if os.name != "nt":
        raise ValueError(
            "Optical text extraction (Windows OCR) is unavailable on this Linux serverless environment, "
            "and no embedded text metadata was found in the image. Please paste the claim text or article URL instead."
        )

    raise ValueError(
        "No readable text could be extracted from the uploaded image. "
        "Please upload a clearer screenshot containing legible news text or paste the claim text directly."
    )
