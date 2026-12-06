#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""初始化一个翻译项目：读 PDF 目录，生成 book.yml 与站点骨架。

用法：
    python scripts/init_book.py --pdf "/path/book.pdf" --title "数据库系统概念" \
        --en-title "Database System Concepts" --edition "第七版" \
        --authors "Abraham Silberschatz 等" --dest my-book

生成的目录：
    book.yml          卷与章的注册表
    mkdocs.yml        站点配置（含 NAV / BOOKNAV 标记，由 build_site.py 填充）
    docs/             首页、关于、术语表数据、主题资源
    images/           插图（按章子目录）
    work/             抽取与草稿的临时目录（已 gitignore）
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT


def render(template: Path, mapping: dict) -> str:
    text = template.read_text(encoding="utf-8")
    for k, v in mapping.items():
        text = text.replace("{{%s}}" % k, str(v))
    return text


def read_toc(pdf: Path):
    sys.path.insert(0, "/tmp/pdflibs")
    import pymupdf

    doc = pymupdf.open(str(pdf))
    toc = doc.get_toc()
    chapters, parts = [], []
    for level, title, page in toc:
        if re.match(r"^PART\s+", title or ""):
            parts.append({"title": title, "page": page})
        elif re.match(r"^Chapter\s+\d+\.?\s", title or ""):
            m = re.match(r"^Chapter\s+(\d+)\.?\s+(.*)$", title)
            chapters.append({"num": int(m.group(1)), "en": m.group(2).strip(), "page": page})
    return chapters, parts


def assign_volumes(chapters, parts):
    if not parts:
        return [{"no": "第一卷", "zh": "正文", "en": "Main"}], [0] * len(chapters)
    vols = []
    for i, p in enumerate(parts):
        name = re.sub(r"^PART\s+[A-Z]+\s*", "", p["title"]).strip()
        vols.append({"no": "第%d卷" % (i + 1), "zh": name, "en": name})
    vol_of = []
    for c in chapters:
        idx = 0
        for i, p in enumerate(parts):
            if c["page"] >= p["page"]:
                idx = i
        vol_of.append(idx)
    return vols, vol_of


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--en-title", required=True)
    ap.add_argument("--edition", default="")
    ap.add_argument("--authors", default="")
    ap.add_argument("--publisher", default="")
    ap.add_argument("--site-url", default="https://example.github.io/book/")
    ap.add_argument("--repo", default="")
    ap.add_argument("--dest", default=".")
    args = ap.parse_args()

    dest = Path(args.dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    pdf = Path(args.pdf).resolve()
    if not pdf.exists():
        raise SystemExit("找不到 PDF：" + str(pdf))

    chapters, parts = read_toc(pdf)
    if not chapters:
        raise SystemExit("PDF 目录里没有 Chapter N 条目，请手工编写 book.yml")
    vols, vol_of = assign_volumes(chapters, parts)

    # 复制骨架
    for src, dst in [
        (KIT / "theme" / "assets", dest / "docs" / "assets"),
        (KIT / "theme" / "overrides", dest / "overrides"),
        (KIT / "scripts", dest / "scripts"),
        (KIT / ".github", dest / ".github"),
        (KIT / "requirements.txt", dest / "requirements.txt"),
        (KIT / "TRANSLATION_WORKFLOW.md", dest / "TRANSLATION_WORKFLOW.md"),
        (KIT / "README.md", dest / "README.md"),
    ]:
        if not src.exists() or src.resolve() == dst.resolve():
            continue
        if src.is_dir():
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            shutil.copy2(src, dst)

    # book.yml
    mapping = {
        "TITLE": args.title, "EN_TITLE": args.en_title, "EDITION": args.edition,
        "AUTHORS": args.authors, "PUBLISHER": args.publisher,
        "SITE_URL": args.site_url, "REPO": args.repo,
        "DESCRIPTION": "%s · 中文译注" % args.en_title,
        "START_SLUG": "ch%02d" % chapters[0]["num"],
    }
    lines = ["book:", "  title: %s" % args.title, "  en_title: %s" % args.en_title,
             "  edition: %s" % args.edition, "  authors: %s" % args.authors,
             "  publisher: %s" % args.publisher, "  site_url: %s" % args.site_url,
             "  repo: %s" % args.repo, "volumes:"]
    for v in vols:
        lines.append("  - {no: %s, zh: %s, en: %s}" % (v["no"], v["zh"], v["en"]))
    lines.append("chapters:")
    for c, v in zip(chapters, vol_of):
        lines.append("  - {num: %d, src: c%d.md, vol: %d, zh: 第%d章, en: %s}" % (c["num"], c["num"], v, c["num"], c["en"]))
    (dest / "book.yml").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # 站点配置与页面
    (dest / "docs").mkdir(exist_ok=True)
    (dest / "docs" / "index.md").write_text(render(KIT / "templates" / "index.md.tpl", mapping), encoding="utf-8")
    (dest / "docs" / "about.md").write_text(render(KIT / "templates" / "about.md.tpl", mapping), encoding="utf-8")
    (dest / "mkdocs.yml").write_text(render(KIT / "templates" / "mkdocs.yml.tpl", mapping), encoding="utf-8")
    (dest / "data").mkdir(exist_ok=True)
    (dest / "data" / "glossary.tsv").write_text("en\tzh\tnote\tchapter\n", encoding="utf-8")
    (dest / "images").mkdir(exist_ok=True)
    for sub in ("work", "site"):
        (dest / sub).mkdir(exist_ok=True)
    (dest / "work" / "drafts").mkdir(exist_ok=True)
    (dest / "work" / "src").mkdir(exist_ok=True)
    (dest / ".gitignore").write_text(".venv/\nsite/\nwork/\n__pycache__/\n*.pyc\n", encoding="utf-8")
    shutil.copy2(KIT / "templates" / "TRANSLATION_GUIDE.md", dest / "work" / "TRANSLATION_GUIDE.md")

    print("初始化完成：", dest)
    print("共 %d 章、%d 卷。请：" % (len(chapters), len(vols)))
    print("  1) 编辑 book.yml 补上每章的中文标题")
    print("  2) 把 PDF 路径写进环境变量 BOOK_PDF，或每次 --pdf 传入")
    print("  3) 按 TRANSLATION_WORKFLOW.md 逐章推进")


if __name__ == "__main__":
    main()
