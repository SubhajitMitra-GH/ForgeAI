"""Entry point for the hosted website (Streamlit Community Cloud runs this file).

Hosted mode: Groq's free online open models with each visitor's own key, and private bots
per visitor. The local app (`./forge web`) does not use this file.
Not in the PDF (optional): the owner's chosen way to host the web UI.
"""

import os
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.environ["FORGE_HOSTED"] = "1"
os.environ["FORGE_BACKEND"] = "groq"
os.environ.pop("GROQ_API_KEY", None)  # only visitors' own keys are ever used

runpy.run_path(str(ROOT / "forgeai" / "web.py"), run_name="__main__")
