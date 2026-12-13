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
SARVAM_TTS_MODEL = os.getenv("SARVAM_TTS_MODEL", "bulbul:v3")
SARVAM_TTS_SPEAKER = os.getenv("SARVAM_TTS_SPEAKER", "priya")
# the "-conversations" variant answers in ~0.3 s; plain sarvam-105b reasons for 5-10 s first
SARVAM_LLM_MODEL = os.getenv("SARVAM_LLM_MODEL", "sarvam-105b-conversations")

TOMTOM_API_KEY = os.getenv("TOMTOM_API_KEY", "").strip()
TOMTOM_TRAVEL_MODE = os.getenv("TOMTOM_TRAVEL_MODE", "car")

# Which tab opens by default. Each browser session picks its own mode (Drive = live, Demo = simulated).
DEMO_MODE = _flag("DEMO_MODE", "0")
USE_LLM = _flag("USE_LLM", "1") and bool(SARVAM_API_KEY)
USE_SARVAM_VOICE = _flag("USE_SARVAM_VOICE", "1") and bool(SARVAM_API_KEY)

# Companion pacing (seconds)
COMPANION_QUIET_S = float(os.getenv("COMPANION_QUIET_S", "45"))   # Geo stays quiet at least this long before offering
COMPANION_ASK_GAP_S = float(os.getenv("COMPANION_ASK_GAP_S", "240"))  # min gap between unprompted offers
STUCK_SPEED_KMH = float(os.getenv("STUCK_SPEED_KMH", "8"))
STUCK_AFTER_S = float(os.getenv("STUCK_AFTER_S", "40"))
ROUTE_POLL_S = float(os.getenv("ROUTE_POLL_S", "75"))
# Demo rides are compressed, so pacing is too
DEMO_COMPANION_QUIET_S = float(os.getenv("DEMO_COMPANION_QUIET_S", "8"))
DEMO_COMPANION_ASK_GAP_S = float(os.getenv("DEMO_COMPANION_ASK_GAP_S", "35"))
DEMO_STUCK_AFTER_S = float(os.getenv("DEMO_STUCK_AFTER_S", "4"))

# Jam Sense: when the road turns red under you, Geo opens a conversation by itself.
JAM_OPEN_AFTER_S = float(os.getenv("JAM_OPEN_AFTER_S", "12"))    # crawling this long inside a known jam -> open
JAM_FLOW_RATIO = float(os.getenv("JAM_FLOW_RATIO", "0.45"))      # TomTom current/free-flow speed below this = red
JAM_CLEAR_KMH = float(os.getenv("JAM_CLEAR_KMH", "20"))          # moving faster than this ...
JAM_CLEAR_AFTER_S = float(os.getenv("JAM_CLEAR_AFTER_S", "15"))  # ... for this long = the jam is clearing
JAM_REOFFER_S = float(os.getenv("JAM_REOFFER_S", "180"))         # gentle second offer within the same jam
FLOW_POLL_S = float(os.getenv("FLOW_POLL_S", "45"))              # TomTom flow check while slow (free quota aware)
TRIP_IDLE_END_S = float(os.getenv("TRIP_IDLE_END_S", "300"))     # free drive: parked this long ends the trip
DEMO_JAM_OPEN_AFTER_S = float(os.getenv("DEMO_JAM_OPEN_AFTER_S", "3"))
DEMO_JAM_CLEAR_AFTER_S = float(os.getenv("DEMO_JAM_CLEAR_AFTER_S", "3"))
DEMO_JAM_REOFFER_S = float(os.getenv("DEMO_JAM_REOFFER_S", "40"))
DEMO_STUCK_SPEED_KMH = STUCK_SPEED_KMH

# Road Watch: speed limits, enforcement cameras and driver-reported hazards
SPEED_TOLERANCE = float(os.getenv("SPEED_TOLERANCE", "1.1"))     # over the limit by more than 10% -> one reminder

USER_AGENT = "GeoRadio-hackathon/0.2"
DB_PATH = Path(os.getenv("DB_PATH", str(DATA / "georadio.db")))


def features() -> dict:
    return {
        "default_mode": "demo" if DEMO_MODE else "drive",
        "sarvam_voice": USE_SARVAM_VOICE,
        "llm": USE_LLM,
        "live_traffic": bool(TOMTOM_API_KEY),
    }
