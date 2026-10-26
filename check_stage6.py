# -*- coding: utf-8 -*-
"""
Stage 6 structural check — demo data (22 districts, SAMPLE / NON-REAL).

Run from any cwd:
    python scripts/check_stage6.py
Exit code 0 = PASS, 1 = FAIL.

Stdlib only.
"""
from __future__ import annotations

import csv
import importlib.util
import io
import os
import py_compile
import sys

# BASE = project root = the dir that CONTAINS stage6_patch/ and scripts/
_here = os.path.dirname(os.path.abspath(__file__))
_cand = os.path.dirname(_here)
if os.path.basename(_cand) in ("scripts", "stage6_patch"):
    _cand = os.path.dirname(_cand)
BASE = _cand
sys.path.insert(0, BASE)

results: list[tuple[bool, str]] = []


def check(cond: bool, label: str) -> None:
    results.append((bool(cond), label))
    print(f"[ {'OK' if cond else 'FAIL'} ] {label}")


def _load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    ok = True

    # 0. compile stage-6 files
    for rel in ("home.py", "demo_data.py", "stage6_ui.py",
                "stage6_patch/install_stage6.py"):
        p = os.path.join(BASE, rel)
        if not os.path.isfile(p):
            check(False, f"missing file: {rel}")
            continue
        try:
            py_compile.compile(p, doraise=True)
            check(True, f"compiles: {rel}")
        except Exception as exc:
            check(False, f"compile error {rel}: {exc}")

    # 1. import demo_data
    try:
        dd = _load("demo_data_check", os.path.join(BASE, "demo_data.py"))
    except Exception as exc:
        check(False, f"import demo_data failed: {exc}")
        print("check_stage6: FAIL")
        return 1
    check(True, "import demo_data")

    # 2. exactly 22 districts, ids 1..22 unique, determinism
    rows = dd.get_districts()
    check(len(rows) == 22, "22 district records")
    ids = sorted(int(r["district_no"]) for r in rows)
    check(ids == list(range(1, 23)), "district_no values exactly 1..22 unique")
    check(dd.is_deterministic(), "dataset is deterministic (fresh == cached)")

    # 3. ranges
    bad = []
    for r in rows:
        for k, lo, hi in (("vegetation_pct", 0, 100),
                          ("impervious_pct", 0, 100),
                          ("shade_deficit_pct", 0, 100),
                          ("lst_c", -20, 60),
                          ("green_score", 0, 100)):
            if not (lo <= float(r[k]) <= hi):
                bad.append((r["district_no"], k, r[k]))
    check(not bad, f"all indicator values in valid ranges {bad[:3]}")

    # 4. no population field anywhere
    has_pop = any(any("population" in str(k).lower() for k in r) for r in rows)
    check(not has_pop, "no population field (formulas are population-free)")

    # 5. sample disclaimers present in UI + data module
    ui = open(os.path.join(BASE, "stage6_ui.py"), encoding="utf-8").read()
    dm = open(os.path.join(BASE, "demo_data.py"), encoding="utf-8").read()
    check("غیرواقعی" in ui and "SAMPLE" in ui.upper(),
          "stage6_ui.py contains bilingual sample disclaimer")
    check("NON-REAL" in dm.upper() and "synthetic" in dm.lower(),
          "demo_data.py documents synthetic/non-real data")

    # 6. aggregate on empty selection does not crash
    try:
        agg = dd.aggregate(rows[:0])
        check(isinstance(agg, dict), "aggregate on empty selection returns dict")
    except AttributeError:
        # fall back to any aggregate-like helper name
        candidates = [n for n in dir(dd) if n.startswith("aggregate")]
        check(bool(candidates) and isinstance(getattr(dd, candidates[0])(rows[:0]), dict),
              "aggregate on empty selection returns dict (alternate name)")
    except Exception as exc:
        check(False, f"aggregate on empty selection failed: {exc}")

    # 7. CSV export: UTF-8 BOM, consistent headers
    csv_text = dd.to_csv_text(rows, with_bom=True)
    check(csv_text.startswith("\ufeff"), "exported CSV starts with UTF-8 BOM")
    rdr = list(csv.reader(io.StringIO(csv_text.lstrip("\ufeff"))))
    header = rdr[0]
    check(len({len(r) for r in rdr}) == 1, "CSV rows have consistent field counts")
    expected_first = ["district_no", "name_fa", "name_en"]
    check(header[:3] == expected_first, f"CSV headers start {expected_first} (got {header[:3]})")
    check(len(rdr) == 23, f"CSV has header + 22 rows (got {len(rdr)})")
    plain = dd.to_csv_text(rows, with_bom=False)
    check(not plain.startswith("\ufeff"), "plain export has no BOM")

    ok = all(r for r, _ in results)
    print("check_stage6:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
