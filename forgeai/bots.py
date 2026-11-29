"""Saved bots: create, list, find, delete (owner-requested terminal app; not in the PDF).

A bot is a folder under bots/<name>/ that holds everything it needs, so it keeps working
when the original files move:  brief.txt, docs/ (copies), requirements.*, agent.yaml, and,
if it was tested, evals + rounds + report.md. The two committed demos in runs/ are listed
as read-only "demo" bots: they are the PDF's required proof, so they cannot be deleted here.
"""

from __future__ import annotations

import contextvars
import ipaddress
import json
import re
import shutil
import socket
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .docs import MAX_FILE_MB

ROOT = Path(__file__).resolve().parents[1]
BOTS_DIR = ROOT / "bots"
DEMOS_DIR = ROOT / "runs"
SUPPORTED = {".pdf", ".csv", ".tsv", ".txt", ".md", ".docx"}
CONTENT_TYPES = {"application/pdf": ".pdf", "text/csv": ".csv", "text/plain": ".txt",
                 "text/markdown": ".md", "text/tab-separated-values": ".tsv",
                 "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx"}
DOWNLOAD_TIMEOUT_S = 30
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")

# Hosted website: each visitor gets a private bots folder, and only public https links are
# fetched (never files on the server, never internal addresses). Unset in the local app.
_VISITOR_DIR: contextvars.ContextVar[Path | None] = contextvars.ContextVar("visitor_dir",
                                                                          default=None)


def use_visitor_dir(folder: Path | None) -> None:
    _VISITOR_DIR.set(folder)


def hosted() -> bool:
    return _VISITOR_DIR.get() is not None


def bots_dir() -> Path:
    return _VISITOR_DIR.get() or BOTS_DIR


@dataclass
class Bot:
    name: str
    folder: Path
    kind: str  # "mine" or "demo"
    created: str = ""
    documents: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    scope: str = ""
    score: str = ""  # latest test result, e.g. "20/26", or "" if never tested

    @property
    def agent(self) -> Path:
        return self.folder / "agent.yaml"


def clean_name(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40]


def check_new_name(name: str) -> str | None:
    """None if the name can be used, else why not."""
    if not NAME_RE.match(name):
        return "use 2-40 lowercase letters, digits or dashes, starting with a letter or digit"
    if find(name):
        return f"a bot called '{name}' already exists"
    return None


def _read(bot_dir: Path, kind: str) -> Bot | None:
    import yaml
    path = bot_dir / "agent.yaml"
    if not path.is_file():
        return None
    try:
        d = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return None
    meta = {}
    if (bot_dir / "bot.json").is_file():
        meta = json.loads((bot_dir / "bot.json").read_text(encoding="utf-8"))
    rounds = sorted((bot_dir / "rounds").glob("round*/scorecard.json")) if (bot_dir / "rounds").is_dir() else []
    score = ""
    if rounds:
        best = max(rounds, key=lambda p: int(re.sub(r"\D", "", p.parent.name) or 0))
        c = json.loads(best.read_text(encoding="utf-8"))
        score = f"{c['passed']}/{c['total']}"
    docs_dir = (bot_dir / d.get("documents", "docs")).resolve()
    return Bot(name=bot_dir.name, folder=bot_dir, kind=kind, created=meta.get("created", ""),
               documents=sorted(p.name for p in docs_dir.iterdir()
                                if p.is_file() and not p.name.startswith(".")) if docs_dir.is_dir() else [],
               tools=[t["name"] for t in d.get("tools", [])],
               scope=(d.get("system_prompt", {}) or {}).get("scope", ""), score=score)


def list_bots() -> list[Bot]:
    found = []
    for base, kind in ((bots_dir(), "mine"), (DEMOS_DIR, "demo")):
        if base.is_dir():
            for sub in sorted(base.iterdir()):
                if sub.is_dir() and ".prev-" not in sub.name:
                    b = _read(sub, kind)
                    if b:
                        found.append(b)
    return found


def find(name_or_number: str) -> Bot | None:
    bots = list_bots()
    key = name_or_number.strip()
    if key.isdigit() and 1 <= int(key) <= len(bots):
        return bots[int(key) - 1]
    return next((b for b in bots if b.name == key.lower()), None)


def delete(bot: Bot) -> None:
    if bot.kind != "mine" or bot.folder.parent.resolve() != bots_dir().resolve():
        raise ValueError(f"'{bot.name}' is a demo (the assignment's required proof); "
                         "it cannot be deleted from here")
    shutil.rmtree(bot.folder)


TEST_OUTPUTS = ("rounds", "evals.json", "evals.md", "evalgen_prompts.jsonl", "iterations.json",
                "iterations.md", "report.md")


def clear_test_results(folder: Path) -> None:
    for p in TEST_OUTPUTS:
        target = folder / p
        shutil.rmtree(target) if target.is_dir() else target.unlink(missing_ok=True)


def write_meta(folder: Path, sources: list[str]) -> None:
    (folder / "bot.json").write_text(json.dumps(
        {"created": datetime.now().strftime("%Y-%m-%d %H:%M"), "sources": sources}, indent=2),
        encoding="utf-8")


# ---------------------------------------------------------------- collecting documents


def collect(sources: list[str], dest: Path, say=print) -> list[str]:
    """Copy files / folders and download https links into dest. Returns what was added.
    Unsupported or too-large items are reported and skipped, never silently dropped."""
    dest.mkdir(parents=True, exist_ok=True)
    added: list[str] = []
    for raw in sources:
        src = raw.strip().strip("'\"")
        if not src:
            continue
        try:
            if re.match(r"^https?://", src, re.I):
                added.append(_download(src, dest))
            elif hosted():
                raise ValueError("on the website only links to files work (no paths); "
                                 "upload the file instead")
            else:
                p = Path(src).expanduser()
                if p.is_dir():
                    files = [f for f in sorted(p.rglob("*")) if f.is_file()
                             and not any(part.startswith(".") for part in f.relative_to(p).parts)]
                    for f in files:
                        if f.suffix.lower() in SUPPORTED:
                            added.append(_copy(f, dest))
                        else:
                            say(f"skipped {f.name}: {f.suffix or 'no extension'} is not a supported type")
                elif p.is_file():
                    if p.suffix.lower() not in SUPPORTED:
                        raise ValueError(f"{p.suffix or 'no extension'} is not a supported type "
                                         f"({', '.join(sorted(SUPPORTED))})")
                    added.append(_copy(p, dest))
                else:
                    raise ValueError("no such file or folder")
        except (ValueError, OSError) as e:
            say(f"skipped {src}: {e}")
    return added


def _unique(dest: Path, name: str) -> Path:
    target, n = dest / name, 2
    while target.exists():
        target = dest / f"{Path(name).stem}-{n}{Path(name).suffix}"
        n += 1
    return target


def _copy(f: Path, dest: Path) -> str:
    if f.stat().st_size > MAX_FILE_MB * 1024 * 1024:
        raise ValueError(f"larger than {MAX_FILE_MB} MB")
    target = _unique(dest, f.name)
    shutil.copy2(f, target)
    return target.name


def save_upload(filename: str, data: bytes, dest: Path) -> str:
    """A file uploaded in the web UI: same type and size rules as collect(); our own safe name."""
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(filename).name).lstrip(".") or "upload"
    if Path(name).suffix.lower() not in SUPPORTED:
        raise ValueError(f"{filename}: {Path(name).suffix or 'no extension'} is not a supported "
                         f"type ({', '.join(sorted(SUPPORTED))})")
    if len(data) > MAX_FILE_MB * 1024 * 1024:
        raise ValueError(f"{filename}: larger than {MAX_FILE_MB} MB")
    dest.mkdir(parents=True, exist_ok=True)
    target = _unique(dest, name)
    target.write_bytes(data)
    return target.name


def check_public_url(url: str) -> None:
    """Hosted website: refuse links to the server itself or private networks."""
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("only http(s) links are supported")
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80))
    except OSError as e:
        raise ValueError(f"cannot find {u.hostname}") from e
    for info in infos:
        if not ipaddress.ip_address(info[4][0].split("%")[0]).is_global:
            raise ValueError("links to private or local addresses are not allowed")


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_public_url(newurl)  # every hop, not just the first link
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download(url: str, dest: Path) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "ForgeAI/1.0"})
    fetch = urllib.request.urlopen
    if hosted():
        check_public_url(url)
        fetch = urllib.request.build_opener(_CheckedRedirects).open
    with fetch(req, timeout=DOWNLOAD_TIMEOUT_S) as r:
        ctype = (r.headers.get_content_type() or "").lower()
        name = Path(urllib.parse.unquote(urllib.parse.urlparse(r.geturl()).path)).name
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", name) or "download"
        ext = Path(name).suffix.lower()
        if ext not in SUPPORTED:
            ext = CONTENT_TYPES.get(ctype, "")
            if not ext:
                raise ValueError(f"the link is not a PDF/CSV/TXT/MD/DOCX file (it is {ctype or 'unknown'}). "
                                 "Web pages are not supported: give a direct link to a file")
            name = f"{Path(name).stem or 'download'}{ext}"
        limit = int(MAX_FILE_MB * 1024 * 1024)
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"larger than {MAX_FILE_MB} MB")
    target = _unique(dest, name)
    target.write_bytes(data)
    return target.name
