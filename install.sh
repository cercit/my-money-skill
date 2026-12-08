#!/usr/bin/env bash
# My Money installer for Mac (and Linux). Puts the app in your home folder (my-money), then runs setup,
# which adds the money skill to Claude Code, Codex and/or Antigravity (whichever you have).
#   curl -fsSL https://raw.githubusercontent.com/cercit/my-money-skill/main/install.sh | bash
# While the repo is private, testers signed in to gh can download this file and run: bash install.sh
set -e
dest="$HOME/my-money"

py=""
for c in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    py="$c"; break
  fi
done
if [ -z "$py" ]; then
  echo "Python 3.10 or newer is not installed. Get it from python.org (the Mac's built-in python3 is too old), then run this again."
  exit 1
fi
if ! command -v git >/dev/null 2>&1; then
  echo "Git is not installed. On a Mac, run: xcode-select --install   then run this again."
  exit 1
fi

if [ -d "$dest/.git" ]; then
  echo "Updating $dest"
  git -C "$dest" pull --ff-only
elif command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
  gh repo clone cercit/my-money-skill "$dest"
else
  git clone https://github.com/cercit/my-money-skill.git "$dest"
fi

"$py" "$dest/scripts/setup.py" --home "$HOME"
