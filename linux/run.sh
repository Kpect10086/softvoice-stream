#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
if [ ! -f .linux/build.json ]; then
    echo "Run python linux/setup.py with the QingHe v0.5.8 archive first." >&2
    exit 1
fi
export PYTHONPATH="$PWD/.linux"
export PYTHONNOUSERSITE=1
exec python3 -B run.py "$@"
