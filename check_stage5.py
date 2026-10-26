# -*- coding: utf-8 -*-
"""
Stage 5 structural check — Tehran map integration.

Runnable from any cwd (base dir is derived from __file__):
    python scripts/check_stage5.py

Checks:
1. py_compile on all project Python files
2. successful import of map_view (required)
3. fa/en translation key parity
4. required map translation keys present
5. home.py contains map elements (map_view usage, layers, legend, tooltip,
   selectbox, fit-view)
6. requirements.txt includes pydeck
Exit code 0 = PASS, 1 = FAIL.
"""
from __future__ import annotations

import importlib.util
import json
import os
import py_compile
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

PY_FILES = ["home.py", "service.py", "layout.py", "map_view.py",
            "scripts/check_stage3.py", "scripts/check_stage4.py",
            "scripts/check_stage5.py"]
REQUIRED_MAP_KEYS = [
    "map_title", "map_sample_warning", "map_layer_border", "map_layer_districts",
    "map_layer_hotspots", "map_layer_vegetation", "map_fit_view", "map_legend",
    "map_select_point", "map_select_hint", "map_no_selection",
    "map_selected_details", "map_details_coords", "map_details_district",
    "map_details_lst", "map_details_veg", "map_details_imp",
    "map_details_heat", "map_details_shade", "map_details_intervention",
    "kind_hotspot", "kind_vegetation",
]
HOME_MARKERS = ["map_view", "pydeck", "pydeck_chart", "tooltip",
                "checkbox", "selectbox", "map_legend", "map_fit_view",
                "map_sample_warning"]

results: list[tuple[bool, str]] = []


def check(cond: bool, label: str) -> None:
    results.append((bool(cond), label))
    print(f"[ {'OK' if cond else 'FAIL'} ] {label}")


def main() -> int:
    ok = True

    # 1. compile all project python files
    for rel in PY_FILES:
        path = os.path.join(BASE, rel)
        if not os.path.isfile(path):
            check(False, f"missing file: {rel}")
            continue
        try:
            py_compile.compile(path, doraise=True)
            check(True, f"compiles: {rel}")
        except Exception as exc:
            check(False, f"compile error {rel}: {exc}")

    # 2. import map_view (required)
    try:
        spec = importlib.util.spec_from_file_location(
            "map_view_check", os.path.join(BASE, "map_view.py"))
        mv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mv)
        check(True, "import map_view")
        data = mv.get_sample_data()
        check(len(data["districts"]) == 22, "22 sample districts")
        check(len(data["points"]) >= 8, "sample points generated")
        check(data["border"]["type"] == "Feature", "city border feature")
    except Exception as exc:
        check(False, f"import map_view failed: {exc}")
        print("check_stage5: FAIL")
        return 1

    # 3. fa/en key parity
    fa = json.load(open(os.path.join(BASE, "fa.json"), encoding="utf-8"))
    en = json.load(open(os.path.join(BASE, "en.json"), encoding="utf-8"))
    check(set(fa) == set(en),
          f"fa/en key parity ({len(fa)} keys; fa-only={sorted(set(fa)-set(en))}, "
          f"en-only={sorted(set(en)-set(fa))})")

    # 4. required map keys
    for lang, d in (("fa", fa), ("en", en)):
        missing = [k for k in REQUIRED_MAP_KEYS if k not in d]
        check(not missing, f"required map keys in {lang}.json"
                           + (f" missing={missing}" if missing else ""))

    # 5. home.py map elements
    home = open(os.path.join(BASE, "home.py"), encoding="utf-8").read()
    for marker in HOME_MARKERS:
        check(marker in home, f"home.py contains '{marker}'")

    # 6. requirements.txt has pydeck
    req = open(os.path.join(BASE, "requirements.txt"), encoding="utf-8").read()
    check("pydeck" in req, "requirements.txt includes pydeck")

    ok = all(r for r, _ in results)
    print("check_stage5:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
