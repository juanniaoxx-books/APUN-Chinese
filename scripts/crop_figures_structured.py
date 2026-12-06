#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按抽取结果裁切示意图/表格（代码图不裁）。

用法：
    .venv/bin/python scripts/crop_figures_structured.py --pdf APUN.pdf --chapter 7
读取 work/src/chNN.figures.json 中 kind=image 的图，输出 images/chNN/fig-N-M.png。
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
DPI = 300
LIG = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st"}


def clean(s: str) -> str:
    for k, v in LIG.items():
        s = s.replace(k, v)
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--chapter", type=int, required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    doc = pymupdf.open(args.pdf)
    figs = json.loads((ROOT / "work" / "src" / ("ch%02d.figures.json" % args.chapter)).read_text(encoding="utf-8"))
    out_dir = Path(args.out) if args.out else ROOT / "images" / ("ch%02d" % args.chapter)
    out_dir.mkdir(parents=True, exist_ok=True)

    for f in figs:
        if f["kind"] != "image":
            continue
        pno = f["page"] - 1
        page = doc[pno]
        cap_block = None
        want = re.sub(r"\s+", " ", "Figure %s %s" % (f["no"], f["caption"])).strip()
        for b in page.get_text("blocks"):
            if b[6] != 0:
                continue
            t = clean(re.sub(r"\s+", " ", b[4])).strip()
            if t.startswith(want[:60]):
                cap_block = b
                break
        if cap_block is None:
            print("!! 找不到图题", f["no"])
            continue
        cap_y = cap_block[1]

        prev_bottom = 70.0
        for b in page.get_text("dict")["blocks"]:
            if b.get("type") != 0 or b["bbox"][3] > cap_y - 2:
                continue
            txt = "".join(s["text"] for ln in b.get("lines", []) for s in ln.get("spans", [])).strip()
            if not txt:
                continue
            sizes = [s["size"] for ln in b.get("lines", []) for s in ln.get("spans", [])]
            if sizes and max(sizes) >= 9.5 and (b["bbox"][2] - b["bbox"][0]) >= 250 and (b["bbox"][3] - b["bbox"][1]) >= 8:
                prev_bottom = max(prev_bottom, b["bbox"][3])
        # 用矢量图形（表格线、示意图框）收紧上边界
        draw_top = None
        for d in page.get_drawings():
            r = d["rect"]
            if r.y1 <= cap_y - 2 and r.y0 >= prev_bottom - 6 and (r.width >= 0.5 or r.height >= 0.5):
                if draw_top is None or r.y0 < draw_top:
                    draw_top = r.y0
        label_top = None
        if draw_top is not None:
            for b in page.get_text("dict")["blocks"]:
                if b.get("type") != 0:
                    continue
                bb = b["bbox"]
                if bb[1] < prev_bottom - 2 or bb[3] > draw_top + 2:
                    continue
                txt = "".join(s["text"] for ln in b.get("lines", []) for s in ln.get("spans", [])).strip()
                sizes = [s["size"] for ln in b.get("lines", []) for s in ln.get("spans", [])]
                if txt and len(txt) < 80 and sizes and max(sizes) <= 8.6:
                    label_top = bb[1] if label_top is None else min(label_top, bb[1])
        top = (draw_top - 8) if draw_top is not None else prev_bottom + 1.5
        if label_top is not None:
            top = min(top, label_top - 10)
        top = max(top, prev_bottom + 1.5, 72)
        rect = pymupdf.Rect(30, top, page.rect.width - 30, cap_y - 5)
        if rect.height < 30:
            print("!! 区域过小", f["no"], rect)
            continue
        pix = page.get_pixmap(clip=rect, dpi=DPI)
        out = out_dir / ("fig-%d-%s.png" % (args.chapter, f["no"].split(".")[1]))
        pix.save(out)
        print("%-6s p%-4d %4dx%-4d %.0fKB" % (f["no"], f["page"], pix.width, pix.height, out.stat().st_size / 1024))


if __name__ == "__main__":
    main()