"""Supporting Claim vs. Not-a-Claim classifier using scikit-learn TF-IDF and Logistic Regression.

IMPORTANT: This classifier ONLY predicts whether input text contains a checkable factual claim
or is non-claim conversational/opinion text. It MUST NOT decide whether a claim is true or false.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_recall_fscore_support
from sklearn.pipeline import FeatureUnion, Pipeline

from ml.preprocessing import clean_text

# Curated multilingual training samples (1 = Claim, 0 = Not a Claim)
_TRAINING_DATA: list[tuple[str, int]] = [
    # English Claims
    ("RBI has announced that Rs 500 notes without the star symbol will be discontinued next month.", 1),
    ("Drinking warm lemon water with baking soda cures cancer within two weeks.", 1),
    ("The Government of India is offering free laptops to all students through a registration link.", 1),
    ("Aadhaar cards not updated online this week will be permanently deactivated.", 1),
    ("Election Commission EVMs are connected to Bluetooth and WiFi networks.", 1),
    ("India Meteorological Department warned of a Category 5 super cyclone hitting Mumbai tomorrow.", 1),
    ("NHAI announced toll travel will be free for all private cars starting next year.", 1),
    ("UNESCO declared Jana Gana Mana the best national anthem in the world.", 1),
    ("Indian Railways restored 50 percent senior citizen concession for all AC classes.", 1),
    ("UPI transfers above Rs 2000 now carry an 18 percent GST deduction from the sender.", 1),
    ("WHO confirmed that garlic soup prevents viral infections completely.", 1),
    ("TRAI issued a rule charging Rs 500 monthly penalty for having two SIM cards.", 1),
    ("CBSE announced that Class 10 and 12 board exams are cancelled nationwide.", 1),
    ("The Supreme Court passed an order banning cash withdrawals above ten thousand rupees.", 1),
    ("Drinking cow urine cures diabetes and heart blockages according to a new study.", 1),
    ("Petrol prices will drop to 40 rupees per litre from midnight tonight.", 1),
    ("The municipal corporation postponed the local tournament due to heavy monsoon rainfall.", 1),
    ("The city library announced extended evening hours until 10 PM on all weekdays.", 1),
    ("Space scientists discovered water ice deposits near the lunar south pole.", 1),
    ("The state transport department introduced electric buses on twenty new city routes.", 1),
    ("Finance Ministry issued a circular revising tax filing deadlines for salaried individuals.", 1),
    # Hindi Claims
    ("आरबीआई ने ऐलान किया है कि बिना स्टार वाले 500 रुपये के नोट अगले महीने से बंद हो जाएंगे।", 1),
    ("सरकार पीएम फ्री लैपटॉप योजना के तहत सभी छात्रों को मुफ्त लैपटॉप दे रही है।", 1),
    ("गर्म पानी में नींबू और बेकिंग सोडा पीने से कैंसर जड़ से ठीक हो जाता है।", 1),
    ("व्हाट्सएप पर तीन लाल टिक आने का मतलब है कि सरकार आपके कॉल रिकॉर्ड कर रही है।", 1),
    ("24 घंटे में पैन आधार से लिंक न करने पर बैंक खाता फ्रीज हो जाएगा।", 1),
    ("भारतीय रेल ने बिना टिकट यात्रा पर जुर्माना घटाकर 50 रुपये कर दिया है।", 1),
    ("चुनाव आयोग की ईवीएम मशीनें इंटरनेट से जुड़ी होती हैं और हैक हो सकती हैं।", 1),
    ("भारत में यूपीआई से दो हजार से ज्यादा भेजने पर 18 प्रतिशत टैक्स कटेगा।", 1),
    ("आयुष्मान भारत योजना के तहत परिवार को पांच लाख रुपये तक का मुफ्त इलाज मिलता है।", 1),
    ("केंद्र सरकार हर बेरोजगार नागरिक के खाते में हर महीने पांच हजार रुपये जमा कर रही है।", 1),
    # Gujarati Claims
    ("આરબીઆઈએ જાહેરાત કરી છે કે સ્ટાર ચિહ્ન વગરની 500 રૂપિયાની નોટો બંધ થઈ જશે.", 1),
    ("સરકાર દ્વારા તમામ વિદ્યાર્થીઓને મફત લેપટોપ આપવામાં આવી રહ્યા છે.", 1),
    ("ગરમ પાણીમાં લીંબુ અને ખાવાનો સોડા પીવાથી કેન્સર સંપૂર્ણપણે મટી જાય છે.", 1),
    ("વોટ્સએપ પર ત્રણ લાલ ટિક દેખાય તો સરકાર તમારા મેસેજ વાંચી રહી છે.", 1),
    ("ગુજરાતના દરિયાકાંઠે આવતીકાલે કેટેગરી 5 નું વાવાઝોડું ત્રાટકશે.", 1),
    ("UPI દ્વારા 2000 રૂપિયાથી વધુ ટ્રાન્સફર કરવા પર 18 ટકા GST લાગશે.", 1),
    ("24 કલાકમાં આધાર પાન લિંક નહીં કરો તો બેંક ખાતું બંધ થઈ જશે.", 1),
    # Hinglish Claims
    ("RBI ne bola hai ki bina star wali 500 ki note agle mahine se band ho jayegi.", 1),
    ("Government sabhi students ko free laptop de rahi hai WhatsApp link se apply karo.", 1),
    ("Garam paani mein nimbu aur baking soda peene se cancer theek ho jata hai.", 1),
    ("WhatsApp par 3 red ticks aane ka matlab hai ki sarkar aapki chats record kar rahi hai.", 1),
    ("Aaj raat tak KYC update nahi kiya toh bank account aur UPI block ho jayega.", 1),
    ("UPI se 2000 rupaye se zyada bhejne par 18 percent GST charge katega.", 1),
    ("Board exam cancel ho gaye hain aur sabko bina exam diye pass kiya jayega.", 1),
    ("TRAI ne bola hai ki do SIM card rakhne par har mahine 500 rupaye fine lagega.", 1),
    # Non-Claims (Greetings, Opinions, Questions, Conversational)
    ("Hello, how are you doing today?", 0),
    ("Good morning everyone, have a wonderful day ahead!", 0),
    ("I think masala dosa is the best breakfast in the world.", 0),
    ("What is the weather like in Ahmedabad today?", 0),
    ("Please help me understand how this website works.", 0),
    ("Thank you so much for your quick reply and support.", 0),
    ("Can you recommend a good movie to watch this weekend?", 0),
    ("I really love Indian classical music and cricket.", 0),
    ("Hi there, testing this application right now.", 0),
    ("Wow, that sunset looks absolutely amazing today!", 0),
    ("Let us meet at the office cafeteria around 4 PM.", 0),
    ("Why is traffic so heavy on Monday mornings?", 0),
    ("नमस्ते, आप कैसे हैं और आज क्या कर रहे हैं?", 0),
    ("सुप्रभात मित्रों, आपका दिन शुभ हो।", 0),
    ("मुझे क्रिकेट देखना बहुत पसंद है।", 0),
    ("कृपया बताएं कि यह वेबसाइट कैसे काम करती है?", 0),
    ("धन्यवाद, आपकी जानकारी बहुत अच्छी लगी।", 0),
    ("શુભ સવાર મિત્રો, આજે કેમ છો?", 0),
    ("મને ગુજરાતી ભોજન ખૂબ જ ગમે છે.", 0),
    ("આજે હવામાન કેવું છે અમદાવાદમાં?", 0),
    ("આભાર તમારી મદદ માટે.", 0),
    ("Hello bhai kaise ho sab badhiya hai na?", 0),
    ("Good morning dost aaj chai peene chalein kya?", 0),
    ("Mujhe lagta hai aaj ki match bahut exciting hogi.", 0),
    ("Kya aap mujhe bata sakte ho ki yeh app kaise use karte hain?", 0),
    ("Bahut badhiya kaam kiya hai aapne thank you.", 0),
]


@dataclass
class ClaimPrediction:
    is_claim: bool
    label: str
    confidence: float


class ClaimClassifier:
    """TF-IDF + Logistic Regression binary classifier for Claim vs. Not-a-Claim."""

    def __init__(self) -> None:
        self.pipeline: Pipeline = Pipeline(
            [
                (
                    "features",
                    FeatureUnion(
                        [
                            ("word_tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
                            ("char_tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)),
                        ]
                    ),
                ),
                (
                    "clf",
                    LogisticRegression(max_iter=1000, C=2.0, class_weight="balanced", random_state=42),
                ),
            ]
        )
        self._is_trained = False
        self.train_default()

    def train_default(self) -> None:
        """Fit the supporting classifier on the curated multilingual claim/non-claim dataset."""
        texts = [clean_text(t) for t, _ in _TRAINING_DATA]
        labels = [y for _, y in _TRAINING_DATA]
        self.pipeline.fit(texts, labels)
        self._is_trained = True

    def predict(self, text: str) -> ClaimPrediction:
        """Predict whether the given text looks like a factual claim or non-claim input."""
        cleaned = clean_text(text)
        if not cleaned or len(cleaned.split()) < 3:
            return ClaimPrediction(is_claim=False, label="Not a Claim", confidence=0.85)

        proba = self.pipeline.predict_proba([cleaned])[0]
        claim_prob = float(proba[1])
        is_claim = claim_prob >= 0.45
        confidence = claim_prob if is_claim else float(proba[0])
        return ClaimPrediction(
            is_claim=is_claim,
            label="Claim" if is_claim else "Not a Claim",
            confidence=round(confidence, 4),
        )

    def evaluate(self, samples: list[tuple[str, int]]) -> dict[str, float]:
        """Evaluate the classifier on labeled (text, is_claim) pairs using precision, recall, and macro-F1."""
        texts = [clean_text(t) for t, _ in samples]
        y_true = [y for _, y in samples]
        y_pred = [1 if self.predict(t).is_claim else 0 for t in texts]
        precision, recall, macro_f1, _ = precision_recall_fscore_support(
            y_true, y_pred, average="macro", zero_division=0
        )
        return {
            "precision": round(float(precision), 4),
            "recall": round(float(recall), 4),
            "macro_f1": round(float(macro_f1), 4),
        }

    @property
    def is_ready(self) -> bool:
        return self._is_trained
