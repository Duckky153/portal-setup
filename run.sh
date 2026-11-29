#!/bin/sh
# Serves the page at http://127.0.0.1:8765/ . Sample data; no network, no model, no key needed.
cd "$(dirname "$0")/site" || exit 1
echo "Portal Setup: http://127.0.0.1:8765/"
exec python3 -m http.server 8765 --bind 127.0.0.1
