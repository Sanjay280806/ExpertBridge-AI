"""The language of an answer (slice 7.6).

A person chooses a language in their profile, or leaves it on "auto": then the answer is in the
language of the question. The script of the letters decides, which is a fixed rule that works
without a model. A question in Latin letters counts as English here, and gets no extra note, so
answers to English questions are exactly as before.

The fixed safety rules (safety.py) look for English words. For other languages the model's own
judgement of risk remains, which is one more reason to keep the advice to ask a mentor.
"""

from typing import Literal

Language = Literal["en", "hi", "ta"]

NAMES: dict[str, str] = {"en": "English", "hi": "Hindi", "ta": "Tamil"}

# The Unicode blocks of the scripts.
_SCRIPTS: dict[str, tuple[int, int]] = {"hi": (0x0900, 0x097F), "ta": (0x0B80, 0x0BFF)}

INSUFFICIENT_EVIDENCE: dict[str, str] = {
    "hi": (
        "इसका भरोसेमंद उत्तर देने के लिए मुझे कंपनी की पर्याप्त स्वीकृत जानकारी नहीं मिली, इसलिए मैं "
        "अनुमान नहीं लगाऊँगा।\n\nकोई वरिष्ठ सहकर्मी इसमें मदद कर सकते हैं, या आप प्रश्न को दूसरे "
        "शब्दों में पूछ सकते हैं।"
    ),
    "ta": (
        "இதற்கு நம்பகமாகப் பதிலளிக்கப் போதுமான அங்கீகரிக்கப்பட்ட நிறுவனத் தகவல் கிடைக்கவில்லை, "
        "எனவே நான் ஊகிக்க மாட்டேன்.\n\nஒரு மூத்த பணியாளர் இதில் உதவலாம், அல்லது கேள்வியை வேறு "
        "விதமாகக் கேட்டுப் பார்க்கலாம்."
    ),
}
NEEDS_DETAIL: dict[str, str] = {
    "hi": "इसका भरोसेमंद उत्तर देने से पहले मुझे थोड़ी और जानकारी चाहिए।",
    "ta": "இதற்கு நம்பகமாகப் பதிலளிக்க இன்னும் சில விவரங்கள் தேவை.",
}


def of_question(text: str) -> Language:
    """The script with the most letters, if it makes up a good part of the text. A question in
    Hindi is full of Latin words such as "git" and "deploy"."""
    letters = [ord(char) for char in text if char.isalpha() or ord(char) > 0x0900]
    if not letters:
        return "en"
    counts = {
        code: sum(first <= char <= last for char in letters)
        for code, (first, last) in _SCRIPTS.items()
    }
    best = max(counts, key=lambda code: counts[code])
    return best if counts[best] >= 0.2 * len(letters) else "en"  # type: ignore[return-value]


def for_answer(choice: str, question: str) -> Language:
    return of_question(question) if choice not in NAMES else choice  # type: ignore[return-value]


def note(choice: str, question: str) -> str:
    """Told to the model beside the question. Empty when the language needs no word."""
    wanted = for_answer(choice, question)
    if wanted == "en" and of_question(question) == "en":
        return ""
    return (
        f"Write every text of the reply in {NAMES[wanted]}, also when the documents or earlier "
        "answers are in another language. Keep commands, code, file names, product names and "
        'source IDs such as [S1] unchanged, and keep the values of "evidence_status", '
        '"risk_level" and "category" exactly as the schema lists them.'
    )
