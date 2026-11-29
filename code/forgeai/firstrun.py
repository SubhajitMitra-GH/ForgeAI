"""First-run setup: local models or Groq's free online models (owner-requested; not in the PDF).

`./forge setup` (also offered automatically the first time the app, chat or web UI starts).
- Local: checks Ollama is installed and running, and offers to download the 3 models.
- Online: Groq free tier, open models only, with its limits explained; asks for a free key.
The choice is saved in ~/.forgeai/config.json (readable only by you). Real environment
variables always win over the file, and `forge run --auto` (the reviewers' command) never
asks: with no choice saved it uses local models, as before.
"""

from __future__ import annotations

import getpass
import json
import os
import shutil
import subprocess
from pathlib import Path

CONFIG = Path(os.environ.get("FORGEAI_HOME", Path.home() / ".forgeai")) / "config.json"
KEYS = {"backend": "FORGE_BACKEND", "groq_key": "GROQ_API_KEY"}
LOCAL_MODELS = [("qwen3.5:9b", "6.6 GB"), ("qwen3.5:4b", "3.4 GB"), ("nomic-embed-text", "0.3 GB")]
ONLINE_LIMITS = ("Groq free tier: open models only, about 8,000 tokens a minute and 200,000 a "
                 "day per model. That is roughly 3 chat answers a minute and building a few bots "
                 "a day. Testing a bot is not possible online (too many calls). Your documents "
                 "and questions are sent to Groq.")


def load() -> dict:
    """Apply the saved choice as defaults; real environment variables win."""
    try:
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    for k, env in KEYS.items():
        if cfg.get(k):
            os.environ.setdefault(env, cfg[k])
    return cfg


def configured() -> bool:
    return CONFIG.is_file() or "FORGE_BACKEND" in os.environ


def save(cfg: dict) -> None:
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    CONFIG.chmod(0o600)  # the key is a secret: owner read/write only
    for k, env in KEYS.items():
        if cfg.get(k):
            os.environ[env] = cfg[k]


def ollama_status() -> tuple[str, list[str]]:
    """('missing' | 'stopped' | 'running', models not yet downloaded)."""
    if not shutil.which("ollama"):
        return "missing", [m for m, _ in LOCAL_MODELS]
    try:
        import ollama
        from .llm import Settings
        installed = {m.model for m in ollama.Client(host=Settings(backend="ollama").host,
                                                     timeout=5).list().models}
    except Exception:
        return "stopped", []
    return "running", [m for m, _ in LOCAL_MODELS
                       if m not in installed and f"{m}:latest" not in installed]


def run_setup(ask=input, ask_secret=getpass.getpass, say=print, pull=None) -> dict | None:
    try:
        return _setup(ask, ask_secret, say, pull)
    except (EOFError, KeyboardInterrupt):  # Ctrl+D / Ctrl+C, or no keyboard at all
        say("\nSetup cancelled; nothing changed. Run `./forge setup` any time.")
        return None


def _setup(ask, ask_secret, say, pull) -> dict | None:
    say("\nForgeAI setup: where should the AI models run?\n"
        "  1  Local (recommended): on this computer. Private, no limits, works offline.\n"
        "     Needs Ollama, about 10 GB of disk and 16 GB of RAM.\n"
        "  2  Online: Groq's free open models. Nothing to download, but limited.\n"
        f"     {ONLINE_LIMITS}")
    status, missing = ollama_status()
    say({"missing": "\nOllama: not installed.",
         "stopped": "\nOllama: installed but not running.",
         "running": "\nOllama: running" + (f"; missing models: {', '.join(missing)}." if missing
                                           else "; all models present.")}[status])
    choice = ask("Choose 1 or 2 [1]: ").strip() or "1"
    if choice == "2":
        return _online(ask_secret, say)
    if choice != "1":
        say("Nothing changed.")
        return None
    return _local(status, missing, ask, say, pull or _pull)


def _local(status, missing, ask, say, pull) -> dict | None:
    if status == "missing":
        say("Install Ollama first (free): https://ollama.com/download  (macOS: `brew install "
            "ollama` also works). Then run `ollama serve` and `./forge setup` again.")
        return None
    if status == "stopped":
        say("Start Ollama in another terminal with `ollama serve`, then run `./forge setup` again.")
        return None
    if missing:
        sizes = dict(LOCAL_MODELS)
        say("To download: " + ", ".join(f"{m} ({sizes[m]})" for m in missing))
        if (ask("Download them now? [Y/n]: ").strip().lower() or "y") != "y":
            say("Not downloaded. Run `./forge setup` again when you are ready.")
            return None
        for m in missing:
            if pull(m) != 0:
                say(f"Downloading {m} failed. Check your connection and run `./forge setup` again.")
                return None
    cfg = {"backend": "ollama"}
    save(cfg)
    say(f"Saved: local models. ({CONFIG})")
    return cfg


def _pull(model: str) -> int:
    return subprocess.call(["ollama", "pull", model])  # shows Ollama's own progress bar


def _online(ask_secret, say) -> dict | None:
    say("\nGet a free key at https://console.groq.com/keys (needs a free account).\n"
        + ONLINE_LIMITS)
    key = ask_secret("Paste your Groq key (hidden; Enter to cancel): ").strip()
    if not key:
        say("Nothing changed.")
        return None
    from .llm import LLM, LLMError, Settings
    from .schemas import YesNo
    try:  # one tiny call proves the key works before saving it
        LLM(Settings(backend="groq", groq_key=key)).ask("Is 2 bigger than 1?", YesNo,
                                                        purpose="setup_check")
    except LLMError as e:
        say(f"The key did not work: {e}")
        return None
    cfg = {"backend": "groq", "groq_key": key}
    save(cfg)
    say(f"Saved: online mode, Groq free tier. ({CONFIG}, readable only by you)")
    return cfg
