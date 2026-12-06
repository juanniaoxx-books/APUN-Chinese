#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 PDF 自动裁切插图（基于 PyMuPDF 的矢量/文本坐标）。

用法：
    python scripts/crop_figures.py --chapter 6 --pdf "/path/book.pdf" [--only 6.1,6.3]
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DPI = 300

sys.path.insert(0, os.environ.get("PDF_LIBS", "/tmp/pdflibs"))
import pymupdf  # noqa: E402


def chapter_range(doc, chapter_no):
    toc = doc.get_toc()
    starts = []
    for level, title, page in toc:
        if re.match(r"^Chapter\s+\d+\s", title):
            starts.append((title, page))
    for i, (title, page) in enumerate(starts):
        if re.match(r"^Chapter\s+%d\s" % chapter_no, title):
            end = starts[i + 1][1] - 1 if i + 1 < len(starts) else doc.page_count
            return page - 1, end
    raise SystemExit("未找到第 %d 章" % chapter_no)


def figure_rect(page, cap_block):
    """返回插图区域（Rect），以图题块为下界。"""
    cap_y = cap_block[1]
    width = page.rect.width
    blocks = page.get_text("blocks")

    prose = []
    for b in blocks:
        if b[6] != 0 or b[3] > cap_y - 1 or (b[2] - b[0]) <= 0.42 * width or (b[3] - b[1]) <= 24:
            continue
        if len(b[4].split()) <= 18 or not re.search(r"[a-z][\.\;\:]\s+[A-Z]", b[4]):
            continue
        rows = [ln for ln in b[4].splitlines() if ln.strip()]
        avg = sum(len(ln) for ln in rows) / max(1, len(rows))
        if len(rows) >= 2 and avg > 55:
            prose.append(b)
    boundary = max((b[3] for b in prose), default=page.rect.y0 + 36) + 2

    rects = []
    for d in page.get_drawings():
        r = d["rect"]
        if r.y1 <= cap_y + 2 and r.y0 >= boundary - 24 and r.width > 2 and r.height > 2:
            rects.append(r)
    for img in page.get_images(full=True):
        for r in page.get_image_rects(img[0]):
            if r.y1 <= cap_y + 2 and r.y0 >= boundary - 24:
                rects.append(r)
    header_zone = page.rect.y0 + 50
    for b in blocks:
        if b[6] != 0:
            continue
        r = pymupdf.Rect(b[:4])
        if r.y0 < header_zone:
            continue  # 跳过页眉区域，避免把章名页眉裁进插图
        if r.y1 <= cap_y - 1 and r.y0 >= boundary - 4 and b[4].strip() and not b[4].lstrip().startswith("Figure"):
            rects.append(r)

    if rects:
        rect = rects[0]
        for r in rects[1:]:
            rect |= r
    else:
        rect = pymupdf.Rect(page.rect.x0 + 40, boundary, page.rect.x1 - 40, cap_y - 8)

    rect = pymupdf.Rect(rect.x0 - 6, rect.y0 - 6, rect.x1 + 6, rect.y1 + 6)
    rect &= page.rect
    return rect


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--chapter", type=int, required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    doc = pymupdf.open(args.pdf)
    start, end = chapter_range(doc, args.chapter)
    out_dir = Path(args.out) if args.out else ROOT / "images" / ("ch%02d" % args.chapter)
    out_dir.mkdir(parents=True, exist_ok=True)
    only = set(x.strip() for x in args.only.split(",") if x.strip())

    done = set()
    count = 0
    for pno in range(start, end):
        page = doc[pno]
        blocks = page.get_text("blocks")
        for b in blocks:
            if b[6] != 0:
                continue
            m = re.match(r"^Figure\s+%d\.(\d+)\b" % args.chapter, b[4].strip())
            if not m:
                continue
            tail = b[4].strip()[m.end():].strip()
            if re.match(r"^(shows|provides|gives|illustrates|presents|depicts|indicates|summarizes|contains|is|lists|see)\b", tail, re.I):
                continue
            no = "%d.%s" % (args.chapter, m.group(1))
            if only and no not in only:
                continue
            if no in done:
                continue
            rect = figure_rect(page, b)
            if rect.width < 20 or rect.height < 20:
                print("!! 区域过小", no, "p%d" % (pno + 1), rect)
                continue
            pix = page.get_pixmap(clip=rect, dpi=DPI)
            out = out_dir / ("fig-%d-%s.png" % (args.chapter, m.group(1)))
            pix.save(out)
            done.add(no)
            count += 1
            print("图 %-6s p%-4d -> %-16s %dx%d" % (no, pno + 1, out.name, pix.width, pix.height))
    print("完成", count, "张，未裁：", sorted(set() if not only else only - done))


if __name__ == "__main__":
    main()
