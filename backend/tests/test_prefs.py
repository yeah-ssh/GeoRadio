import random

from app.prefs import Prefs


def test_learning_shifts_mix(tmp_path):
    p = Prefs(tmp_path / "t.db")
    rng = random.Random(0)
    base = sum(p.pick_topic("u", rng=rng) == "tech" for _ in range(500))
    for _ in range(3):
        p.bump("u", "tech", 2, "explicit")
        p.bump("u", "business", -1, "skip")
    p.bump("u", "business", -1, "skip")
    rng = random.Random(0)
    picks = [p.pick_topic("u", rng=rng) for _ in range(500)]
    assert picks.count("tech") > base * 2
    assert "business" not in picks          # score -4 -> excluded
    likes, dislikes = p.summary("u")
    assert likes[0] == "tech" and "business" in dislikes
