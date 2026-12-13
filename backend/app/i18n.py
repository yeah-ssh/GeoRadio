"""Spoken phrases in English, Hindi, Kannada and Tamil.

Kept short and conversational, radio-host style. Use `t(key, lang, **kw)`.
"""
LANGS = ("en", "hi", "kn", "ta")
BCP47 = {"en": "en-IN", "hi": "hi-IN", "kn": "kn-IN", "ta": "ta-IN"}


def norm_lang(code: str | None) -> str:
    if not code:
        return "en"
    c = code.lower().split("-")[0]
    return c if c in LANGS else "en"


S: dict[str, dict[str, str]] = {
    "greeting": {
        "en": "Good {part}! GeoRadio is on. {dest} is about {eta} minutes away. Starting your music.",
        "hi": "नमस्ते! GeoRadio चालू है। {dest} पहुँचने में करीब {eta} मिनट लगेंगे। म्यूज़िक शुरू करता हूँ।",
        "kn": "ನಮಸ್ಕಾರ! GeoRadio ಶುರುವಾಗಿದೆ. {dest} ತಲುಪಲು ಸುಮಾರು {eta} ನಿಮಿಷ ಆಗುತ್ತೆ. ಮ್ಯೂಸಿಕ್ ಹಾಕ್ತೀನಿ.",
        "ta": "வணக்கம்! GeoRadio ஆன் ஆயிடுச்சு. {dest} போக சுமார் {eta} நிமிஷம் ஆகும். மியூசிக் போடறேன்.",
    },
    "greeting_nodest": {
        "en": "Good {part}! GeoRadio is on. Tell me where you're headed any time.",
        "hi": "नमस्ते! GeoRadio चालू है। कहाँ जाना है, कभी भी बता दीजिए।",
        "kn": "ನಮಸ್ಕಾರ! GeoRadio ಶುರುವಾಗಿದೆ. ಎಲ್ಲಿಗೆ ಹೋಗ್ತಿದ್ದೀರ ಅಂತ ಯಾವಾಗ ಬೇಕಾದ್ರೂ ಹೇಳಿ.",
        "ta": "வணக்கம்! GeoRadio ஆன் ஆயிடுச்சு. எங்க போறீங்கன்னு எப்போ வேணும்னாலும் சொல்லுங்க.",
    },
    "jam": {
        "en": "Heads up. Slow traffic for the next {len} metres{near}. About {clear} minutes to clear.",
        "hi": "ध्यान दीजिए। आगे {len} मीटर तक ट्रैफ़िक धीमा है{near}। निकलने में करीब {clear} मिनट लगेंगे।",
        "kn": "ಗಮನಿಸಿ. ಮುಂದೆ {len} ಮೀಟರ್ ಟ್ರಾಫಿಕ್ ನಿಧಾನವಾಗಿದೆ{near}. ಕ್ಲಿಯರ್ ಆಗಲು ಸುಮಾರು {clear} ನಿಮಿಷ ಆಗುತ್ತೆ.",
        "ta": "கவனிங்க. முன்னால {len} மீட்டர் ட்ராஃபிக் மெதுவா இருக்கு{near}. கிளியர் ஆக சுமார் {clear} நிமிஷம் ஆகும்.",
    },
    "near": {"en": " near {place}", "hi": ", {place} के पास", "kn": ", {place} ಹತ್ತಿರ", "ta": ", {place} பக்கத்துல"},
    "jam_alt": {
        "en": " There's a route via {via} that saves you {saves} minutes. Want to switch?",
        "hi": " {via} से जाएँ तो {saves} मिनट बचेंगे। रास्ता बदलें?",
        "kn": " {via} ಮೂಲಕ ಹೋದರೆ {saves} ನಿಮಿಷ ಉಳಿಯುತ್ತೆ. ದಾರಿ ಬದಲಾಯಿಸೋಣವಾ?",
        "ta": " {via} வழியா போனா {saves} நிமிஷம் மிச்சம். வழி மாத்தலாமா?",
    },
    "jam_fill": {
        "en": " Sit back, I'll keep you company.",
        "hi": " आराम से बैठिए, मैं साथ हूँ।",
        "kn": " ಆರಾಮಾಗಿರಿ, ನಾನು ಜೊತೆಗಿದ್ದೀನಿ.",
        "ta": " ரிலாக்ஸா இருங்க, நான் கூடவே இருக்கேன்.",
    },
    "reroute_yes": {
        "en": "Done, switching to {via}. I'll call out the turns.",
        "hi": "ठीक है, {via} वाला रास्ता ले रहे हैं। मोड़ पर बताता रहूँगा।",
        "kn": "ಸರಿ, {via} ದಾರಿಗೆ ಬದಲಾಯಿಸಿದೆ. ತಿರುವುಗಳಲ್ಲಿ ಹೇಳ್ತೀನಿ.",
        "ta": "சரி, {via} வழிக்கு மாத்திட்டேன். திருப்பங்கள்ல சொல்றேன்.",
    },
    "reroute_no": {
        "en": "Okay, staying on this road. I'll keep you company.",
        "hi": "ठीक है, इसी रास्ते पर चलते हैं। मैं साथ हूँ।",
        "kn": "ಸರಿ, ಇದೇ ದಾರಿಯಲ್ಲಿ ಹೋಗೋಣ. ನಾನು ಜೊತೆಗಿದ್ದೀನಿ.",
        "ta": "சரி, இதே வழியிலேயே போவோம். நான் கூடவே இருக்கேன்.",
    },
    "turn": {
        "en": "In {d} metres, take {street}.",
        "hi": "{d} मीटर बाद {street} पर मुड़िए।",
        "kn": "{d} ಮೀಟರ್ ನಂತರ {street} ಕಡೆ ತಿರುಗಿ.",
        "ta": "{d} மீட்டர்ல {street} பக்கம் திரும்புங்க.",
    },
    "clearing": {
        "en": "Good news, the traffic is clearing up ahead.",
        "hi": "अच्छी ख़बर, आगे ट्रैफ़िक खुल रहा है।",
        "kn": "ಒಳ್ಳೆ ಸುದ್ದಿ, ಮುಂದೆ ಟ್ರಾಫಿಕ್ ಕ್ಲಿಯರ್ ಆಗ್ತಿದೆ.",
        "ta": "நல்ல செய்தி, முன்னால ட்ராஃபிக் கிளியர் ஆகுது.",
    },
    "no_traffic": {
        "en": "Roads look clear ahead.",
        "hi": "आगे रास्ता साफ़ है।",
        "kn": "ಮುಂದೆ ರಸ್ತೆ ಕ್ಲಿಯರ್ ಆಗಿದೆ.",
        "ta": "முன்னால ரோடு கிளியரா இருக்கு.",
    },
    "eta": {
        "en": "About {min} minutes. You'll reach {dest} by {time}.",
        "hi": "करीब {min} मिनट। आप {time} तक {dest} पहुँच जाएँगे।",
        "kn": "ಸುಮಾರು {min} ನಿಮಿಷ. {time} ಹೊತ್ತಿಗೆ {dest} ತಲುಪ್ತೀರ.",
        "ta": "சுமார் {min} நிமிஷம். {time}-க்குள்ள {dest} போயிடுவீங்க.",
    },
    "no_dest": {
        "en": "Where are you headed? Say something like 'take me to office'.",
        "hi": "कहाँ जाना है? बोलिए, जैसे 'ऑफ़िस ले चलो'।",
        "kn": "ಎಲ್ಲಿಗೆ ಹೋಗಬೇಕು? 'ಆಫೀಸ್‌ಗೆ ಕರ್ಕೊಂಡು ಹೋಗು' ಅಂತ ಹೇಳಿ.",
        "ta": "எங்க போகணும்? 'ஆபீஸுக்கு கூட்டிட்டு போ'ன்னு சொல்லுங்க.",
    },
    "dest_set": {
        "en": "Got it, heading to {dest}. About {min} minutes.",
        "hi": "ठीक है, {dest} चलते हैं। करीब {min} मिनट।",
        "kn": "ಸರಿ, {dest}ಗೆ ಹೋಗೋಣ. ಸುಮಾರು {min} ನಿಮಿಷ.",
        "ta": "சரி, {dest} போவோம். சுமார் {min} நிமிஷம்.",
    },
    "dest_unknown": {
        "en": "Sorry, I couldn't find {q}.",
        "hi": "माफ़ कीजिए, {q} नहीं मिला।",
        "kn": "ಕ್ಷಮಿಸಿ, {q} ಸಿಗಲಿಲ್ಲ.",
        "ta": "மன்னிக்கணும், {q} கிடைக்கல.",
    },
    "nearby_ahead": {
        "en": "Nearest {cat} is {name}, {dist} ahead on your {side}.",
        "hi": "सबसे पास {cat} है {name}, {dist} आगे, {side} तरफ़।",
        "kn": "ಹತ್ತಿರದ {cat} {name}, {dist} ಮುಂದೆ, {side} ಕಡೆ.",
        "ta": "பக்கத்துல இருக்கற {cat} {name}, {dist} முன்னால, {side} பக்கம்.",
    },
    "nearby_away": {
        "en": "Nearest {cat} is {name}, about {dist} away.",
        "hi": "सबसे पास {cat} है {name}, करीब {dist} दूर।",
        "kn": "ಹತ್ತಿರದ {cat} {name}, ಸುಮಾರು {dist} ದೂರ.",
        "ta": "பக்கத்துல இருக்கற {cat} {name}, சுமார் {dist} தூரம்.",
    },
    "nearby_none": {
        "en": "I couldn't find a {cat} nearby right now.",
        "hi": "अभी आसपास कोई {cat} नहीं मिला।",
        "kn": "ಈಗ ಹತ್ತಿರದಲ್ಲಿ {cat} ಸಿಗಲಿಲ್ಲ.",
        "ta": "இப்போ பக்கத்துல {cat} கிடைக்கல.",
    },
    "where": {
        "en": "You're on {road}, in {locality}.",
        "hi": "आप {locality} में {road} पर हैं।",
        "kn": "ನೀವು {locality}ಯಲ್ಲಿ {road} ಮೇಲೆ ಇದ್ದೀರ.",
        "ta": "நீங்க {locality}-ல {road}-ல இருக்கீங்க.",
    },
    "where_noroad": {
        "en": "You're in {locality}.",
        "hi": "आप {locality} में हैं।",
        "kn": "ನೀವು {locality}ಯಲ್ಲಿ ಇದ್ದೀರ.",
        "ta": "நீங்க {locality}-ல இருக்கீங்க.",
    },
    "news_local": {
        "en": "Here's what's happening around {loc}.",
        "hi": "{loc} और आसपास की ख़बरें।",
        "kn": "{loc} ಸುತ್ತಮುತ್ತಲಿನ ಸುದ್ದಿ.",
        "ta": "{loc} பக்கத்து செய்திகள்.",
    },
    "news_topic": {
        "en": "Here's the latest in {topic}.",
        "hi": "{topic} की ताज़ा ख़बरें।",
        "kn": "{topic} ಬಗ್ಗೆ ಹೊಸ ಸುದ್ದಿ.",
        "ta": "{topic} பற்றிய புது செய்திகள்.",
    },
    "news_item": {
        "en": "From {src}: {title}.",
        "hi": "{src} के मुताबिक: {title}।",
        "kn": "{src} ಪ್ರಕಾರ: {title}.",
        "ta": "{src} படி: {title}.",
    },
    "no_news": {
        "en": "I couldn't fetch the news right now, so here's some music.",
        "hi": "अभी ख़बरें नहीं मिल पाईं, तब तक म्यूज़िक सुनिए।",
        "kn": "ಈಗ ಸುದ್ದಿ ಸಿಗಲಿಲ್ಲ, ಅಲ್ಲಿವರೆಗೆ ಮ್ಯೂಸಿಕ್ ಕೇಳಿ.",
        "ta": "இப்போ செய்தி கிடைக்கல, அதுவரைக்கும் மியூசிக் கேளுங்க.",
    },
    "poi_spot": {
        "en": "By the way, there's {name}, {dist} ahead on your {side}. Interested?",
        "hi": "वैसे, {dist} आगे {side} तरफ़ {name} है। रुकना है?",
        "kn": "ಅಂದ ಹಾಗೆ, {dist} ಮುಂದೆ {side} ಕಡೆ {name} ಇದೆ. ನಿಲ್ಲಿಸೋಣವಾ?",
        "ta": "ஒரு விஷயம், {dist} முன்னால {side} பக்கம் {name} இருக்கு. நிறுத்தலாமா?",
    },
    "poi_yes": {
        "en": "Great, I'll tell you when you're close.",
        "hi": "बढ़िया, पास पहुँचने पर बता दूँगा।",
        "kn": "ಸರಿ, ಹತ್ತಿರ ಬಂದಾಗ ಹೇಳ್ತೀನಿ.",
        "ta": "சரி, பக்கத்துல வந்ததும் சொல்றேன்.",
    },
    "poi_close": {
        "en": "{name} is coming up on your {side}.",
        "hi": "{name} आ रहा है, {side} तरफ़।",
        "kn": "{name} ಬರ್ತಾ ಇದೆ, {side} ಕಡೆ.",
        "ta": "{name} வருது, {side} பக்கம்.",
    },
    "event": {
        "en": "Also nearby: {title} at {venue}, {when}.",
        "hi": "आसपास: {venue} में {when} {title} है।",
        "kn": "ಹತ್ತಿರದಲ್ಲಿ: {venue}ನಲ್ಲಿ {when} {title} ಇದೆ.",
        "ta": "பக்கத்துல: {venue}-ல {when} {title} இருக்கு.",
    },
    "when_today": {"en": "today at {t}", "hi": "आज {t} बजे", "kn": "ಇವತ್ತು {t}ಕ್ಕೆ", "ta": "இன்னைக்கு {t}-க்கு"},
    "arrived": {
        "en": "You've reached {dest}. Have a great day!",
        "hi": "{dest} पहुँच गए। आपका दिन अच्छा हो!",
        "kn": "{dest} ತಲುಪಿದ್ರಿ. ನಿಮ್ಮ ದಿನ ಚೆನ್ನಾಗಿರಲಿ!",
        "ta": "{dest} வந்துட்டீங்க. நல்ல நாளா அமையட்டும்!",
    },
    "skip": {"en": "Skipping.", "hi": "ठीक है, अगला।", "kn": "ಸರಿ, ಮುಂದಿನದು.", "ta": "சரி, அடுத்தது."},
    "ok": {"en": "Okay.", "hi": "ठीक है।", "kn": "ಸರಿ.", "ta": "சரி."},
    "pref_dislike": {
        "en": "Noted, less {topic}.",
        "hi": "ठीक है, {topic} कम सुनाऊँगा।",
        "kn": "ಸರಿ, {topic} ಕಡಿಮೆ ಮಾಡ್ತೀನಿ.",
        "ta": "சரி, {topic} குறைச்சுக்கறேன்.",
    },
    "profile": {
        "en": "Here's what I know: you like {likes}{dislikes}.",
        "hi": "आपको {likes} पसंद है{dislikes}।",
        "kn": "ನಿಮಗೆ {likes} ಇಷ್ಟ{dislikes}.",
        "ta": "உங்களுக்கு {likes} பிடிக்கும்{dislikes}.",
    },
    "profile_dislikes": {"en": ", and less of {x}", "hi": ", और {x} कम", "kn": ", {x} ಕಡಿಮೆ", "ta": ", {x} கம்மி"},
    "profile_empty": {
        "en": "I'm still learning what you like. Tell me, or just skip what you don't.",
        "hi": "मैं अभी सीख रहा हूँ कि आपको क्या पसंद है। बताइए, या जो पसंद न हो उसे स्किप कीजिए।",
        "kn": "ನಿಮಗೆ ಏನು ಇಷ್ಟ ಅಂತ ಇನ್ನೂ ಕಲಿಯುತ್ತಿದ್ದೀನಿ. ಹೇಳಿ, ಇಲ್ಲಾಂದ್ರೆ ಸ್ಕಿಪ್ ಮಾಡಿ.",
        "ta": "உங்களுக்கு என்ன பிடிக்கும்னு இன்னும் கத்துக்கிட்டு இருக்கேன். சொல்லுங்க, இல்லன்னா ஸ்கிப் பண்ணுங்க.",
    },
    "not_understood": {
        "en": "Sorry, could you say that again?",
        "hi": "माफ़ कीजिए, फिर से बोलेंगे?",
        "kn": "ಕ್ಷಮಿಸಿ, ಇನ್ನೊಮ್ಮೆ ಹೇಳ್ತೀರಾ?",
        "ta": "மன்னிக்கணும், இன்னொரு தடவை சொல்றீங்களா?",
    },
    "offline": {
        "en": "I lost the network for a moment. Music keeps playing.",
        "hi": "नेटवर्क थोड़ी देर के लिए चला गया। म्यूज़िक चलता रहेगा।",
        "kn": "ನೆಟ್‌ವರ್ಕ್ ಸ್ವಲ್ಪ ಹೊತ್ತು ಹೋಯ್ತು. ಮ್ಯೂಸಿಕ್ ನಡೀತಾ ಇರುತ್ತೆ.",
        "ta": "நெட்வொர்க் கொஞ்ச நேரம் போயிடுச்சு. மியூசிக் ஓடிக்கிட்டே இருக்கும்.",
    },
}

WORDS = {
    "left": {"en": "left", "hi": "बाएँ", "kn": "ಎಡ", "ta": "இடது"},
    "right": {"en": "right", "hi": "दाएँ", "kn": "ಬಲ", "ta": "வலது"},
    "metres": {"en": "{n} metres", "hi": "{n} मीटर", "kn": "{n} ಮೀಟರ್", "ta": "{n} மீட்டர்"},
    "km": {"en": "{n} kilometres", "hi": "{n} किलोमीटर", "kn": "{n} ಕಿಲೋಮೀಟರ್", "ta": "{n} கிலோமீட்டர்"},
    "and": {"en": " and ", "hi": " और ", "kn": " ಮತ್ತು ", "ta": " மற்றும் "},
    # categories
    "fuel": {"en": "petrol pump", "hi": "पेट्रोल पंप", "kn": "ಪೆಟ್ರೋಲ್ ಬಂಕ್", "ta": "பெட்ரோல் பங்க்"},
    "atm": {"en": "ATM", "hi": "ATM", "kn": "ATM", "ta": "ATM"},
    "hospital": {"en": "hospital", "hi": "अस्पताल", "kn": "ಆಸ್ಪತ್ರೆ", "ta": "மருத்துவமனை"},
    "tea": {"en": "chai spot", "hi": "चाय की दुकान", "kn": "ಟೀ ಅಂಗಡಿ", "ta": "டீ கடை"},
    "coffee": {"en": "coffee place", "hi": "कॉफ़ी की जगह", "kn": "ಕಾಫಿ ಅಂಗಡಿ", "ta": "காபி கடை"},
    "dosa": {"en": "dosa place", "hi": "डोसा की जगह", "kn": "ದೋಸೆ ಹೋಟೆಲ್", "ta": "தோசை கடை"},
    "food": {"en": "place to eat", "hi": "खाने की जगह", "kn": "ಹೋಟೆಲ್", "ta": "ஹோட்டல்"},
    "toilet": {"en": "public toilet", "hi": "शौचालय", "kn": "ಶೌಚಾಲಯ", "ta": "கழிப்பறை"},
    "ev": {"en": "EV charger", "hi": "EV चार्जर", "kn": "EV ಚಾರ್ಜರ್", "ta": "EV சார்ஜர்"},
    # topics
    "local": {"en": "local news", "hi": "लोकल ख़बरें", "kn": "ಸ್ಥಳೀಯ ಸುದ್ದಿ", "ta": "உள்ளூர் செய்தி"},
    "tech": {"en": "tech", "hi": "टेक", "kn": "ಟೆಕ್", "ta": "டெக்"},
    "cricket": {"en": "cricket", "hi": "क्रिकेट", "kn": "ಕ್ರಿಕೆಟ್", "ta": "கிரிக்கெட்"},
    "business": {"en": "business", "hi": "बिज़नेस", "kn": "ಬಿಸಿನೆಸ್", "ta": "பிசினஸ்"},
    "movies": {"en": "movies", "hi": "फ़िल्में", "kn": "ಸಿನಿಮಾ", "ta": "சினிமா"},
    "food_spots": {"en": "food spots", "hi": "खाने की जगहें", "kn": "ಊಟದ ಜಾಗಗಳು", "ta": "சாப்பாட்டு இடங்கள்"},
    "events": {"en": "events", "hi": "इवेंट्स", "kn": "ಕಾರ್ಯಕ್ರಮಗಳು", "ta": "நிகழ்ச்சிகள்"},
}


def t(key: str, lang: str, **kw) -> str:
    lang = norm_lang(lang)
    return S[key].get(lang, S[key]["en"]).format(**kw)


def w(key: str, lang: str) -> str:
    lang = norm_lang(lang)
    return WORDS[key].get(lang, WORDS[key]["en"])


def dist(m: float, lang: str) -> str:
    if m < 950:
        n = int(round(m / 50.0) * 50) or 50
        return w("metres", lang).format(n=n)
    n = f"{m / 1000:.1f}".rstrip("0").rstrip(".")
    if n == "1" and lang == "en":
        return "1 kilometre"
    return w("km", lang).format(n=n)


def part_of_day(hour: int) -> str:
    return "morning" if hour < 12 else "afternoon" if hour < 17 else "evening"

S.update({
    "greet_drive": {
        "en": "Hi, I'm Geo, your co-passenger. Where are we headed today?",
        "hi": "नमस्ते, मैं Geo हूँ, आपके सफ़र का साथी। आज कहाँ चलना है?",
        "kn": "ನಮಸ್ಕಾರ, ನಾನು Geo, ನಿಮ್ಮ ಪ್ರಯಾಣದ ಜೊತೆಗಾರ. ಇವತ್ತು ಎಲ್ಲಿಗೆ ಹೋಗೋಣ?",
        "ta": "வணக்கம், நான் Geo, உங்க பயணத் துணை. இன்னைக்கு எங்க போகலாம்?",
    },
    "greet_demo": {
        "en": "Hi, I'm Geo. We're heading to {dest}, about {eta} minutes in this traffic. Say Hey Geo whenever you need me.",
        "hi": "नमस्ते, मैं Geo हूँ। हम {dest} जा रहे हैं, इस ट्रैफ़िक में करीब {eta} मिनट। जब भी ज़रूरत हो, 'Hey Geo' बोलिए।",
        "kn": "ನಮಸ್ಕಾರ, ನಾನು Geo. ನಾವು {dest}ಗೆ ಹೋಗ್ತಿದ್ದೀವಿ, ಈ ಟ್ರಾಫಿಕ್‌ನಲ್ಲಿ ಸುಮಾರು {eta} ನಿಮಿಷ. ಬೇಕಾದಾಗ 'Hey Geo' ಅನ್ನಿ.",
        "ta": "வணக்கம், நான் Geo. நாம {dest} போறோம், இந்த ட்ராஃபிக்ல சுமார் {eta} நிமிஷம். தேவைப்பட்டா 'Hey Geo'ன்னு சொல்லுங்க.",
    },
    "nav_start": {
        "en": "Okay, {dest}{area}. It's {km} kilometres, about {min} minutes{traffic}. Let's go.",
        "hi": "ठीक है, {dest}{area}। {km} किलोमीटर, करीब {min} मिनट{traffic}। चलिए।",
        "kn": "ಸರಿ, {dest}{area}. {km} ಕಿಲೋಮೀಟರ್, ಸುಮಾರು {min} ನಿಮಿಷ{traffic}. ಹೋಗೋಣ.",
        "ta": "சரி, {dest}{area}. {km} கிலோமீட்டர், சுமார் {min} நிமிஷம்{traffic}. போலாம்.",
    },
    "nav_area": {"en": " in {area}", "hi": " ({area})", "kn": " ({area})", "ta": " ({area})"},
    "nav_heavy": {"en": ", with heavy traffic near {place}", "hi": ", {place} के पास भारी ट्रैफ़िक है",
                  "kn": ", {place} ಹತ್ತಿರ ಜಾಸ್ತಿ ಟ್ರಾಫಿಕ್ ಇದೆ", "ta": ", {place} பக்கத்துல ட்ராஃபிக் அதிகம்"},
    "nav_clear": {"en": ", and traffic looks fine", "hi": ", ट्रैफ़िक ठीक है", "kn": ", ಟ್ರಾಫಿಕ್ ಪರವಾಗಿಲ್ಲ",
                  "ta": ", ட்ராஃபிக் பரவாயில்ல"},
    "nav_stopped": {
        "en": "Navigation stopped. I'm still here if you need me.",
        "hi": "नेविगेशन बंद कर दिया। ज़रूरत हो तो मैं यहीं हूँ।",
        "kn": "ನ್ಯಾವಿಗೇಶನ್ ನಿಲ್ಲಿಸಿದೆ. ಬೇಕಾದ್ರೆ ನಾನು ಇಲ್ಲೇ ಇದ್ದೀನಿ.",
        "ta": "நேவிகேஷன் நிறுத்திட்டேன். தேவைப்பட்டா நான் இங்கதான் இருக்கேன்.",
    },
    "recalculating": {"en": "Recalculating.", "hi": "रास्ता दोबारा निकाल रहा हूँ।",
                      "kn": "ದಾರಿ ಮತ್ತೆ ಲೆಕ್ಕ ಹಾಕ್ತಿದ್ದೀನಿ.", "ta": "வழியை மறுபடி கணக்கிடறேன்."},
    "turn_cue": {"en": "In {d}, {action}{onto}{then}.", "hi": "{d} बाद {action}{onto}{then}।",
                 "kn": "{d} ನಂತರ {action}{onto}{then}.", "ta": "{d}ல {action}{onto}{then}."},
    "onto": {"en": " onto {street}", "hi": ", {street} पर", "kn": ", {street} ಕಡೆ", "ta": ", {street} பக்கம்"},
    "then": {"en": ", then {action}", "hi": ", फिर {action}", "kn": ", ನಂತರ {action}", "ta": ", அப்புறம் {action}"},
    "faster_route": {
        "en": "I found a faster way via {via} that saves about {saves} minutes. Want to switch?",
        "hi": "{via} से एक तेज़ रास्ता मिला है, करीब {saves} मिनट बचेंगे। बदलें?",
        "kn": "{via} ಮೂಲಕ ವೇಗದ ದಾರಿ ಸಿಕ್ಕಿದೆ, ಸುಮಾರು {saves} ನಿಮಿಷ ಉಳಿಯುತ್ತೆ. ಬದಲಾಯಿಸೋಣವಾ?",
        "ta": "{via} வழியா வேகமான வழி இருக்கு, சுமார் {saves} நிமிஷம் மிச்சம். மாத்தலாமா?",
    },
    "companion_ask": {
        "en": "Looks like we'll be crawling for about {min} more minutes. Want to hear about {opts}?",
        "hi": "लगता है अभी करीब {min} मिनट और धीरे चलेंगे। {opts} के बारे में सुनना चाहेंगे?",
        "kn": "ಇನ್ನೂ ಸುಮಾರು {min} ನಿಮಿಷ ನಿಧಾನವಾಗಿ ಹೋಗಬೇಕು ಅನ್ಸುತ್ತೆ. {opts} ಬಗ್ಗೆ ಕೇಳ್ತೀರಾ?",
        "ta": "இன்னும் சுமார் {min} நிமிஷம் மெதுவா தான் போகணும் போல. {opts} பத்தி கேக்கணுமா?",
    },
    "companion_ask_slow": {
        "en": "Traffic's slow here. Want to hear about {opts}?",
        "hi": "यहाँ ट्रैफ़िक धीमा है। {opts} के बारे में सुनना चाहेंगे?",
        "kn": "ಇಲ್ಲಿ ಟ್ರಾಫಿಕ್ ನಿಧಾನ. {opts} ಬಗ್ಗೆ ಕೇಳ್ತೀರಾ?",
        "ta": "இங்க ட்ராஃபிக் மெதுவா இருக்கு. {opts} பத்தி கேக்கணுமா?",
    },
    "quiet_ack": {
        "en": "Sure, I'll keep quiet. Say Hey Geo whenever you need me.",
        "hi": "ठीक है, मैं चुप रहता हूँ। ज़रूरत हो तो बस 'Hey Geo' बोलिए।",
        "kn": "ಸರಿ, ಸುಮ್ಮನಿರ್ತೀನಿ. ಬೇಕಾದಾಗ 'Hey Geo' ಅನ್ನಿ.",
        "ta": "சரி, அமைதியா இருக்கேன். தேவைப்பட்டா 'Hey Geo'ன்னு சொல்லுங்க.",
    },
    "food_offer": {
        "en": "There's {name}, {dist} ahead on your {side}. Want me to remind you when we're close, or hear another option?",
        "hi": "{dist} आगे {side} तरफ़ {name} है। पास पहुँचने पर याद दिलाऊँ, या कोई और जगह बताऊँ?",
        "kn": "{dist} ಮುಂದೆ {side} ಕಡೆ {name} ಇದೆ. ಹತ್ತಿರ ಬಂದಾಗ ನೆನಪಿಸಲಾ, ಅಥವಾ ಬೇರೆ ಜಾಗ ಹೇಳಲಾ?",
        "ta": "{dist} முன்னால {side} பக்கம் {name} இருக்கு. பக்கத்துல வந்ததும் ஞாபகப்படுத்தட்டுமா, இல்ல வேற இடம் சொல்லட்டுமா?",
    },
    "company_options": {
        "en": "There are {n} companies along the way: {list}. Which one should I tell you about?",
        "hi": "रास्ते में {n} कंपनियाँ हैं: {list}। किसके बारे में बताऊँ?",
        "kn": "ದಾರಿಯಲ್ಲಿ {n} ಕಂಪನಿಗಳಿವೆ: {list}. ಯಾವುದರ ಬಗ್ಗೆ ಹೇಳಲಿ?",
        "ta": "வழியில {n} கம்பெனிங்க இருக்கு: {list}. எதைப் பத்தி சொல்லட்டும்?",
    },
    "company_item": {"en": "{name}, {where}", "hi": "{name}, {where}", "kn": "{name}, {where}", "ta": "{name}, {where}"},
    "company_brief": {
        "en": "{name} is {where}. {about}{news} Want to hear about another company?",
        "hi": "{name} {where} है। {about}{news} किसी और कंपनी के बारे में सुनें?",
        "kn": "{name} {where} ಇದೆ. {about}{news} ಬೇರೆ ಕಂಪನಿ ಬಗ್ಗೆ ಕೇಳ್ತೀರಾ?",
        "ta": "{name} {where} இருக்கு. {about}{news} வேற கம்பெனி பத்தி கேக்கணுமா?",
    },
    "where_ahead": {"en": "{dist} ahead on your {side}", "hi": "{dist} आगे {side} तरफ़", "kn": "{dist} ಮುಂದೆ {side} ಕಡೆ",
                    "ta": "{dist} முன்னால {side} பக்கம்"},
    "where_away": {"en": "about {dist} away", "hi": "करीब {dist} दूर", "kn": "ಸುಮಾರು {dist} ದೂರದಲ್ಲಿ", "ta": "சுமார் {dist} தூரத்துல"},
    "in_news": {"en": "In the news, {src} reports: {title}.", "hi": "ख़बरों में, {src} के मुताबिक: {title}।",
                "kn": "ಸುದ್ದಿಯಲ್ಲಿ, {src} ಪ್ರಕಾರ: {title}.", "ta": "செய்தியில, {src} சொல்றது: {title}."},
    "nothing_found": {
        "en": "I couldn't find anything good for that right here. Want something else?",
        "hi": "यहाँ इसके लिए कुछ अच्छा नहीं मिला। कुछ और सुनना चाहेंगे?",
        "kn": "ಇಲ್ಲಿ ಅದಕ್ಕೆ ಒಳ್ಳೆಯದು ಏನೂ ಸಿಗಲಿಲ್ಲ. ಬೇರೆ ಏನಾದ್ರೂ ಬೇಕಾ?",
        "ta": "இங்க அதுக்கு நல்லதா எதுவும் கிடைக்கல. வேற ஏதாவது வேணுமா?",
    },
    "news_followup": {"en": " Want more on any of these, or something else?", "hi": " इनमें से किसी पर और सुनें, या कुछ और?",
                      "kn": " ಇವುಗಳಲ್ಲಿ ಯಾವುದರ ಬಗ್ಗೆಯಾದ್ರೂ ಇನ್ನಷ್ಟು ಬೇಕಾ, ಅಥವಾ ಬೇರೆ ಏನಾದ್ರೂ?",
                      "ta": " இதுல ஏதாவது பத்தி இன்னும் வேணுமா, இல்ல வேற ஏதாவது?"},
})

MANEUVER = {
    "TURN_LEFT": {"en": "turn left", "hi": "बाएँ मुड़िए", "kn": "ಎಡಕ್ಕೆ ತಿರುಗಿ", "ta": "இடது பக்கம் திரும்புங்க"},
    "TURN_RIGHT": {"en": "turn right", "hi": "दाएँ मुड़िए", "kn": "ಬಲಕ್ಕೆ ತಿರುಗಿ", "ta": "வலது பக்கம் திரும்புங்க"},
    "KEEP_LEFT": {"en": "keep left", "hi": "बाएँ रहिए", "kn": "ಎಡಕ್ಕೆ ಇರಿ", "ta": "இடது பக்கமா போங்க"},
    "KEEP_RIGHT": {"en": "keep right", "hi": "दाएँ रहिए", "kn": "ಬಲಕ್ಕೆ ಇರಿ", "ta": "வலது பக்கமா போங்க"},
    "SHARP_LEFT": {"en": "take a sharp left", "hi": "तेज़ बाएँ मुड़िए", "kn": "ತೀಕ್ಷ್ಣವಾಗಿ ಎಡಕ್ಕೆ ತಿರುಗಿ", "ta": "கூர்மையா இடது திரும்புங்க"},
    "SHARP_RIGHT": {"en": "take a sharp right", "hi": "तेज़ दाएँ मुड़िए", "kn": "ತೀಕ್ಷ್ಣವಾಗಿ ಬಲಕ್ಕೆ ತಿರುಗಿ", "ta": "கூர்மையா வலது திரும்புங்க"},
    "MAKE_UTURN": {"en": "make a U-turn", "hi": "यू-टर्न लीजिए", "kn": "ಯು-ಟರ್ನ್ ತೆಗೆದುಕೊಳ್ಳಿ", "ta": "யு-டர்ன் எடுங்க"},
    "ROUNDABOUT": {"en": "go through the roundabout", "hi": "गोल चक्कर से निकलिए", "kn": "ವೃತ್ತದ ಮೂಲಕ ಹೋಗಿ", "ta": "ரவுண்டானா வழியா போங்க"},
    "STRAIGHT": {"en": "continue straight", "hi": "सीधे चलते रहिए", "kn": "ನೇರವಾಗಿ ಹೋಗಿ", "ta": "நேரா போங்க"},
    "RAMP": {"en": "take the ramp", "hi": "रैंप लीजिए", "kn": "ರ್ಯಾಂಪ್ ತೆಗೆದುಕೊಳ್ಳಿ", "ta": "ரேம்ப் எடுங்க"},
    "SERVICE_ROAD": {"en": "take the service road", "hi": "सर्विस रोड लीजिए", "kn": "ಸರ್ವಿಸ್ ರಸ್ತೆ ತೆಗೆದುಕೊಳ್ಳಿ", "ta": "சர்வீஸ் ரோடு எடுங்க"},
    "MAIN_ROAD": {"en": "join the main road", "hi": "मेन रोड पर आइए", "kn": "ಮುಖ್ಯ ರಸ್ತೆಗೆ ಸೇರಿ", "ta": "மெயின் ரோடுக்கு போங்க"},
}
MANEUVER_ALIAS = {"BEAR_LEFT": "KEEP_LEFT", "BEAR_RIGHT": "KEEP_RIGHT", "TRY_MAKE_UTURN": "MAKE_UTURN",
                  "ROUNDABOUT_CROSS": "ROUNDABOUT", "ROUNDABOUT_LEFT": "ROUNDABOUT", "ROUNDABOUT_RIGHT": "ROUNDABOUT",
                  "ROUNDABOUT_BACK": "ROUNDABOUT", "FOLLOW": "STRAIGHT", "ENTER_MOTORWAY": "RAMP",
                  "ENTER_FREEWAY": "RAMP", "ENTER_HIGHWAY": "RAMP", "ENTRANCE_RAMP": "RAMP", "TAKE_EXIT": "RAMP",
                  "MOTORWAY_EXIT_LEFT": "KEEP_LEFT", "MOTORWAY_EXIT_RIGHT": "KEEP_RIGHT",
                  "SWITCH_PARALLEL_ROAD": "SERVICE_ROAD", "SWITCH_MAIN_ROAD": "MAIN_ROAD"}


def maneuver(code: str, lang: str) -> str | None:
    key = MANEUVER_ALIAS.get(code, code)
    return MANEUVER[key].get(norm_lang(lang)) if key in MANEUVER else None


WORDS.update({
    "opt_companies": {"en": "companies around here", "hi": "आसपास की कंपनियों", "kn": "ಸುತ್ತಮುತ್ತಲಿನ ಕಂಪನಿಗಳ", "ta": "பக்கத்து கம்பெனிகள்"},
    "opt_food": {"en": "a good place to eat", "hi": "खाने की अच्छी जगह", "kn": "ಒಳ್ಳೆ ಊಟದ ಜಾಗ", "ta": "நல்ல சாப்பாட்டு இடம்"},
    "opt_news": {"en": "local news", "hi": "लोकल ख़बरों", "kn": "ಸ್ಥಳೀಯ ಸುದ್ದಿ", "ta": "உள்ளூர் செய்தி"},
    "opt_places": {"en": "interesting places nearby", "hi": "आसपास की दिलचस्प जगहों", "kn": "ಹತ್ತಿರದ ಆಸಕ್ತಿಕರ ಜಾಗಗಳ", "ta": "பக்கத்து சுவாரஸ்யமான இடங்கள்"},
    "or": {"en": " or ", "hi": " या ", "kn": " ಅಥವಾ ", "ta": " அல்லது "},
})


def options_phrase(opts: list[str], lang: str) -> str:
    words = [w("opt_" + o, lang) for o in opts]
    if len(words) == 1:
        return words[0]
    return ", ".join(words[:-1]) + w("or", lang) + words[-1]

S.update({
    "food_offer_away": {
        "en": "{name} is about {dist} away. Want another option, or something else?",
        "hi": "{name} करीब {dist} दूर है। कोई और जगह बताऊँ, या कुछ और?",
        "kn": "{name} ಸುಮಾರು {dist} ದೂರದಲ್ಲಿದೆ. ಬೇರೆ ಜಾಗ ಹೇಳಲಾ, ಅಥವಾ ಬೇರೆ ಏನಾದ್ರೂ?",
        "ta": "{name} சுமார் {dist} தூரத்துல இருக்கு. வேற இடம் சொல்லட்டுமா, இல்ல வேற ஏதாவது?",
    },
    "no_more_news": {
        "en": "That's all the fresh news I have about them. Want to hear about another company?",
        "hi": "उनके बारे में अभी इतनी ही ताज़ा ख़बर है। किसी और कंपनी के बारे में सुनें?",
        "kn": "ಅವರ ಬಗ್ಗೆ ಈಗ ಇಷ್ಟೇ ಹೊಸ ಸುದ್ದಿ ಇದೆ. ಬೇರೆ ಕಂಪನಿ ಬಗ್ಗೆ ಕೇಳ್ತೀರಾ?",
        "ta": "அவங்கள பத்தி இப்போ இவ்வளவுதான் புது செய்தி. வேற கம்பெனி பத்தி கேக்கணுமா?",
    },
    "weather": {
        "en": "It's {now} and {temp} degrees{dest}. Chance of rain in the next few hours is about {rain} percent.",
        "hi": "अभी मौसम {now} है, {temp} डिग्री{dest}। अगले कुछ घंटों में बारिश की संभावना करीब {rain} प्रतिशत है।",
        "kn": "ಈಗ {now}, {temp} ಡಿಗ್ರಿ{dest}. ಮುಂದಿನ ಕೆಲವು ಗಂಟೆಗಳಲ್ಲಿ ಮಳೆ ಸಾಧ್ಯತೆ ಸುಮಾರು {rain} ಶೇಕಡಾ.",
        "ta": "இப்போ {now}, {temp} டிகிரி{dest}. அடுத்த சில மணி நேரத்துல மழை வாய்ப்பு சுமார் {rain} சதவீதம்.",
    },
    "weather_at": {"en": " at {dest}", "hi": " ({dest} में)", "kn": " ({dest}ನಲ್ಲಿ)", "ta": " ({dest}ல)"},
    "which_one": {
        "en": "I found {a} and {b}. Which one?",
        "hi": "मुझे {a} और {b} मिले। कौन सा?",
        "kn": "{a} ಮತ್ತು {b} ಸಿಕ್ಕಿದೆ. ಯಾವುದು?",
        "ta": "{a}, {b} ரெண்டும் கிடைச்சது. எது?",
    },
})

S.setdefault("pref_like", {
    "en": "Noted, you like {topic}. I'll bring it up more often.",
    "hi": "नोट कर लिया, आपको {topic} पसंद है। अब ज़्यादा बताऊँगा।",
    "kn": "ಗಮನಿಸಿದೆ, ನಿಮಗೆ {topic} ಇಷ್ಟ. ಇನ್ನು ಹೆಚ್ಚು ಹೇಳ್ತೀನಿ.",
    "ta": "குறிச்சுக்கிட்டேன், உங்களுக்கு {topic} பிடிக்கும். இனிமே அடிக்கடி சொல்றேன்.",
})
WORDS.setdefault("companies", {"en": "companies", "hi": "कंपनियाँ", "kn": "ಕಂಪನಿಗಳು", "ta": "கம்பெனிகள்"})
WORDS.setdefault("news", {"en": "news", "hi": "ख़बरें", "kn": "ಸುದ್ದಿ", "ta": "செய்தி"})


S.update({
    "place_saved": {"en": "Saved. I'll remember this as {label}.", "hi": "सेव कर लिया। इसे {label} के तौर पर याद रखूँगा।",
                    "kn": "ಉಳಿಸಿದೆ. ಇದನ್ನು {label} ಅಂತ ನೆನಪಿಟ್ಟುಕೊಳ್ತೀನಿ.", "ta": "சேமிச்சிட்டேன். இதை {label}ன்னு ஞாபகம் வெச்சுக்கறேன்."},
    "place_unknown": {
        "en": "I don't know where {label} is yet. When you're there, say: Hey Geo, set this as {label}.",
        "hi": "मुझे अभी {label} का पता नहीं है। वहाँ पहुँचकर बोलिए: Hey Geo, इसे {label} सेट करो।",
        "kn": "{label} ಎಲ್ಲಿದೆ ಅಂತ ಇನ್ನೂ ಗೊತ್ತಿಲ್ಲ. ಅಲ್ಲಿದ್ದಾಗ ಹೇಳಿ: Hey Geo, ಇದನ್ನು {label} ಆಗಿ ಸೆಟ್ ಮಾಡು.",
        "ta": "{label} எங்கேன்னு இன்னும் தெரியல. அங்க இருக்கும்போது சொல்லுங்க: Hey Geo, இதை {label}ஆ செட் பண்ணு.",
    },
    "which_one3": {"en": "I found {a}, {b}, and {c}. Which one?", "hi": "मुझे {a}, {b} और {c} मिले। कौन सा?",
                   "kn": "{a}, {b} ಮತ್ತು {c} ಸಿಕ್ಕಿದೆ. ಯಾವುದು?", "ta": "{a}, {b}, {c} கிடைச்சது. எது?"},
    "route_chosen": {"en": "Okay, taking the route via {via}. About {min} minutes.", "hi": "ठीक है, {via} वाला रास्ता लेते हैं। करीब {min} मिनट।",
                     "kn": "ಸರಿ, {via} ದಾರಿಯಲ್ಲಿ ಹೋಗೋಣ. ಸುಮಾರು {min} ನಿಮಿಷ.", "ta": "சரி, {via} வழியா போலாம். சுமார் {min} நிமிஷம்."},
    "no_other_route": {"en": "This is the only good route right now.", "hi": "अभी यही सबसे अच्छा रास्ता है।",
                       "kn": "ಈಗ ಇದೇ ಒಳ್ಳೆಯ ದಾರಿ.", "ta": "இப்போ இதுதான் நல்ல வழி."},
})
WORDS.update({
    "home": {"en": "home", "hi": "घर", "kn": "ಮನೆ", "ta": "வீடு"},
    "office": {"en": "work", "hi": "ऑफ़िस", "kn": "ಆಫೀಸ್", "ta": "ஆபீஸ்"},
    "in": {"en": " in ", "hi": ", ", "kn": ", ", "ta": ", "},
})


# ---------------------------------------------------------------- v4: Jam Sense, jam sessions, journal, Road Watch
S.update({
    # Jam Sense opener: head + (usual) + offer
    "jam_open": {
        "en": "We're stuck{near} for about {min} minutes.",
        "hi": "हम{near} करीब {min} मिनट फँसे रहेंगे।",
        "kn": "ನಾವು{near} ಸುಮಾರು {min} ನಿಮಿಷ ಸಿಕ್ಕಿಹಾಕಿಕೊಂಡಿರ್ತೀವಿ.",
        "ta": "நாம{near} சுமார் {min} நிமிஷம் மாட்டிக்கிட்டு இருப்போம்.",
    },
    "jam_open_nomin": {
        "en": "Traffic's crawling{near}.",
        "hi": "ट्रैफ़िक{near} रेंग रहा है।",
        "kn": "ಟ್ರಾಫಿಕ್{near} ತೆವಳ್ತಾ ಇದೆ.",
        "ta": "ட்ராஃபிக்{near} ஊர்ந்துக்கிட்டு இருக்கு.",
    },
    "jam_near": {"en": " near {place}", "hi": " {place} के पास", "kn": " {place} ಹತ್ತಿರ", "ta": " {place} பக்கத்துல"},
    "jam_usual_worse": {
        "en": " That's about {d} minutes worse than your usual.",
        "hi": " यह आपके रोज़ से करीब {d} मिनट ज़्यादा है।",
        "kn": " ಇದು ನಿಮ್ಮ ಮಾಮೂಲಿಗಿಂತ ಸುಮಾರು {d} ನಿಮಿಷ ಜಾಸ್ತಿ.",
        "ta": " இது உங்க வழக்கத்தை விட சுமார் {d} நிமிஷம் அதிகம்.",
    },
    "jam_usual_better": {
        "en": " Still about {d} minutes better than your usual.",
        "hi": " फिर भी आपके रोज़ से करीब {d} मिनट कम।",
        "kn": " ಆದರೂ ನಿಮ್ಮ ಮಾಮೂಲಿಗಿಂತ ಸುಮಾರು {d} ನಿಮಿಷ ಕಡಿಮೆ.",
        "ta": " இருந்தாலும் உங்க வழக்கத்தை விட சுமார் {d} நிமிஷம் குறைவு.",
    },
    "jam_offer": {
        "en": " I can make it go faster: {opts}?",
        "hi": " टाइम पास कराऊँ: {opts}?",
        "kn": " ಟೈಮ್ ಬೇಗ ಹೋಗೋ ಹಾಗೆ ಮಾಡ್ತೀನಿ: {opts}?",
        "ta": " நேரம் சீக்கிரம் போக வைக்கறேன்: {opts}?",
    },
    "jam_reoffer": {
        "en": "Still crawling. Want {opts}?",
        "hi": "अभी भी धीमे हैं। {opts}?",
        "kn": "ಇನ್ನೂ ನಿಧಾನವೇ. {opts}?",
        "ta": "இன்னும் மெதுவாதான். {opts}?",
    },
    "jam_restuck": {
        "en": "Slowing down again. Want to pick up {what}?",
        "hi": "फिर से धीमे हो गए। {what} फिर से शुरू करें?",
        "kn": "ಮತ್ತೆ ನಿಧಾನ ಆಯ್ತು. {what} ಮುಂದುವರಿಸೋಣವಾ?",
        "ta": "மறுபடி மெதுவாயிடுச்சு. {what} தொடரலாமா?",
    },
    "jam_clearing": {
        "en": "Road's opening up. Eyes ahead.",
        "hi": "रास्ता खुल रहा है। ध्यान सड़क पर।",
        "kn": "ರಸ್ತೆ ಕ್ಲಿಯರ್ ಆಗ್ತಿದೆ. ಗಮನ ಮುಂದೆ.",
        "ta": "ரோடு கிளியர் ஆகுது. கவனம் முன்னால.",
    },
    "jam_pause": {
        "en": "Road's opening up, so let's pause {what}. Eyes ahead.",
        "hi": "रास्ता खुल रहा है, {what} यहीं रोकते हैं। ध्यान सड़क पर।",
        "kn": "ರಸ್ತೆ ಕ್ಲಿಯರ್ ಆಗ್ತಿದೆ, {what} ಇಲ್ಲೇ ನಿಲ್ಲಿಸೋಣ. ಗಮನ ಮುಂದೆ.",
        "ta": "ரோடு கிளியர் ஆகுது, {what} இங்கயே நிறுத்தி வெப்போம். கவனம் முன்னால.",
    },
    # quiz
    "quiz_intro": {
        "en": "Quick quiz, {n} questions about where we are. ",
        "hi": "छोटा सा क्विज़, हम जहाँ हैं उसके बारे में {n} सवाल। ",
        "kn": "ಚಿಕ್ಕ ಕ್ವಿಜ್, ನಾವಿರೋ ಜಾಗದ ಬಗ್ಗೆ {n} ಪ್ರಶ್ನೆಗಳು. ",
        "ta": "சின்ன க்விஸ், நாம இருக்கற இடத்தை பத்தி {n} கேள்விகள். ",
    },
    "quiz_q": {
        "en": "{q} Is it {a}, {b}, or {c}?",
        "hi": "{q} {a}, {b}, या {c}?",
        "kn": "{q} {a}, {b}, ಅಥವಾ {c}?",
        "ta": "{q} {a}, {b}, இல்ல {c}?",
    },
    "quiz_next": {"en": "Next one. ", "hi": "अगला सवाल। ", "kn": "ಮುಂದಿನ ಪ್ರಶ್ನೆ. ", "ta": "அடுத்த கேள்வி. "},
    "quiz_right": {"en": "Correct! {fact} ", "hi": "सही जवाब! {fact} ", "kn": "ಸರಿ ಉತ್ತರ! {fact} ", "ta": "சரியான பதில்! {fact} "},
    "quiz_wrong": {"en": "Not quite, it's {ans}. {fact} ", "hi": "नहीं, सही जवाब है {ans}। {fact} ",
                   "kn": "ಇಲ್ಲ, ಸರಿ ಉತ್ತರ {ans}. {fact} ", "ta": "இல்ல, சரியான பதில் {ans}. {fact} "},
    "quiz_reveal": {"en": "It's {ans}. {fact} ", "hi": "जवाब है {ans}। {fact} ", "kn": "ಉತ್ತರ {ans}. {fact} ",
                    "ta": "பதில் {ans}. {fact} "},
    "quiz_again": {"en": "Sorry, was that {a}, {b}, or {c}?", "hi": "माफ़ कीजिए, {a}, {b}, या {c}?",
                   "kn": "ಕ್ಷಮಿಸಿ, {a}, {b}, ಅಥವಾ {c}?", "ta": "மன்னிக்கணும், {a}, {b}, இல்ல {c}?"},
    "quiz_end": {
        "en": "That's {score} out of {n}. {cheer} Want another round, or something else?",
        "hi": "{n} में से {score}। {cheer} एक और राउंड, या कुछ और?",
        "kn": "{n}ರಲ್ಲಿ {score}. {cheer} ಇನ್ನೊಂದು ರೌಂಡ್, ಅಥವಾ ಬೇರೆ ಏನಾದ್ರೂ?",
        "ta": "{n}-ல {score}. {cheer} இன்னொரு ரவுண்டு, இல்ல வேற ஏதாவது?",
    },
    "quiz_cheer_top": {"en": "You know this city!", "hi": "आप तो शहर को अच्छे से जानते हैं!", "kn": "ನಿಮಗೆ ಈ ಊರು ಚೆನ್ನಾಗಿ ಗೊತ್ತು!",
                       "ta": "உங்களுக்கு இந்த ஊர் நல்லா தெரியும்!"},
    "quiz_cheer_ok": {"en": "Not bad at all.", "hi": "बढ़िया।", "kn": "ಪರವಾಗಿಲ್ಲ, ಚೆನ್ನಾಗಿದೆ.", "ta": "நல்லா இருக்கு."},
    "quiz_cheer_low": {"en": "Now you know a little more about the city.", "hi": "अब आप शहर के बारे में थोड़ा और जानते हैं।",
                       "kn": "ಈಗ ಊರಿನ ಬಗ್ಗೆ ಸ್ವಲ್ಪ ಜಾಸ್ತಿ ಗೊತ್ತಾಯ್ತು.", "ta": "இப்போ ஊரைப் பத்தி கொஞ்சம் அதிகமா தெரிஞ்சுக்கிட்டீங்க."},
    "quiz_resume": {"en": "Back to our quiz, question {n}. ", "hi": "क्विज़ पर वापस, सवाल {n}। ",
                    "kn": "ಕ್ವಿಜ್‌ಗೆ ವಾಪಸ್, ಪ್ರಶ್ನೆ {n}. ", "ta": "க்விஸுக்கு திரும்ப, கேள்வி {n}. "},
    "quiz_stop": {"en": "Okay, quiz over. You got {score} of {n}.", "hi": "ठीक है, क्विज़ ख़त्म। {n} में से {score} सही।",
                  "kn": "ಸರಿ, ಕ್ವಿಜ್ ಮುಗೀತು. {n}ರಲ್ಲಿ {score} ಸರಿ.", "ta": "சரி, க்விஸ் முடிஞ்சது. {n}-ல {score} சரி."},
    # story + phrase
    "story_more": {"en": " Want another story from around here, or something else?",
                   "hi": " यहाँ की एक और कहानी, या कुछ और?", "kn": " ಇಲ್ಲಿನ ಇನ್ನೊಂದು ಕಥೆ, ಅಥವಾ ಬೇರೆ ಏನಾದ್ರೂ?",
                   "ta": " இங்கத்த இன்னொரு கதை, இல்ல வேற ஏதாவது?"},
    "story_none": {"en": "I don't have a good story for this spot yet. Want something else?",
                   "hi": "इस जगह की कोई अच्छी कहानी अभी मेरे पास नहीं है। कुछ और?",
                   "kn": "ಈ ಜಾಗದ ಒಳ್ಳೆ ಕಥೆ ಇನ್ನೂ ನನ್ನ ಹತ್ರ ಇಲ್ಲ. ಬೇರೆ ಏನಾದ್ರೂ?",
                   "ta": "இந்த இடத்தோட நல்ல கதை இன்னும் என்கிட்ட இல்ல. வேற ஏதாவது?"},
    "phrase_teach": {
        "en": "Here's your Kannada phrase for this jam: {say}. It means {meaning}. {when} Try saying it!",
        "hi": "इस जाम के लिए एक कन्नड़ वाक्य: {say}। मतलब, {meaning}। {when} बोलकर देखिए!",
        "kn": "{say}. {meaning}. {when}",
        "ta": "இந்த ட்ராஃபிக்குக்கு ஒரு கன்னட வாக்கியம்: {say}. அர்த்தம், {meaning}. {when} சொல்லிப் பாருங்க!",
    },
    "phrase_praise": {"en": "Super, you sound like a local! Want another one, or something else?",
                      "hi": "बहुत बढ़िया, बिल्कुल लोकल लग रहे हैं! एक और, या कुछ और?",
                      "kn": "ಸೂಪರ್! ಇನ್ನೊಂದು ಬೇಕಾ?",
                      "ta": "சூப்பர், உள்ளூர்க்காரர் மாதிரியே இருக்கு! இன்னொண்ணு, இல்ல வேற ஏதாவது?"},
    # notes
    "note_saved": {"en": "Noted: {note}. I'll read it back when we arrive.",
                   "hi": "नोट कर लिया: {note}। पहुँचकर याद दिलाऊँगा।",
                   "kn": "ನೋಟ್ ಮಾಡ್ಕೊಂಡೆ: {note}. ತಲುಪಿದಾಗ ನೆನಪಿಸ್ತೀನಿ.",
                   "ta": "குறிச்சுக்கிட்டேன்: {note}. போய் சேர்ந்ததும் ஞாபகப்படுத்தறேன்."},
    "note_what": {"en": "Sure, what should I note?", "hi": "ज़रूर, क्या नोट करूँ?", "kn": "ಸರಿ, ಏನು ನೋಟ್ ಮಾಡ್ಲಿ?",
                  "ta": "சரி, என்ன குறிச்சுக்கணும்?"},
    "notes_readback": {"en": " You asked me to remember: {notes}.", "hi": " आपने याद रखने को कहा था: {notes}।",
                       "kn": " ನೀವು ನೆನಪಿಡೋಕೆ ಹೇಳಿದ್ದು: {notes}.", "ta": " நீங்க ஞாபகம் வெச்சுக்க சொன்னது: {notes}."},
    # Road Watch
    "report_saved": {"en": "Thanks, I've marked {hazard} here for other drivers.",
                     "hi": "शुक्रिया, मैंने यहाँ {hazard} दूसरे ड्राइवरों के लिए मार्क कर दिया।",
                     "kn": "ಧನ್ಯವಾದ, ಬೇರೆ ಡ್ರೈವರ್‌ಗಳಿಗಾಗಿ ಇಲ್ಲಿ {hazard} ಅಂತ ಗುರುತು ಮಾಡಿದೆ.",
                     "ta": "நன்றி, மத்த டிரைவர்களுக்காக இங்க {hazard} இருக்குன்னு குறிச்சிட்டேன்."},
    "report_what": {"en": "What did you see: a pothole, waterlogging, an accident, or a breakdown?",
                    "hi": "क्या दिखा: गड्ढा, पानी भराव, एक्सीडेंट, या खराब गाड़ी?",
                    "kn": "ಏನು ಕಂಡಿತು: ಗುಂಡಿ, ನೀರು ನಿಂತಿರೋದು, ಅಪಘಾತ, ಅಥವಾ ಕೆಟ್ಟು ನಿಂತ ಗಾಡಿ?",
                    "ta": "என்ன பார்த்தீங்க: குழி, தண்ணி தேக்கம், விபத்து, இல்ல பழுதான வண்டி?"},
    "hazard_ahead": {"en": "Heads up, someone reported {hazard} about {dist} ahead.",
                     "hi": "ध्यान दीजिए, करीब {dist} आगे किसी ने {hazard} की खबर दी है।",
                     "kn": "ಗಮನಿಸಿ, ಸುಮಾರು {dist} ಮುಂದೆ {hazard} ಇದೆ ಅಂತ ಯಾರೋ ತಿಳಿಸಿದ್ದಾರೆ.",
                     "ta": "கவனிங்க, சுமார் {dist} முன்னால {hazard} இருக்குன்னு ஒருத்தர் சொல்லியிருக்காங்க."},
    "hazard_still": {"en": "We just passed the reported {hazard}. Was it still there?",
                     "hi": "हम अभी बताए गए {hazard} के पास से निकले। क्या वह अभी भी है?",
                     "kn": "ಈಗ ತಾನೇ ತಿಳಿಸಿದ್ದ {hazard} ದಾಟಿದ್ವಿ. ಅದು ಇನ್ನೂ ಇದೆಯಾ?",
                     "ta": "இப்போதான் சொல்லப்பட்ட {hazard} தாண்டினோம். அது இன்னும் இருக்கா?"},
    "hazard_yes": {"en": "Thanks, I'll keep warning others.", "hi": "शुक्रिया, मैं दूसरों को बताता रहूँगा।",
                   "kn": "ಧನ್ಯವಾದ, ಬೇರೆಯವರಿಗೂ ಹೇಳ್ತಾ ಇರ್ತೀನಿ.", "ta": "நன்றி, மத்தவங்களுக்கும் சொல்லிக்கிட்டே இருப்பேன்."},
    "hazard_no": {"en": "Thanks, I'll clear it from the map.", "hi": "शुक्रिया, मैप से हटा देता हूँ।",
                  "kn": "ಧನ್ಯವಾದ, ಮ್ಯಾಪ್‌ನಿಂದ ತೆಗೆದುಹಾಕ್ತೀನಿ.", "ta": "நன்றி, மேப்ல இருந்து எடுத்துடறேன்."},
    "camera_ahead": {"en": "Speed camera in {dist}{limit}.", "hi": "{dist} में स्पीड कैमरा है{limit}।",
                     "kn": "{dist}ನಲ್ಲಿ ಸ್ಪೀಡ್ ಕ್ಯಾಮೆರಾ ಇದೆ{limit}.", "ta": "{dist}-ல ஸ்பீட் கேமரா இருக்கு{limit}."},
    "camera_red": {"en": "Red-light camera at the junction in {dist}.", "hi": "{dist} आगे जंक्शन पर रेड-लाइट कैमरा है।",
                   "kn": "{dist} ಮುಂದೆ ಜಂಕ್ಷನ್‌ನಲ್ಲಿ ರೆಡ್-ಲೈಟ್ ಕ್ಯಾಮೆರಾ ಇದೆ.", "ta": "{dist} முன்னால ஜங்ஷன்ல ரெட்-லைட் கேமரா இருக்கு."},
    "camera_limit": {"en": ", limit {limit}", "hi": ", लिमिट {limit}", "kn": ", ಮಿತಿ {limit}", "ta": ", வரம்பு {limit}"},
    "camera_speed": {"en": ". You're at {speed}", "hi": "। आप {speed} पर हैं", "kn": ". ನೀವು {speed}ನಲ್ಲಿ ಇದ್ದೀರ",
                     "ta": ". நீங்க {speed}-ல போறீங்க"},
    "speed_over": {"en": "Easy, the limit here is {limit}.", "hi": "आराम से, यहाँ लिमिट {limit} है।",
                   "kn": "ನಿಧಾನ, ಇಲ್ಲಿ ಮಿತಿ {limit}.", "ta": "மெதுவா, இங்க வரம்பு {limit}."},
    # running late
    "late_ask": {"en": "At this rate we'll reach at {eta}, about {late} minutes late. Want me to get a message ready?",
                 "hi": "इस रफ़्तार से हम {eta} तक पहुँचेंगे, करीब {late} मिनट देर से। मैसेज तैयार कर दूँ?",
                 "kn": "ಈ ವೇಗದಲ್ಲಿ {eta}ಕ್ಕೆ ತಲುಪ್ತೀವಿ, ಸುಮಾರು {late} ನಿಮಿಷ ತಡ. ಮೆಸೇಜ್ ರೆಡಿ ಮಾಡ್ಲಾ?",
                 "ta": "இந்த வேகத்துல {eta}-க்கு போவோம், சுமார் {late} நிமிஷம் லேட். மெசேஜ் ரெடி பண்ணட்டுமா?"},
    "late_fine": {"en": "Good news, we should make it by {eta}.", "hi": "अच्छी ख़बर, हम {eta} तक पहुँच जाएँगे।",
                  "kn": "ಒಳ್ಳೆ ಸುದ್ದಿ, {eta}ಕ್ಕೆ ತಲುಪ್ತೀವಿ.", "ta": "நல்ல செய்தி, {eta}-க்குள்ள போயிடுவோம்."},
    "late_ready": {"en": "Done. The message is on your screen. Send it once we've stopped.",
                   "hi": "हो गया। मैसेज स्क्रीन पर है, रुकने पर भेज दीजिए।",
                   "kn": "ಆಯ್ತು. ಮೆಸೇಜ್ ಸ್ಕ್ರೀನ್ ಮೇಲಿದೆ, ನಿಂತಾಗ ಕಳಿಸಿ.",
                   "ta": "ஆச்சு. மெசேஜ் ஸ்கிரீன்ல இருக்கு, நின்னதும் அனுப்புங்க."},
    "late_msg": {"en": "Running about {late} min late, reaching around {eta}. Stuck in traffic, sorry!",
                 "hi": "करीब {late} मिनट लेट हूँ, {eta} तक पहुँचूँगा। ट्रैफ़िक में फँसा हूँ, माफ़ कीजिए!",
                 "kn": "ಸುಮಾರು {late} ನಿಮಿಷ ತಡ ಆಗುತ್ತೆ, {eta}ಕ್ಕೆ ತಲುಪ್ತೀನಿ. ಟ್ರಾಫಿಕ್‌ನಲ್ಲಿ ಸಿಕ್ಕಿಹಾಕಿಕೊಂಡಿದ್ದೀನಿ, ಕ್ಷಮಿಸಿ!",
                 "ta": "சுமார் {late} நிமிஷம் லேட் ஆகும், {eta}-க்கு வந்துடுவேன். ட்ராஃபிக்ல மாட்டிக்கிட்டேன், மன்னிக்கணும்!"},
    "late_msg_eta": {"en": "Stuck in traffic, reaching around {eta}.", "hi": "ट्रैफ़िक में फँसा हूँ, {eta} तक पहुँचूँगा।",
                     "kn": "ಟ್ರಾಫಿಕ್‌ನಲ್ಲಿ ಸಿಕ್ಕಿಹಾಕಿಕೊಂಡಿದ್ದೀನಿ, {eta}ಕ್ಕೆ ತಲುಪ್ತೀನಿ.",
                     "ta": "ட்ராஃபிக்ல மாட்டிக்கிட்டேன், {eta}-க்கு வந்துடுவேன்."},
    "deadline_set": {"en": "Got it, {time}. I'll tell you if we're running late.",
                     "hi": "ठीक है, {time}। देर हो रही होगी तो बता दूँगा।",
                     "kn": "ಸರಿ, {time}. ತಡ ಆಗ್ತಿದ್ರೆ ಹೇಳ್ತೀನಿ.", "ta": "சரி, {time}. லேட் ஆனா சொல்றேன்."},
    # trip memory
    "recall_place": {"en": "{when}, I suggested {name}{onway}. Want to go there?",
                     "hi": "{when} मैंने {name} बताया था{onway}। वहाँ चलें?",
                     "kn": "{when} ನಾನು {name} ಹೇಳಿದ್ದೆ{onway}. ಅಲ್ಲಿಗೆ ಹೋಗೋಣವಾ?",
                     "ta": "{when} நான் {name} சொன்னேன்{onway}. அங்க போலாமா?"},
    "recall_company": {"en": "{when}, I told you about {name}. Want to hear about them again?",
                       "hi": "{when} मैंने आपको {name} के बारे में बताया था। फिर से सुनना चाहेंगे?",
                       "kn": "{when} ನಿಮಗೆ {name} ಬಗ್ಗೆ ಹೇಳಿದ್ದೆ. ಮತ್ತೆ ಕೇಳ್ತೀರಾ?",
                       "ta": "{when} உங்களுக்கு {name} பத்தி சொன்னேன். மறுபடி கேக்கணுமா?"},
    "recall_onway": {"en": " on the way to {dest}", "hi": ", {dest} जाते समय", "kn": ", {dest}ಗೆ ಹೋಗುವಾಗ",
                     "ta": ", {dest} போகும்போது"},
    "recall_none": {"en": "I don't remember suggesting anything like that recently.",
                    "hi": "मुझे याद नहीं कि हाल में ऐसा कुछ बताया हो।",
                    "kn": "ಇತ್ತೀಚೆಗೆ ಅಂಥದ್ದು ಏನೂ ಹೇಳಿದ ನೆನಪಿಲ್ಲ.",
                    "ta": "சமீபத்துல அப்படி எதுவும் சொன்னதா ஞாபகம் இல்ல."},
    "forget_confirm": {"en": "Delete all your saved trips? This can't be undone.",
                       "hi": "आपकी सारी सेव की हुई यात्राएँ मिटा दूँ? यह वापस नहीं होगा।",
                       "kn": "ನಿಮ್ಮ ಎಲ್ಲಾ ಉಳಿಸಿದ ಪ್ರಯಾಣಗಳನ್ನು ಅಳಿಸಲಾ? ಇದನ್ನು ವಾಪಸ್ ಪಡೆಯೋಕೆ ಆಗಲ್ಲ.",
                       "ta": "உங்க சேமிச்ச எல்லா பயணங்களையும் அழிக்கட்டுமா? திரும்ப கிடைக்காது."},
    "forget_done": {"en": "Done. I've forgotten your trips.", "hi": "हो गया। आपकी यात्राएँ भूल गया।",
                    "kn": "ಆಯ್ತು. ನಿಮ್ಮ ಪ್ರಯಾಣಗಳನ್ನು ಮರೆತೆ.", "ta": "ஆச்சு. உங்க பயணங்களை மறந்துட்டேன்."},
    # arrival recap
    "recap": {"en": "That was {min} minutes{jam}.{usual}{heard}{notes}",
              "hi": "{min} मिनट का सफ़र रहा{jam}।{usual}{heard}{notes}",
              "kn": "{min} ನಿಮಿಷದ ಪ್ರಯಾಣ{jam}.{usual}{heard}{notes}",
              "ta": "{min} நிமிஷ பயணம்{jam}.{usual}{heard}{notes}"},
    "recap_jam": {"en": ", {jam} of them stuck near {place}", "hi": ", जिसमें {jam} मिनट {place} के पास फँसे",
                  "kn": ", ಅದರಲ್ಲಿ {jam} ನಿಮಿಷ {place} ಹತ್ತಿರ ಸಿಕ್ಕಿಹಾಕಿಕೊಂಡಿದ್ವಿ",
                  "ta": ", அதுல {jam} நிமிஷம் {place} பக்கத்துல மாட்டிக்கிட்டோம்"},
    "recap_jam_any": {"en": ", {jam} of them in traffic", "hi": ", जिसमें {jam} मिनट ट्रैफ़िक में",
                      "kn": ", ಅದರಲ್ಲಿ {jam} ನಿಮಿಷ ಟ್ರಾಫಿಕ್‌ನಲ್ಲಿ", "ta": ", அதுல {jam} நிமிஷம் ட்ராஃபிக்ல"},
    "recap_faster": {"en": " {d} minutes faster than usual.", "hi": " रोज़ से {d} मिनट जल्दी।",
                     "kn": " ಮಾಮೂಲಿಗಿಂತ {d} ನಿಮಿಷ ಬೇಗ.", "ta": " வழக்கத்தை விட {d} நிமிஷம் சீக்கிரம்."},
    "recap_slower": {"en": " {d} minutes slower than usual.", "hi": " रोज़ से {d} मिनट ज़्यादा।",
                     "kn": " ಮಾಮೂಲಿಗಿಂತ {d} ನಿಮಿಷ ತಡ.", "ta": " வழக்கத்தை விட {d} நிமிஷம் லேட்."},
    "recap_heard": {"en": " Today you heard about {names}.", "hi": " आज आपने {names} के बारे में सुना।",
                    "kn": " ಇವತ್ತು ನೀವು {names} ಬಗ್ಗೆ ಕೇಳಿದ್ರಿ.", "ta": " இன்னைக்கு {names} பத்தி கேட்டீங்க."},
    "recap_quiz": {"en": " You got {score} of {n} in the quiz.", "hi": " क्विज़ में आपके {n} में से {score} सही रहे।",
                   "kn": " ಕ್ವಿಜ್‌ನಲ್ಲಿ {n} ರಲ್ಲಿ {score} ಸರಿ.", "ta": " க்விஸ்ல {n}-ல {score} சரி."},
    "recap_saved": {"en": " It's saved in your trips.", "hi": " यह आपकी यात्राओं में सेव है।",
                    "kn": " ಇದು ನಿಮ್ಮ ಪ್ರಯಾಣಗಳಲ್ಲಿ ಉಳಿದಿದೆ.", "ta": " இது உங்க பயணங்கள்ல சேமிச்சிருக்கு."},
})

WORDS.update({
    "opt_quiz": {"en": "a quick quiz", "hi": "छोटा सा क्विज़", "kn": "ಚಿಕ್ಕ ಕ್ವಿಜ್", "ta": "சின்ன க்விஸ்"},
    "opt_story": {"en": "the story of where we are", "hi": "इस जगह की कहानी", "kn": "ಈ ಜಾಗದ ಕಥೆ", "ta": "இந்த இடத்தோட கதை"},
    "opt_phrase": {"en": "a Kannada phrase", "hi": "एक कन्नड़ वाक्य", "kn": "ಒಂದು ಕನ್ನಡ ವಾಕ್ಯ", "ta": "ஒரு கன்னட வாக்கியம்"},
    "opt_resume_quiz": {"en": "finishing our quiz", "hi": "अधूरा क्विज़", "kn": "ಅರ್ಧ ಆದ ಕ್ವಿಜ್", "ta": "பாதியில நின்ன க்விஸ்"},
    "opt_resume_story": {"en": "the rest of that story", "hi": "वह अधूरी कहानी", "kn": "ಆ ಕಥೆಯ ಉಳಿದ ಭಾಗ", "ta": "அந்த கதையோட மீதி"},
    "seg_quiz": {"en": "the quiz", "hi": "क्विज़", "kn": "ಕ್ವಿಜ್", "ta": "க்விஸ்"},
    "seg_story": {"en": "the story", "hi": "कहानी", "kn": "ಕಥೆ", "ta": "கதை"},
    "seg_quiz_at": {"en": "the quiz at question {n}", "hi": "क्विज़ सवाल {n} पर", "kn": "ಕ್ವಿಜ್ ಪ್ರಶ್ನೆ {n}ರಲ್ಲಿ",
                    "ta": "க்விஸை கேள்வி {n}-ல"},
    # hazards: with an article (heads-up / report) and bare (after passing it)
    "hz_pothole": {"en": "a pothole", "hi": "गड्ढा", "kn": "ಗುಂಡಿ", "ta": "குழி"},
    "hz_waterlogging": {"en": "waterlogging", "hi": "पानी भराव", "kn": "ನೀರು ನಿಂತಿರೋದು", "ta": "தண்ணி தேக்கம்"},
    "hz_accident": {"en": "an accident", "hi": "एक्सीडेंट", "kn": "ಅಪಘಾತ", "ta": "விபத்து"},
    "hz_breakdown": {"en": "a broken-down vehicle", "hi": "खराब गाड़ी", "kn": "ಕೆಟ್ಟು ನಿಂತ ಗಾಡಿ", "ta": "பழுதான வண்டி"},
    "hz_roadwork": {"en": "road work", "hi": "सड़क का काम", "kn": "ರಸ್ತೆ ಕಾಮಗಾರಿ", "ta": "ரோடு வேலை"},
    "hz_debris": {"en": "debris on the road", "hi": "सड़क पर मलबा", "kn": "ರಸ್ತೆಯಲ್ಲಿ ಕಸ", "ta": "ரோட்டுல குப்பை"},
    "hzb_pothole": {"en": "pothole", "hi": "गड्ढे", "kn": "ಗುಂಡಿ", "ta": "குழி"},
    "hzb_waterlogging": {"en": "waterlogging", "hi": "पानी भराव", "kn": "ನೀರು ನಿಂತ ಜಾಗ", "ta": "தண்ணி தேக்கம்"},
    "hzb_accident": {"en": "accident", "hi": "एक्सीडेंट", "kn": "ಅಪಘಾತ", "ta": "விபத்து"},
    "hzb_breakdown": {"en": "breakdown", "hi": "खराब गाड़ी", "kn": "ಕೆಟ್ಟು ನಿಂತ ಗಾಡಿ", "ta": "பழுதான வண்டி"},
    "hzb_roadwork": {"en": "road work", "hi": "सड़क के काम", "kn": "ರಸ್ತೆ ಕಾಮಗಾರಿ", "ta": "ரோடு வேலை"},
    "hzb_debris": {"en": "debris", "hi": "मलबे", "kn": "ಕಸ", "ta": "குப்பை"},
    "kmh": {"en": "{n}", "hi": "{n}", "kn": "{n}", "ta": "{n}"},
})


def kmh(n: float, lang: str) -> str:
    return w("kmh", lang).format(n=int(round(n)))
