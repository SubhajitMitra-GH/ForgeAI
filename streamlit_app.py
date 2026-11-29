"""Entry point for the hosted website on Streamlit Community Cloud.

The app lives in code/; this file only starts it, so the live app's address and settings stay
the same. Locally, use `cd code && ./forge web` instead.
"""

import runpy
from pathlib import Path

runpy.run_path(str(Path(__file__).resolve().parent / "code" / "streamlit_app.py"),
               run_name="__main__")
