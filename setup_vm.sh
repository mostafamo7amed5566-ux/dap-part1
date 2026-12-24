#!/usr/bin/env bash
# Clones the three parts, merges them into one project and installs it (Ubuntu / Debian).
set -euo pipefail

if [ $# -ne 3 ]; then
    echo "Usage: bash setup_vm.sh <repo1-url> <repo2-url> <repo3-url>"
    exit 1
fi

APP="$HOME/data-analysis-platform"
if [ -e "$APP" ]; then
    echo "$APP already exists. Rename or remove it, then run again."
    exit 1
fi

sudo apt-get update
sudo apt-get install -y git python3 python3-venv python3-pip

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
i=0
for url in "$@"; do
    i=$((i + 1))
    git clone --depth 1 "$url" "$TMP/part$i"
    rm -rf "$TMP/part$i/.git"
done

mkdir "$TMP/merged"
for n in 1 2 3; do cp -a "$TMP/part$n/." "$TMP/merged/"; done

for f in app.py requirements.txt core/loader.py core/cleaning.py core/reporting.py templates/base.html static/vendor/plotly.min.js; do
    if [ ! -f "$TMP/merged/$f" ]; then
        echo "Missing file: $f"
        echo "Check that the three URLs are correct and that the folder CONTENTS were uploaded to each repo."
        exit 1
    fi
done

mv "$TMP/merged" "$APP"
cd "$APP"
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

echo
echo "Done. Start the app with:"
echo "  cd $APP && .venv/bin/flask --app app run --host=0.0.0.0 --port=5000"
