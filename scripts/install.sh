#!/usr/bin/env bash
# One-line install of ForgeAI (macOS or Linux):
#   curl -fsSL https://raw.githubusercontent.com/SubhajitMitra-GH/ForgeAI/main/scripts/install.sh | bash
# Downloads ForgeAI, installs its Python packages, then asks where the models run:
# local (checks Ollama, offers to download the models) or Groq's free online models.
# Not in the PDF (optional): the owner's chosen way to share it.
set -euo pipefail

REPO="${FORGEAI_REPO:-https://github.com/SubhajitMitra-GH/ForgeAI.git}"
DIR="${FORGEAI_DIR:-$HOME/ForgeAI}"
LOG="$(mktemp -t forgeai-install.XXXXXX)"
STEPS=4

# ---------------------------------------------------------------- look and feel
if [ -t 1 ] && [ "${TERM:-dumb}" != "dumb" ]; then
  B=$'\033[1m'; D=$'\033[2m'; R=$'\033[0m'
  OR=$'\033[38;5;208m'; GR=$'\033[32m'; RD=$'\033[31m'; CY=$'\033[36m'
  FANCY=1
else
  B=""; D=""; R=""; OR=""; GR=""; RD=""; CY=""; FANCY=0
fi

banner() {
  printf '\n%s' "$OR$B"
  printf '   ███████  ██████  ██████   ██████  ███████      █████  ██\n'
  printf '   ██      ██    ██ ██   ██ ██       ██          ██   ██ ██\n'
  printf '   █████   ██    ██ ██████  ██   ███ █████       ███████ ██\n'
  printf '   ██      ██    ██ ██   ██ ██    ██ ██          ██   ██ ██\n'
  printf '   ██       ██████  ██   ██  ██████  ███████     ██   ██ ██\n'
  printf '%s\n   %sthe agent that builds agents · installer%s\n\n' "$R" "$D" "$R"
}

step()  { printf '%s[%s/%s]%s %s%s%s\n' "$OR$B" "$1" "$STEPS" "$R" "$B" "$2" "$R"; }
ok()    { printf '      %s✓%s %s\n' "$GR" "$R" "$1"; }
info()  { printf '      %s%s%s\n' "$D" "$1" "$R"; }
fail()  {
  printf '\n      %s✗ %s%s\n' "$RD$B" "$1" "$R" >&2
  [ -n "${2:-}" ] && printf '        %s\n' "$2" >&2
  exit 1
}

# run a slow command with a spinner and a timer; on failure show the end of its output
spin() {
  local label="$1"; shift
  local start=$SECONDS
  "$@" >>"$LOG" 2>&1 &
  local pid=$! i=0
  local frames=(⠋ ⠙ ⠹ ⠸ ⠼ ⠴ ⠦ ⠧ ⠇ ⠏)  # an array: works in macOS's bash 3.2 too
  if [ "$FANCY" = 1 ]; then
    printf '\033[?25l'  # hide the cursor while spinning
    while kill -0 "$pid" 2>/dev/null; do
      printf '\r      %s%s%s %s %s(%ss)%s ' "$CY" "${frames[i++ % 10]}" "$R" "$label" "$D" \
        "$((SECONDS - start))" "$R"
      sleep 0.1
    done
    printf '\r\033[K\033[?25h'
  else
    info "${label}…"
  fi
  if wait "$pid"; then
    ok "$label ${D}($((SECONDS - start))s)${R}"
  else
    printf '\n%s' "$D"; tail -n 15 "$LOG" | sed 's/^/        /'; printf '%s' "$R"
    fail "$label failed" "Full log: $LOG"
  fi
}
trap 'if [ "$FANCY" = 1 ]; then printf "\033[?25h"; fi' EXIT

# ---------------------------------------------------------------- install
banner

step 1 "Checking this computer"
command -v git >/dev/null || fail "git is missing" \
  "macOS: xcode-select --install    Linux: sudo apt install git"
ok "git $(git --version | awk '{print $3}')"
PY=$(command -v python3.12 || true)
[ -n "$PY" ] || fail "Python 3.12 is missing" \
  "macOS: brew install python@3.12    Linux: sudo apt install python3.12 python3.12-venv"
ok "Python $("$PY" -c 'import platform; print(platform.python_version())')"
if command -v ollama >/dev/null; then
  ok "Ollama found (for local models)"
else
  info "Ollama not found: fine for online models; step 4 explains local ones"
fi

step 2 "Getting ForgeAI"
if [ -d "$DIR/.git" ]; then
  spin "Updating $DIR" git -C "$DIR" pull --ff-only
else
  [ -e "$DIR" ] && fail "$DIR already exists and is not ForgeAI" \
    "Choose another folder: FORGEAI_DIR=~/somewhere-else, then run the command again."
  spin "Downloading to $DIR" git clone --depth 1 "$REPO" "$DIR"
fi
APP="$DIR/code"  # the app lives in code/ inside the repository
# bots made before the code moved into code/ (older installs): keep them
if [ -d "$DIR/bots" ] && [ ! -e "$APP/bots" ]; then
  mv "$DIR/bots" "$APP/bots" && ok "Moved your existing bots into $APP/bots"
fi
cd "$APP"
chmod +x forge

step 3 "Installing Python packages"
[ -x .venv/bin/python ] || spin "Creating a private Python environment" "$PY" -m venv .venv
spin "Updating pip" .venv/bin/pip install -q --upgrade pip
spin "Installing packages (first time: a minute or two)" .venv/bin/pip install -q -r requirements.txt

step 4 "Choosing where the models run"
if [ -t 1 ] && [ -r /dev/tty ]; then
  ./forge setup < /dev/tty || info "Setup skipped. Run it any time: $APP/forge setup"
else
  info "Run $APP/forge setup to choose local or online models."
fi

rm -f "$LOG"
printf '\n  %s┌──────────────────────────────────────────────────────────┐%s\n' "$GR" "$R"
printf '  %s│%s  %s✓ ForgeAI is installed%s                                  %s│%s\n' "$GR" "$R" "$B" "$R" "$GR" "$R"
printf '  %s└──────────────────────────────────────────────────────────┘%s\n\n' "$GR" "$R"
printf '  %sWebsite on this computer%s   cd %s && ./forge web\n' "$B" "$R" "$APP"
printf '  %sTerminal app%s               cd %s && ./forge\n' "$B" "$R" "$APP"
printf '  %sChange models later%s        cd %s && ./forge setup\n\n' "$B" "$R" "$APP"
