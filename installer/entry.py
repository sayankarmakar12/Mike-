"""Frozen executable entry point for Mike.exe.

Copyright (c) 2026 Sayan. All Rights Reserved.
"""

from __future__ import annotations

import sys

from mike.desktop import run_desktop


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] in ("serve", "setup", "check", "desktop"):
        from mike.__main__ import main as cli_main

        return cli_main(sys.argv[1:])
    run_desktop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
