#!/usr/bin/env bash
# Copies the shared engine (Gem prompts, banned phrases, runner, scripts) from the template into every clone,
# so an improvement made once reaches every channel. Channel-specific files (manifest, notebooks, state, logs) are never touched.
set -euo pipefail
cd "$(dirname "$0")/../.."
shopt -s nullglob
for ch in CHANNELS/CHANNEL__*/; do
  cp TEMPLATE__DEFAULT_PIPELINE/02_GEMS/*.md TEMPLATE__DEFAULT_PIPELINE/02_GEMS/gem_config.json \
     TEMPLATE__DEFAULT_PIPELINE/02_GEMS/banned_phrases.json "$ch/02_GEMS/"
  cp TEMPLATE__DEFAULT_PIPELINE/08_RUNNER/*.py TEMPLATE__DEFAULT_PIPELINE/08_RUNNER/*.sh "$ch/08_RUNNER/"
  echo "synced $ch"
done
