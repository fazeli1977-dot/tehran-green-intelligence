# -*- coding: utf-8 -*-
"""
Stage 3 structural check (recreated in stage 5 — original was not available
in the workspace). Verifies the base files exist and compile.
Run from any cwd: python scripts/check_stage3.py
"""
from __future__ import annotations

import os
import py_compile
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQUIRED = ["home.py", "service.py", "layout.py", "fa.json", "en.json",
            "map_view.py", "requirements.txt"]


def main() -> int:
    ok = True
    for name in REQUIRED:
        path = os.path.join(BASE, name)
        if not os.path.isfile(path):
            print(f"[FAIL] missing file: {name}")
            ok = False
            continue
        print(f"[ OK ] exists: {name}")
        if name.endswith(".py"):
            try:
                py_compile.compile(path, doraise=True)
                print(f"[ OK ] compiles: {name}")
            except Exception as exc:
                print(f"[FAIL] compile error in {name}: {exc}")
                ok = False
    print("check_stage3:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
