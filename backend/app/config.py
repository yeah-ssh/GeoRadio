import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
WEB = ROOT / "web"
load_dotenv(ROOT / ".env")


def _flag(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


SARVAM_API_KEY = os.getenv("SARVAM_API_KEY", "").strip()
SARVAM_BASE = os.getenv("SARVAM_BASE", "https://api.sarvam.ai").rstrip("/")
SARVAM_STT_MODEL = os.getenv("SARVAM_STT_MODEL", "saaras:v3")
SARVAM_TTS_MODEL = os.getenv("SARVAM_TTS_MODEL", "bulbul:v2")
SARVAM_TTS_SPEAKER = os.getenv("SARVAM_TTS_SPEAKER", "anushka")
SARVAM_LLM_MODEL = os.getenv("SARVAM_LLM_MODEL", "sarvam-105b")

TOMTOM_API_KEY = os.getenv("TOMTOM_API_KEY", "").strip()
TOMTOM_TRAVEL_MODE = os.getenv("TOMTOM_TRAVEL_MODE", "car")  # car | motorcycle

DEMO_MODE = _flag("DEMO_MODE", "1")
USE_LLM = _flag("USE_LLM", "1") and bool(SARVAM_API_KEY)
USE_SARVAM_VOICE = _flag("USE_SARVAM_VOICE", "1") and bool(SARVAM_API_KEY)

# Radio director pacing (seconds). Demo defaults are short so a 3-minute demo shows everything.
FILLER_GAP_S = float(os.getenv("FILLER_GAP_S", "10" if DEMO_MODE else "25"))
POI_SPOT_GAP_S = float(os.getenv("POI_SPOT_GAP_S", "45" if DEMO_MODE else "240"))
TRAFFIC_POLL_S = float(os.getenv("TRAFFIC_POLL_S", "5" if DEMO_MODE else "60"))

USER_AGENT = "GeoRadio-hackathon/0.1"
DB_PATH = Path(os.getenv("DB_PATH", str(DATA / "georadio.db")))


def features() -> dict:
    return {
        "demo_mode": DEMO_MODE,
        "sarvam_voice": USE_SARVAM_VOICE,
        "llm": USE_LLM,
        "live_traffic": bool(TOMTOM_API_KEY),
    }
