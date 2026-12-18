"""Module entrypoint for `python3 -m graphrag_kl`."""

from __future__ import annotations

import sys

from graphrag_kl.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
