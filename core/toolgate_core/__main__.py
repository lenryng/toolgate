"""Run toolgate CLI via `python -m toolgate_core`."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
