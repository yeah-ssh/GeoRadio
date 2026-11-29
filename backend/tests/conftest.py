import os
import sys
from pathlib import Path

os.environ.setdefault("DEMO_MODE", "1")
os.environ["SARVAM_API_KEY"] = ""   # tests never call paid/remote APIs
os.environ["TOMTOM_API_KEY"] = ""
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
