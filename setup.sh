#!/bin/sh
set -eu
if [ "$#" -eq 0 ]; then
    for file in "$HOME"/Pobrane/client_secret*.json "$HOME"/Downloads/client_secret*.json; do
        if [ -f "$file" ]; then set -- "$@" "$file"; fi
    done
    if [ "$#" -ne 1 ]; then
        echo "Expected one client_secret*.json in Pobrane or Downloads. Pass the Desktop OAuth JSON path explicitly." >&2
        exit 1
    fi
fi
: "${1:?Pass the path to your Google desktop OAuth client JSON}"
client=$(realpath "$1")
cd "$(dirname "$0")"
envdir="$HOME/.local/share/opendeck-google-home/venv"
if command -v uv >/dev/null 2>&1; then
    [ -x "$envdir/bin/python" ] || uv venv --python 3.13 "$envdir"
    uv pip install --python "$envdir/bin/python" -r requirements.txt
else
    python3 -m venv "$envdir"
    "$envdir/bin/python" -m pip install -r requirements.txt
fi
"$envdir/bin/python" *.sdPlugin/plugin.py --login "$client"
