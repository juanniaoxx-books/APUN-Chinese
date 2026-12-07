#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 work/chN_terms.tsv 并入 data/glossary.tsv（en 去重，章号写入第 4 列）。

用法：
    .venv/bin/python scripts/merge_terms.py --chapter 1
"""
from __future__ import annotations

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GLOSSARY = ROOT / "data" / "glossary.tsv"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chapter", type=int, required=True)
    args = ap.parse_args()
    src = ROOT / "work" / ("ch%d_terms.tsv" % args.chapter)
    if not src.exists():
        raise SystemExit("缺少 " + str(src))

    rows = [ln.split("\t") for ln in GLOSSARY.read_text(encoding="utf-8").splitlines() if ln.strip()]
    header = rows[0]
    have = {r[0].strip().lower() for r in rows[1:] if r}
    added = skipped = 0
    for ln in src.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        cells = ln.split("\t")
        if cells[0].strip().lower() == "en":
            continue
        en = cells[0].strip()
        zh = cells[1].strip() if len(cells) > 1 else ""
        note = cells[2].strip() if len(cells) > 2 else ""
        if not en or en.lower() in have:
            skipped += 1
            continue
        rows.append([en, zh, note, str(args.chapter)])
        have.add(en.lower())
        added += 1
    out = ["\t".join(r) for r in rows]
    GLOSSARY.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("并入 %d 条，跳过重复 %d 条；术语表共 %d 条" % (added, skipped, len(rows) - 1))


if __name__ == "__main__":
    main()
