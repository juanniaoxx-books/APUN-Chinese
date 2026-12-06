#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查译文分片：小节、图、页码标记、残留英文、中文字数。

用法：.venv/bin/python scripts/check_draft.py --chapter 7 --part A
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TICK = chr(96)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chapter", type=int, required=True)
    ap.add_argument("--part", required=True)
    args = ap.parse_args()
    ch, part = args.chapter, args.part
    src = (ROOT / "work" / "src" / ("ch%02d.part%s.en.txt" % (ch, part))).read_text(encoding="utf-8")
    dr = ROOT / "work" / "drafts" / ("ch%02d.part%s.md" % (ch, part))
    if not dr.exists():
        raise SystemExit("缺少译文：" + str(dr))
    text = dr.read_text(encoding="utf-8")

    src_heads = re.findall(r"^## (\d+\.\d+)", src, re.M)
    out_heads = re.findall(r"^## (\d+\.\d+)", text, re.M)
    src_pages = re.findall(r"<!-- p(\d+) -->", src)
    out_pages = re.findall(r"<!-- p(\d+) -->", text)
    src_figs = sorted(set(re.findall(r"(?:Figure\s+|图\s*)(\d+\.\d+)", src)))
    out_figs = sorted(set(re.findall(r"图\s*(\d+\.\d+)", text)))

    prose = re.sub(r"^\s*" + TICK * 3 + r".*?^\s*" + TICK * 3, "", text, flags=re.S | re.M)
    prose = re.sub(TICK + r"[^" + TICK + r"]*" + TICK, "", prose)
    long_en = []
    for line in prose.splitlines():
        s = line.strip()
        if not s or s.startswith(("<!--", "*", "!", "#", "|", ">")):
            continue
        for w in re.findall(r"[A-Za-z][A-Za-z'\-]+(?:\s+[A-Za-z][A-Za-z'\-]+){5,}", s):
            long_en.append(w[:80])

    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    print("章节 %d Part %s" % (ch, part))
    print("  小节  源 %s" % ",".join(src_heads))
    print("        译 %s" % ",".join(out_heads))
    print("  页码  源 %d  译 %d  一致=%s" % (len(src_pages), len(out_pages), src_pages == out_pages))
    print("  图号  源 %s" % ",".join(src_figs))
    print("        译 %s" % ",".join(out_figs))
    print("  中文  %d 字" % cjk)
    print("  残留英文长句 %d 条" % len(long_en))
    for w in long_en[:8]:
        print("     ", w)
    for pat in (r"Figure\s+\d", r"Section\s+\d", r"Chapter\s+\d", r"\bNOTE\b"):
        n = len(re.findall(pat, prose))
        if n:
            print("  残留 %s：%d" % (pat, n))
    figs = re.findall(r"!\[[^\]]*\]\((images/[^)]+)\)", text)
    missing = [f for f in figs if not (ROOT / f).exists()]
    print("  图片  %d 张，缺失 %s" % (len(figs), missing))


if __name__ == "__main__":
    main()
