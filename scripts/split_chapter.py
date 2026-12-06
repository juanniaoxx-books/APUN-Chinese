#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把一章英文原文按页码切成若干分片，供并行翻译。

用法：
    python scripts/split_chapter.py --chapter 15 --spec "A:718-729:15.1 概述/15.2 代价,B:730-747:15.4 排序/15.5 连接,C:748-764:其余"

输入：work/src/chNN.en.txt（由 extract_pdf.py 生成，含 <!-- pNNN --> 标记）
输出：work/src/chNN.partA.en.txt …
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chapter", type=int, required=True)
    ap.add_argument("--spec", required=True, help="A:起页-止页:说明;B:...")
    args = ap.parse_args()

    src_path = ROOT / "work" / "src" / ("ch%02d.en.txt" % args.chapter)
    src = src_path.read_text(encoding="utf-8")
    parts = re.split(r"\n<!-- p(\d+) -->\n", src)
    page_map = {}
    for i in range(1, len(parts) - 1, 2):
        page_map[int(parts[i])] = parts[i + 1]

    for spec in args.spec.split(";"):
        spec = spec.strip()
        if not spec:
            continue
        key, rng, desc = spec.split(":", 2)
        a, b = [int(x) for x in rng.split("-")]
        chunks = ["\n<!-- p%d -->\n%s" % (p, page_map[p]) for p in range(a, b + 1) if p in page_map]
        text = "# Chapter %d — Part %s (%s)\n\nPages p%d–p%d.\n\n%s" % (
            args.chapter, key, desc, a, b, "\n".join(chunks))
        out = ROOT / "work" / "src" / ("ch%02d.part%s.en.txt" % (args.chapter, key))
        out.write_text(text, encoding="utf-8")
        print("part", key, "p%d-p%d" % (a, b), len(text), "字符")


if __name__ == "__main__":
    main()
