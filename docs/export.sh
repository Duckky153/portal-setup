#!/bin/sh
# Writes the page's data from the scored runs: site/data.json and site/cases/. Sample data; no network, no model, no key.
cd "$(dirname "$0")/.." || exit 1
python3 export.py --cases cases/scored --before runs/scored/C-v1 --after runs/scored/C-v3c \
  --script-before runs/scored/script-v1 --script-after runs/scored/script-v2 \
  --setup-v1 setups/setup-v1.json --setup-v2 setups/setup-v3c.json --config C \
  --repeat runs/scored/C-v3c-repeat --out site/data.json
