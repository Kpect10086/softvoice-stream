"""Entry point compatible with the isolated Python in the upstream ZIP."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

if __name__ == "__main__":
    try:
        from softvoice_stream.app import main

        main()
    except (KeyboardInterrupt, EOFError):
        pass
    except Exception as exc:
        print(f"Error: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
