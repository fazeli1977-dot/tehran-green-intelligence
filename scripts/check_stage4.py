# -*- coding: utf-8 -*-
"""
Stage 4 structural check (recreated in stage 5 — original was not available
in the workspace). Verifies dashboard pieces: dashboard strings in home.py,
translation key parity fa/en, service.translate fallback, layout helpers.
Run from any cwd: python scripts/check_stage4.py
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    ok = True
    fa = json.load(open(os.path.join(BASE, "fa.json"), encoding="utf-8"))
    en = json.load(open(os.path.join(BASE, "en.json"), encoding="utf-8"))
    if set(fa) == set(en):
        print(f"[ OK ] fa/en key parity ({len(fa)} keys)")
    else:
        print(f"[FAIL] key mismatch: fa-only={sorted(set(fa)-set(en))} "
              f"en-only={sorted(set(en)-set(fa))}")
        ok = False

    svc = _load("service_check", os.path.join(BASE, "service.py"))
    for lang, key, expect in (("fa", "app_title", "تهران هوش سبز"),
                              ("en", "app_title", "Tehran Green Intelligence"),
                              ("en", "missing_key_xyz", "missing_key_xyz")):
        got = svc.translate(lang, key)
        status = "OK" if got == expect else "FAIL"
        if status == "FAIL":
            ok = False
        print(f"[ {status} ] translate({lang},{key}) = {got!r}")
    if svc.is_rtl("fa") and not svc.is_rtl("en"):
        print("[ OK ] is_rtl correct")
    else:
        print("[FAIL] is_rtl wrong")
        ok = False

    home_src = open(os.path.join(BASE, "home.py"), encoding="utf-8").read()
    for marker in ("home_welcome", "home_description", "render_dashboard", "main"):
        if marker in home_src:
            print(f"[ OK ] home.py contains '{marker}'")
        else:
            print(f"[FAIL] home.py missing '{marker}'")
            ok = False

    print("check_stage4:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
