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
    ("forget_trips", ["forget my trips", "delete my trips", "forget my drives", "delete my drives", "delete my history",
                      "forget my history", "clear my trips", "meri trips delete", "मेरी यात्राएँ मिटा", "ನನ್ನ ಪ್ರಯಾಣ ಅಳಿಸು",
                      "என் பயணங்களை அழி"]),
    ("note", ["take a note", "make a note", "note this", "note that", "note down", "remind me to", "remind me about",
              "remember to", "don't let me forget", "yaad dilana", "yaad dila dena", "yaad rakhna", "note karo", "note kar lo",
              "याद दिलाना", "याद रखना", "नोट कर", "ನೆನಪಿಸು", "ನೆನಪಿಸಿ", "ನೋಟ್ ಮಾಡು", "ஞாபகப்படுத்து", "நோட் பண்ணு",
              "குறிச்சுக்கோ"]),
    ("recall", ["you suggested", "you recommended", "you told me about", "you mentioned", "what did you suggest",
                "what did you recommend", "place you suggested", "cafe you suggested", "that place you", "batayi thi",
                "bataya tha", "suggest kiya", "जो तुमने बताया", "आपने बताया था", "ನೀನು ಹೇಳಿದ್ದ", "நீ சொன்ன"]),
    ("late", ["running late", "i'm late", "im late", "i am late", "be late", "tell them i'm late", "will i make it",
              "will we make it", "late ho", "late ho raha", "der ho", "देर हो", "लेट हो", "ತಡ ಆಗುತ್ತೆ", "ಲೇಟ್ ಆಗುತ್ತೆ",
              "லேட் ஆகும்", "லேட் ஆயிடும்"]),
    ("deadline", ["meeting at", "have to be there by", "need to be there by", "need to reach by", "have to reach by",
                  "reach by", "pahunchna hai", "baje tak", "बजे तक", "ಗಂಟೆಗೆ ತಲುಪ", "மணிக்குள்ள"]),
    ("quiz", ["quiz me", "quiz", "trivia", "play a game", "a game", "khel", "क्विज़", "क्विज", "ಕ್ವಿಜ್", "ರಸಪ್ರಶ್ನೆ", "க்விஸ்",
              "வினாடி வினா"]),
    ("story", ["tell me a story", "a story", "story of", "story", "kahani", "kahaani", "कहानी", "ಕಥೆ", "கதை"]),
    ("phrase", ["teach me kannada", "kannada phrase", "kannada word", "kannada sikha", "कन्नड़ सिखा", "ಕನ್ನಡ ಕಲಿಸು",
                "கன்னடம் கத்துக்கொடு"]),
    ("profile", ["what do you know about me", "about me", "mere baare", "mere bare", "मेरे बारे",
                 "ನನ್ನ ಬಗ್ಗೆ", "என்னை பத்தி", "என்ன பத்தி", "என்னைப் பற்றி"]),
    ("dislike", ["don't like", "dont like", "do not like", "hate", "less of", "less like this", "no more",
                 "not interested", "pasand nahi", "pasand nahin", "पसंद नहीं", "ಇಷ್ಟ ಇಲ್ಲ", "ಬೇಡ ಈ",
                 "பிடிக்காது", "பிடிக்கல"]),
    ("like", ["i like", "i love", "more of", "more like this", "pasand hai", "pasand", "पसंद", "ಇಷ್ಟ",
              "பிடிக்கும்"]),
    ("quiet", ["stop talking", "be quiet", "keep quiet", "quiet please", "shut up", "chup", "chup raho",
               "mat bolo", "चुप", "बस करो", "ಸುಮ್ಮನಿರು", "ಮಾತಾಡಬೇಡ", "பேசாத", "அமைதியா இரு"]),
    ("stop_nav", ["stop navigation", "cancel navigation", "end navigation", "cancel route", "stop the route",
                  "navigation band", "नेविगेशन बंद", "ನ್ಯಾವಿಗೇಶನ್ ನಿಲ್ಲಿಸು", "நேவிகேஷன் நிறுத்து"]),
    ("skip", ["skip", "next", "agla", "agla wala", "अगला", "स्किप", "ಮುಂದಿನ", "ಸ್ಕಿಪ್", "அடுத்து", "அடுத்தது", "ஸ்கிப்"]),
    ("weather", ["weather", "rain", "raining", "baarish", "barish", "mausam", "बारिश", "मौसम", "ಮಳೆ", "ಹವಾಮಾನ",
                 "மழை", "வானிலை"]),
    ("save_place", ["set this as", "save this as", "save this place", "mark this as", "this is my home",
                    "this is my office", "yeh ghar hai", "ye ghar hai", "yahi ghar hai", "yeh office hai",
                    "ये घर है", "यह घर है", "ಇದು ಮನೆ", "ಇದು ನನ್ನ ಮನೆ", "இது வீடு", "இது என் வீடு"]),
    ("other_route", ["other route", "another route", "alternate route", "alternative route", "different route",
                     "the other way", "dusra rasta", "doosra rasta", "doosra raasta", "dusra raasta",
                     "दूसरा रास्ता", "ಬೇರೆ ದಾರಿ", "வேற வழி"]),
    ("eta", ["how long", "how far", "eta", "reach", "kitna time", "kitni der", "kitna samay", "kab tak",
             "kab pahunch", "pahunchne", "pahuchne", "कितना समय", "कितना टाइम", "कितनी देर", "कब तक",
             "पहुँच", "पहुंच", "ಎಷ್ಟು ಹೊತ್ತು", "ಎಷ್ಟು ಸಮಯ", "ಎಷ್ಟು ಟೈಮ್", "ತಲುಪ", "எவ்வளவு நேரம்",
             "எப்போ போய்", "போய் சேர", "எவ்வளவு டைம்"]),
    ("destination", ["take me to", "take me", "drive me", "head to", "go home", "go to", "navigate to", "navigate", "le chalo", "jaana hai", "jana hai",
                     "ले चलो", "जाना है", "ಕರ್ಕೊಂಡು ಹೋಗು", "ಹೋಗಬೇಕು", "ಹೋಗೋಣ", "கூட்டிட்டு போ",
                     "போகணும்", "போலாம்"]),
    ("where", ["where am i", "kahan hoon", "kahan hu", "kaha hu", "kahan hain", "कहाँ हूँ", "कहां हूं",
               "कहाँ हूं", "ಎಲ್ಲಿದ್ದೀನಿ", "ಎಲ್ಲಿ ಇದ್ದೀನಿ", "எங்க இருக்கேன்", "எங்கே இருக்கேன்"]),
    ("companies", ["companies", "company", "offices", "tech parks", "tech park", "startups", "who works here",
                   "kampani", "kampaniyan", "कंपनी", "कंपनियां", "कंपनियों", "ಕಂಪನಿ", "ಕಂಪೆನಿ", "கம்பெனி", "நிறுவன"]),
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


DEST_STRIP = re.compile(r"\b(hey geo|hey jio|geo|please|take me to|go to|navigate to|navigate|directions to|le chalo|"
                        r"jaana hai|jana hai|chalo|mujhe|i want to|let's go to|lets go to|drive to|take me|drive me|head to|go)\b", re.I)

# What the rider picks when Geo asks "quiz, a story, or companies?"
CHOICES: list[tuple[str, list[str]]] = [
    ("resume", ["finish", "continue", "resume", "carry on", "pick up", "jaari", "pura karo", "poora karo", "आगे बढ़",
                "पूरा कर", "ಮುಂದುವರಿಸು", "தொடரு", "தொடரலாம்", "rest of"]),
    ("quiz", ["quiz", "trivia", "game", "questions", "sawal", "khel", "क्विज़", "क्विज", "सवाल", "ಕ್ವಿಜ್", "ಪ್ರಶ್ನೆ", "க்விஸ்",
              "கேள்வி"]),
    ("story", ["story", "stories", "kahani", "kahaani", "history", "itihas", "कहानी", "इतिहास", "ಕಥೆ", "ಇತಿಹಾಸ", "கதை",
               "வரலாறு"]),
    ("phrase", ["kannada", "phrase", "कन्नड़", "ಕನ್ನಡ", "கன்னட"]),
    ("companies", ["company", "companies", "office", "offices", "tech", "startup", "startups", "business", "kampani", "kampaniyan", "कंपन", "ಕಂಪನಿ", "ಕಂಪೆನಿ",
                   "கம்பெனி", "நிறுவன"]),
    ("food", ["food", "eat", "hungry", "restaurant", "restaurants", "chai", "tea", "coffee", "dosa", "snack", "snacks",
              "khana", "khaana", "bhook", "bhookh", "lunch", "dinner", "breakfast", "खाना", "भूख", "चाय", "ಊಟ", "ತಿಂಡಿ", "ಹಸಿವು", "ಕಾಫಿ", "சாப்பாடு", "சாப்பிட", "பசி", "டீ",
              "காபி"]),
    ("news", ["news", "khabar", "headlines", "happening", "ख़बर", "खबर", "न्यूज़", "ಸುದ್ದಿ", "ನ್ಯೂಸ್", "செய்தி",
              "நியூஸ்"]),
]
ANOTHER = ["another", "next", "other", "something else", "different", "aur", "dusra", "doosra", "koi aur",
           "और", "दूसरा", "कोई और", "ಬೇರೆ", "ಇನ್ನೊಂದು", "வேற", "இன்னொன்னு", "இன்னொரு"]
MORE = ["more", "tell me more", "details", "zyada", "aur batao", "aur bataiye", "और बताओ", "और बताइए", "ವಿವರ",
        "ಇನ್ನಷ್ಟು", "ಇನ್ನೂ ಹೇಳು", "இன்னும் சொல்லு", "விவரம்"]


def choose(text: str) -> Optional[str]:
    """Which of companies / food / news the rider asked for (None if unclear)."""
    return _first(_norm(text), CHOICES)


def wants_another(text: str) -> bool:
    return has_any(_norm(text), ANOTHER)


def wants_more(text: str) -> bool:
    return has_any(_norm(text), MORE)


def classify(text: str) -> Optional[Intent]:
    t = _norm(text)
    category = _first(t, CATEGORIES)
    topic = _first(t, TOPICS)
    place = _first(t, PLACES)
    if re.match(r"^\s*(hey\s+|ok\s+)?(geo\s+)?note\b", t):  # "Geo, note: call the bank"
        return Intent("note")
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
        if name == "destination":
            q = re.sub(r"^(to|towards|till)\s+", "", re.sub(r"\s+", " ", DEST_STRIP.sub(" ", text)).strip(" .,?!"), flags=re.I)
            return Intent("destination", place=place, query=q or None)
        if name == "eta":
            return Intent("eta", place=place)
        if name == "news":
            return Intent("news", topic=topic or "local")
        return Intent(name, topic=topic, place=place)
    if topic and topic not in ("local",) and len(t.split()) <= 4:  # "play tech" / "cricket please"
        return Intent("news", topic=topic)
    return None


ORDINALS = [
    ["first", "1st", "pehla", "pehli", "pehle", "पहला", "पहली", "ಮೊದಲ", "ಮೊದಲನೇ", "முதல்", "முதலாவது"],
    ["second", "2nd", "doosra", "dusra", "doosri", "dusri", "दूसरा", "दूसरी", "ಎರಡನೇ", "இரண்டாவது", "ரெண்டாவது"],
    ["third", "3rd", "teesra", "tisra", "तीसरा", "ಮೂರನೇ", "மூன்றாவது"],
]


def ordinal(text: str) -> Optional[int]:
    """'the second one' -> 1"""
    t = _norm(text)
    for i in (2, 1, 0):  # "the second one" must not match "one"
        if has_any(t, ORDINALS[i]):
            return i
    return None


# ---------------------------------------------------------------- v4 helpers: notes, hazards, deadlines
NOTE_STRIP = re.compile(r"^.*?\b(take a note|make a note|note this|note that|note down|note|remind me to|remind me about|"
                        r"remember to|don't let me forget to|don't let me forget|yaad dila dena|yaad dilana|yaad rakhna|"
                        r"note karo|note kar lo)\b[:,]?\s*(that\s+)?", re.I)


def note_text(text: str) -> str:
    """'Hey Geo, remind me to call the bank' -> 'call the bank'."""
    out = NOTE_STRIP.sub("", text.strip(), count=1).strip(" .,!?:")
    out = re.sub(r"\s*(yaad dilana|yaad dila dena|याद दिलाना|याद रखना|नोट कर( लो| लेना)?|ನೆನಪಿಸು|ನೆನಪಿಸಿ|ஞாபகப்படுத்து|"
                 r"குறிச்சுக்கோ|நோட் பண்ணு)\s*$", "", out).strip(" .,!?:।")
    return out


HAZARD_WORDS: list[tuple[str, list[str]]] = [
    ("pothole", ["pothole", "potholes", "pot hole", "gaddha", "gadda", "gaddhe", "गड्ढा", "गड्ढे", "ಗುಂಡಿ", "குழி", "பள்ளம்"]),
    ("waterlogging", ["waterlogging", "water logging", "waterlogged", "flooded", "flooding", "paani bhara", "pani bhara",
                      "पानी भरा", "ನೀರು ನಿಂತ", "ನೀರು ತುಂಬ", "தண்ணி தேங்கி", "தண்ணீர் தேங்கி"]),
    ("accident", ["accident", "crash", "collision", "durghatna", "हादसा", "दुर्घटना", "एक्सीडेंट", "ಅಪಘಾತ", "ಆಕ್ಸಿಡೆಂಟ್",
                  "விபத்து", "ஆக்சிடென்ட்"]),
    ("breakdown", ["breakdown", "broken down", "broke down", "stalled", "gaadi kharab", "गाड़ी खराब", "बंद पड़ी",
                   "ಕೆಟ್ಟು ನಿಂತ", "பழுதா", "ரிப்பேர்"]),
    ("roadwork", ["road work", "roadwork", "road works", "construction", "digging", "khudai", "खुदाई", "ಕಾಮಗಾರಿ", "ರಸ್ತೆ ಕೆಲಸ",
                  "ரோடு வேலை"]),
    ("debris", ["debris", "tree fallen", "fallen tree", "tree fell", "ped gira", "पेड़ गिरा", "ಮರ ಬಿದ್ದ", "மரம் விழுந்"]),
]
REPORT_VERBS = ["report", "there's a", "there is a", "big", "huge", "watch out", "careful", "hai yahan", "यहाँ", "ಇಲ್ಲಿ", "இங்க"]
QUESTION = re.compile(r"\?|^\s*(any|is there|are there|kya|kahin|kahan)\b", re.I)


def hazard_kind(text: str) -> Optional[str]:
    return _first(_norm(text), HAZARD_WORDS)


def is_report(text: str) -> bool:
    """'Hey Geo, pothole!' is a report; 'any accidents ahead?' is a traffic question."""
    if QUESTION.search(text):
        return False
    t = _norm(text)
    if has_any(t, ["report"]):
        return True
    return hazard_kind(text) is not None and len(t.split()) <= 7


def deadline_from(text: str, now=None):
    """'I have a meeting at 7:30' -> the next 7:30 (am/pm inferred) as a datetime, else None."""
    from datetime import datetime, timedelta
    now = now or datetime.now()
    m = re.search(r"\b(?:at|by|before|till|until|tak)?\s*(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.|baje|बजे)?",
                  text.lower())
    if not m:
        return None
    h, mi, ampm = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").replace(".", "")
    if h > 23 or mi > 59:
        return None
    if ampm == "pm" and h < 12:
        h += 12
    elif ampm == "am" and h == 12:
        h = 0
    cand = now.replace(hour=h % 24, minute=mi, second=0, microsecond=0)
    if not ampm or ampm in ("baje", "बजे"):
        if h <= 12:  # "at 7" while it's 5 pm -> 7 pm
            options = [cand, cand + timedelta(hours=12)] if h < 12 else [cand]
            future = [c for c in options if c > now - timedelta(minutes=10)]
            cand = min(future) if future else cand + timedelta(days=1)
    if cand < now - timedelta(minutes=10):
        cand += timedelta(days=1)
    return cand
