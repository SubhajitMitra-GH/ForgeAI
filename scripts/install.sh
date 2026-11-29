#!/usr/bin/env bash
# One-line install of ForgeAI (macOS or Linux):
#   curl -fsSL https://raw.githubusercontent.com/SubhajitMitra-GH/ForgeAI/main/scripts/install.sh | bash
# Downloads ForgeAI, installs its Python packages, then asks where the models run:
# local (checks Ollama, offers to download the models) or Groq's free online models.
# Not in the PDF (optional): the owner's chosen way to "host" it.
set -euo pipefail

REPO="${FORGEAI_REPO:-https://github.com/SubhajitMitra-GH/ForgeAI.git}"
DIR="${FORGEAI_DIR:-$HOME/ForgeAI}"

say() { printf '\n==> %s\n' "$*"; }
die() { printf '\n%s\n' "$*" >&2; exit 1; }

command -v git >/dev/null || die "git is needed. macOS: xcode-select --install   Linux: sudo apt install git"
PY=$(command -v python3.12 || true)
[ -n "$PY" ] || die "Python 3.12 is needed. macOS: brew install python@3.12   Linux: sudo apt install python3.12 python3.12-venv"

if [ -d "$DIR/.git" ]; then
  say "Updating ForgeAI in $DIR"
  git -C "$DIR" pull --ff-only
else
  [ -e "$DIR" ] && die "$DIR already exists and is not ForgeAI. Set FORGEAI_DIR to another folder."
  say "Downloading ForgeAI to $DIR"
  git clone --depth 1 "$REPO" "$DIR"
fi
cd "$DIR"

say "Installing Python packages (a minute or two)"
[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt
chmod +x forge

if [ -t 1 ] && [ -r /dev/tty ]; then
  say "Choose local or online models"
  ./forge setup < /dev/tty
else
  echo "Run '$DIR/forge setup' to choose local or online models."
fi

say "Done. Start it with:"
echo "  cd $DIR && ./forge web     # the website, on this computer"
echo "  cd $DIR && ./forge         # the terminal app"
