#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
if [ ! -f .macos/build.json ]; then
    echo "Run python macos/setup.py with the QingHe v0.5.8 archive first." >&2
    exit 1
fi
export PYTHONPATH="$PWD/.macos"
export PYTHONNOUSERSITE=1
exec python3 -B run.py "$@"
