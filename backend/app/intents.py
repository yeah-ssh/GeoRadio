"""Fast-path intent classifier (no LLM, ~0 ms) for en / hi / kn / ta, incl. romanised & code-mixed.

Latin-script keywords match on word boundaries; Indic-script keywords match as substrings
(Indic words take suffixes, e.g. ಆಫೀಸ್‌ಗೆ, so substring is the right call there).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

YES = ["yes", "yeah", "yep", "yup", "ok", "okay", "sure", "haan", "han", "haa", "ha", "theek", "thik",
       "chalo", "kar do", "switch", "go ahead", "do it", "haudu", "sari", "aamaa", "aama", "seri",
       "हाँ", "हां", "हा", "ठीक", "चलो", "कर दो", "ಹೌದು", "ಸರಿ", "ಓಕೆ", "ஆமா", "சரி", "ஓகே", "ஆமாம்"]
NO = ["no", "nope", "nah", "nahi", "nahin", "mat", "rehne do", "don't", "dont", "beda", "illa", "vendaam",
      "vendam", "venda", "नहीं", "नही", "मत", "रहने दो", "ಬೇಡ", "ಇಲ್ಲ", "வேண்டாம்", "வேணாம்", "இல்ல"]

INTENTS: list[tuple[str, list[str]]] = [
    ("profile", ["what do you know about me", "about me", "mere baare", "mere bare", "मेरे बारे",
                 "ನನ್ನ ಬಗ್ಗೆ", "என்னை பத்தி", "என்ன பத்தி", "என்னைப் பற்றி"]),
    ("dislike", ["don't like", "dont like", "do not like", "hate", "less of", "less like this", "no more",
                 "not interested", "pasand nahi", "pasand nahin", "पसंद नहीं", "ಇಷ್ಟ ಇಲ್ಲ", "ಬೇಡ ಈ",
                 "பிடிக்காது", "பிடிக்கல"]),
    ("like", ["i like", "i love", "more of", "more like this", "pasand hai", "pasand", "पसंद", "ಇಷ್ಟ",
              "பிடிக்கும்"]),
    ("music_only", ["just music", "only music", "sirf music", "sirf gaana", "sirf gaane", "stop talking",
                    "chup", "सिर्फ़ म्यूज़िक", "सिर्फ म्यूजिक", "सिर्फ गाना", "चुप", "ಬರೀ ಮ್ಯೂಸಿಕ್",
                    "ಸುಮ್ಮನಿರು", "மியூசிக் மட்டும்", "பேசாத"]),
    ("talk_on", ["talk to me", "give me updates", "baat karo", "बात करो", "ಮಾತಾಡು", "பேசு"]),
    ("lighter", ["lighter", "something light", "light", "chill", "calm", "relax", "soft", "halka",
                 "हल्का", "ಹಗುರ", "ಲೈಟ್", "லைட்", "அமைதியா"]),
    ("upbeat", ["upbeat", "energetic", "energy", "josh", "party", "dance", "जोश", "ಜೋಷ್", "ஜாலி"]),
    ("skip", ["skip", "next", "change", "agla", "agla wala", "badlo", "बदलो", "अगला", "स्किप",
              "ಮುಂದಿನ", "ಸ್ಕಿಪ್", "ಬದಲಾಯಿಸು", "அடுத்து", "அடுத்தது", "ஸ்கிப்"]),
    ("louder", ["louder", "volume up", "awaaz badhao", "awaz badhao", "आवाज़ बढ़ा", "आवाज बढ़ा",
                "ಸೌಂಡ್ ಜಾಸ್ತಿ", "சவுண்ட் கூட்டு", "சத்தம் கூட்டு"]),
    ("quieter", ["quieter", "volume down", "lower the volume", "awaaz kam", "awaz kam", "आवाज़ कम",
                 "आवाज कम", "ಸೌಂಡ್ ಕಡಿಮೆ", "சவுண்ட் குறை", "சத்தம் குறை"]),
    ("eta", ["how long", "how far", "eta", "reach", "kitna time", "kitni der", "kitna samay", "kab tak",
             "kab pahunch", "pahunchne", "pahuchne", "कितना समय", "कितना टाइम", "कितनी देर", "कब तक",
             "पहुँच", "पहुंच", "ಎಷ್ಟು ಹೊತ್ತು", "ಎಷ್ಟು ಸಮಯ", "ಎಷ್ಟು ಟೈಮ್", "ತಲುಪ", "எவ்வளவு நேரம்",
             "எப்போ போய்", "போய் சேர", "எவ்வளவு டைம்"]),
    ("destination", ["take me to", "go to", "navigate to", "navigate", "le chalo", "jaana hai", "jana hai",
                     "ले चलो", "जाना है", "ಕರ್ಕೊಂಡು ಹೋಗು", "ಹೋಗಬೇಕು", "ಹೋಗೋಣ", "கூட்டிட்டு போ",
                     "போகணும்", "போலாம்"]),
    ("where", ["where am i", "kahan hoon", "kahan hu", "kaha hu", "kahan hain", "कहाँ हूँ", "कहां हूं",
               "कहाँ हूं", "ಎಲ್ಲಿದ್ದೀನಿ", "ಎಲ್ಲಿ ಇದ್ದೀನಿ", "எங்க இருக்கேன்", "எங்கே இருக்கேன்"]),
    ("nearby", []),  # filled by category detection below
    ("traffic", ["traffic", "jam", "ट्रैफ़िक", "ट्रैफिक", "जाम", "ಟ್ರಾಫಿಕ್", "ட்ராஃபிக்", "டிராபிக்"]),
    ("news", ["news", "khabar", "khabren", "khabrein", "samachar", "ख़बर", "खबर", "समाचार", "न्यूज़",
              "न्यूज", "ಸುದ್ದಿ", "ನ್ಯೂಸ್", "செய்தி", "நியூஸ்"]),
]

CATEGORIES: list[tuple[str, list[str]]] = [
    ("fuel", ["petrol", "diesel", "fuel", "pump", "bunk", "पेट्रोल", "ಪೆಟ್ರೋಲ್", "பெட்ரோல்"]),
    ("ev", ["ev charging", "charging station", "charger"]),
    ("atm", ["atm", "एटीएम", "ಎಟಿಎಂ", "ஏடிஎம்"]),
    ("hospital", ["hospital", "clinic", "doctor", "अस्पताल", "हॉस्पिटल", "ಆಸ್ಪತ್ರೆ", "மருத்துவமனை", "ஆஸ்பத்திரி"]),
    ("dosa", ["dosa", "dose", "idli", "vada", "डोसा", "ದೋಸೆ", "ಇಡ್ಲಿ", "தோசை", "இட்லி"]),
    ("tea", ["chai", "tea", "चाय", "ಟೀ", "டீ"]),
    ("coffee", ["coffee", "कॉफ़ी", "कॉफी", "ಕಾಫಿ", "காபி"]),
    ("toilet", ["toilet", "washroom", "restroom", "टॉयलेट", "शौचालय", "ಶೌಚಾಲಯ", "டாய்லெட்", "கழிப்பறை"]),
    ("food", ["food", "eat", "restaurant", "hotel", "khana", "khaana", "खाना", "ಊಟ", "சாப்பாடு"]),
]

TOPICS: list[tuple[str, list[str]]] = [
    ("tech", ["tech", "technology", "startup", "टेक", "टेक्नोलॉजी", "ಟೆಕ್", "டெக்"]),
    ("cricket", ["cricket", "ipl", "match", "sports", "क्रिकेट", "ಕ್ರಿಕೆಟ್", "கிரிக்கெட்"]),
    ("business", ["business", "market", "sensex", "बिज़नेस", "बिजनेस", "ಬಿಸಿನೆಸ್", "பிசினஸ்"]),
    ("movies", ["movie", "movies", "film", "cinema", "bollywood", "फ़िल्म", "फिल्म", "ಸಿನಿಮಾ", "சினிமா", "படம்"]),
    ("food_spots", ["food spots", "restaurants", "eateries"]),
    ("events", ["events", "concerts", "इवेंट"]),
    ("local", ["local", "around here", "this area", "लोकल", "ಸ್ಥಳೀಯ", "உள்ளூர்"]),
]

PLACES: list[tuple[str, list[str]]] = [
    ("office", ["office", "work", "ऑफ़िस", "ऑफिस", "दफ़्तर", "ಆಫೀಸ್", "ಆಫೀಸಿಗೆ", "ஆபீஸ்"]),
    ("home", ["home", "ghar", "घर", "ಮನೆ", "வீடு", "வீட்டுக்கு"]),
]


def _norm(text: str) -> str:
    return " " + re.sub(r"[^\w\s'ऀ-෿]", " ", text.lower()).strip() + " "


def _has(text: str, kw: str) -> bool:
    if kw.isascii():
        return re.search(r"(?<![a-z])" + re.escape(kw) + r"(?![a-z])", text) is not None
    return kw in text


def has_any(text: str, kws: list[str]) -> bool:
    return any(_has(text, k) for k in kws)


def _first(text: str, table) -> Optional[str]:
    for name, kws in table:
        if has_any(text, kws):
            return name
    return None


@dataclass
class Intent:
    name: str
    category: Optional[str] = None
    topic: Optional[str] = None
    place: Optional[str] = None
    query: Optional[str] = None
    slots: dict = field(default_factory=dict)


def yes_no(text: str) -> Optional[bool]:
    t = _norm(text)
    if len(t.split()) > 6:
        return None
    if has_any(t, NO):
        return False
    if has_any(t, YES):
        return True
    return None


DEST_STRIP = re.compile(r"\b(please|take me to|go to|navigate to|navigate|le chalo|jaana hai|jana hai|mujhe|i want to)\b", re.I)


def classify(text: str) -> Optional[Intent]:
    t = _norm(text)
    category = _first(t, CATEGORIES)
    topic = _first(t, TOPICS)
    place = _first(t, PLACES)
    for name, kws in INTENTS:
        if name == "nearby":
            if category:
                return Intent("nearby", category=category)
            continue
        if not has_any(t, kws):
            continue
        if name in ("like", "dislike"):
            if not topic and "this" not in t and "ye" not in t.split() and "यह" not in t and "ये" not in t:
                if name == "like" and category:  # "I like dosa" -> food spots
                    topic = "food_spots"
                elif not topic:
                    continue
            return Intent(name, topic=topic)
        if name == "lighter" and topic:  # "light news" -> still a mood change
            return Intent("lighter")
        if name == "destination":
            q = DEST_STRIP.sub(" ", text).strip(" .?!")
            return Intent("destination", place=place, query=q or None)
        if name == "eta":
            return Intent("eta", place=place)
        if name == "news":
            return Intent("news", topic=topic or "local")
        return Intent(name, topic=topic, place=place)
    if topic and topic not in ("local",) and len(t.split()) <= 4:  # "play tech" / "cricket please"
        return Intent("news", topic=topic)
    return None
