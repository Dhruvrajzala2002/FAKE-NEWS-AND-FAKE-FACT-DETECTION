"""Tests for ML preprocessing, language detection, claim classification, similarity, and evaluation."""

import numpy as np

import collector
from ml.claim_classifier import ClaimClassifier
from ml.evaluation import evaluate_retrieval
from ml.language_detection import detect_language
from ml.pipeline import FactMatchPipeline, NO_MATCH_MESSAGE
from ml.preprocessing import clean_text
from ml.similarity import cosine_similarity_matrix


def test_text_cleaning_multilingual():
    raw = "Check this link https://fake.example.com/123   आरबीआई ने\u200b 500 के नोट   बंद किए!!"
    cleaned = clean_text(raw)
    assert "https://" not in cleaned
    assert "\u200b" not in cleaned
    assert "आरबीआई ने 500 के नोट बंद किए!!" in cleaned


def test_language_detection_all_supported_languages():
    assert detect_language("RBI announced new banking guidelines today.")["language"] == "English"
    assert detect_language("आरबीआई ने 500 रुपये के नोटों के बारे में बयान जारी किया।")["language"] == "Hindi"
    assert detect_language("આરબીઆઈએ 500 રૂપિયાની નોટો અંગે સ્પષ્ટતા કરી છે.")["language"] == "Gujarati"
    assert detect_language("RBI ne bola hai ki bina star wali 500 ki note band ho jayegi")["language"] == "Hinglish"

    # Explicit user selection overrides auto detection
    override = detect_language("Hello world", user_selected="Hinglish")
    assert override["language"] == "Hinglish"
    assert override["source"] == "user_selected"


def test_claim_classifier_metrics_and_behavior():
    clf = ClaimClassifier()
    test_samples = [
        ("RBI discontinued Rs 500 notes without star mark from next week.", 1),
        ("Government is distributing free laptops to college students via WhatsApp.", 1),
        ("गर्म पानी और नींबू से कैंसर ठीक हो जाता है।", 1),
        ("આરબીઆઈએ 500 ની નોટો બંધ કરી દીધી છે.", 1),
        ("UPI se 2000 rupaye bhejne par 18 percent GST katega.", 1),
        ("Hello, good morning everyone!", 0),
        ("What is the weather like in Mumbai right now?", 0),
        ("नमस्ते कैसे हैं आप आज?", 0),
        ("શુભ સવાર મિત્રો કેમ છો?", 0),
        ("Aaj chai peene chalein kya bhai?", 0),
    ]
    metrics = clf.evaluate(test_samples)
    assert metrics["precision"] >= 0.80
    assert metrics["recall"] >= 0.80
    assert metrics["macro_f1"] >= 0.80


def test_numpy_cosine_similarity():
    corpus = np.array([[1.0, 0.0], [0.0, 1.0], [0.7071, 0.7071]], dtype=np.float32)
    query = np.array([1.0, 0.0], dtype=np.float32)
    scores = cosine_similarity_matrix(corpus, query)
    assert scores.shape == (3,)
    assert scores[0] > 0.99
    assert scores[1] < 0.01
    assert 0.69 < scores[2] < 0.72


def test_retrieval_and_evaluation_metrics():
    df = collector.load_local_dataset("data/sample_factchecks.csv")
    records = []
    for idx, row in enumerate(df.to_dict(orient="records"), start=1):
        row["id"] = idx
        records.append(row)

    pipe = FactMatchPipeline(similarity_threshold=0.55)
    indexed = pipe.index_fact_checks(records)
    assert indexed == len(records)

    # Positive queries (paraphrased claims across languages)
    positive_queries = [
        ("RBI announced that 500 rupee notes without a star mark are fake and will be discontinued.", 1),
        ("सरकार छात्रों को पीएम फ्री लैपटॉप योजना में मुफ्त लैपटॉप दे रही है लिंक पर क्लिक करें।", 12),
        ("ગરમ પાણીમાં લીંબુ અને બેકિંગ સોડા પીવાથી કેન્સર મટી જાય છે.", 23),
        ("UPI se 2000 rupaye se zyada bhejne par 18 percent GST charge katega.", 33),
    ]
    # Unrelated negative queries
    negative_queries = [
        "Local municipal cricket tournament postponed due to heavy monsoon rain in Pune.",
        "Space telescope captured new infrared images of a distant spiral galaxy.",
        "Software engineering team released a minor patch for the payroll database.",
    ]

    metrics = evaluate_retrieval(
        search_fn=lambda q: pipe.retriever.search(q, top_k=5),
        positive_queries=positive_queries,
        negative_queries=negative_queries,
    )
    assert metrics["recall_at_1"] >= 0.75
    assert metrics["recall_at_5"] == 1.0
    assert metrics["mrr"] >= 0.80
    assert metrics["false_match_rate"] == 0.0

    # Verify explicit no-match behavior for a factual claim without an indexed fact-check
    no_match_res = pipe.run(text=negative_queries[0])
    assert no_match_res["match_status"] == "No Match"
    assert no_match_res["matched_fact_check"] is None
    assert NO_MATCH_MESSAGE in no_match_res["message"]

    # Verify non-claim conversational input is flagged without deciding truth
    non_claim_res = pipe.run(text="Hello good morning everyone, how are you doing?")
    assert non_claim_res["match_status"] == "Not a Claim"
    assert non_claim_res["is_claim"] is False
    assert NO_MATCH_MESSAGE in non_claim_res["message"]


def test_serverless_lexical_fallback_mode(monkeypatch):
    import ml.embeddings as emb_mod

    monkeypatch.setattr(emb_mod, "SentenceTransformer", None)
    monkeypatch.delenv("HF_API_TOKEN", raising=False)

    df = collector.load_local_dataset("data/sample_factchecks.csv")
    records = []
    for idx, row in enumerate(df.to_dict(orient="records"), start=1):
        row["id"] = idx
        records.append(row)

    pipe = FactMatchPipeline()
    assert pipe.embedder.backend_mode == "tfidf-lexical-fallback"
    assert pipe.index_fact_checks(records) == len(records)
    assert pipe.retriever.dense_available is False

    matched = pipe.run(
        text="RBI has announced that Rs 500 notes without the star symbol are fake and discontinued."
    )
    assert matched["match_status"] == "Matched"
    assert matched["matched_fact_check"]["fact_check_id"] == 1

    unmatched = pipe.run(
        text="Local municipal cricket tournament postponed due to heavy monsoon rain in Pune."
    )
    assert unmatched["match_status"] == "No Match"
