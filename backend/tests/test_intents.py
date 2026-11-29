import pytest

from app.intents import choose, classify, wants_another, wants_more, yes_no


@pytest.mark.parametrize("text,expected", [
    ("haan", True), ("yes please", True), ("ಹೌದು", True), ("சரி", True), ("हाँ कर दो", True),
    ("nahi", False), ("no thanks", False), ("ಬೇಡ", False), ("வேண்டாம்", False), ("नहीं", False),
    ("what is the capital of france and why", None),
])
def test_yes_no(text, expected):
    assert yes_no(text) is expected


@pytest.mark.parametrize("text,name,extra", [
    ("How long to reach office?", "eta", {"place": "office"}),
    ("office pahunchne mein kitna time lagega", "eta", {"place": "office"}),
    ("ಆಫೀಸ್ ತಲುಪಲು ಎಷ್ಟು ಹೊತ್ತು", "eta", {"place": "office"}),
    ("Where's the nearest petrol pump?", "nearby", {"category": "fuel"}),
    ("ಹತ್ತಿರದ ಪೆಟ್ರೋಲ್ ಬಂಕ್ ಎಲ್ಲಿ?", "nearby", {"category": "fuel"}),
    ("பக்கத்துல பெட்ரோல் பங்க் எங்க?", "nearby", {"category": "fuel"}),
    ("koi accha dosa milega aage?", "nearby", {"category": "dosa"}),
    ("play tech news", "news", {"topic": "tech"}),
    ("cricket ki khabar sunao", "news", {"topic": "cricket"}),
    ("skip this", "skip", {}),
    ("अगला", "skip", {}),
    ("please be quiet", "quiet", {}),
    ("chup raho yaar", "quiet", {}),
    ("Hey Geo, take me to Manyata Tech Park", "destination", {"query": "Manyata Tech Park"}),
    ("what companies are around here", "companies", {}),
    ("will it rain on the way", "weather", {}),
    ("stop navigation", "stop_nav", {}),
    ("I don't like politics news about cricket", "dislike", {"topic": "cricket"}),
    ("I love tech", "like", {"topic": "tech"}),
    ("what do you know about me", "profile", {}),
    ("where am I", "where", {}),
    ("take me to Koramangala", "destination", {}),
    ("how is the traffic ahead", "traffic", {}),
])
def test_classify(text, name, extra):
    it = classify(text)
    assert it is not None and it.name == name, (text, it)
    for k, v in extra.items():
        assert getattr(it, k) == v, (text, k, getattr(it, k))


def test_unknown_goes_to_llm():
    assert classify("tell me a joke about bangalore") is None
    assert classify("what is Flipkart building these days") is None


@pytest.mark.parametrize("text,expected", [
    ("companies", "companies"), ("tell me about tech companies", "companies"), ("ಕಂಪನಿಗಳ ಬಗ್ಗೆ ಹೇಳು", "companies"),
    ("I'm hungry", "food"), ("sure, food", "food"), ("खाना", "food"), ("சாப்பாடு", "food"),
    ("news please", "news"), ("ಸುದ್ದಿ", "news"), ("hmm not sure", None),
])
def test_companion_choice(text, expected):
    assert choose(text) == expected


def test_followup_words():
    assert wants_another("tell me another one") and wants_another("koi aur") and not wants_another("okay")
    assert wants_more("tell me more") and wants_more("aur batao") and not wants_more("no")
