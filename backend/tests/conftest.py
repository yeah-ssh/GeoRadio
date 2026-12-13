import os
import tempfile
import sys
from pathlib import Path

os.environ.setdefault("DEMO_MODE", "1")
os.environ["SARVAM_API_KEY"] = ""   # tests never call paid/remote APIs
os.environ["TOMTOM_API_KEY"] = ""
# never touch the real data/georadio.db: trips, reports and prefs go to a throwaway file
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="geo-tests-"), "test.db")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
