#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成站点内容：章节页、完整目录、附录术语表、封面统计与导航。

项目根目录需有 book.yml（章节与卷的注册表），用法：
    python scripts/build_site.py
"""
from __future__ import annotations

import html
import re
import shutil
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
CHAPTERS_DIR = DOCS / "chapters"
IMAGES_SRC = ROOT / "images"
IMAGES_OUT = DOCS / "images"
DATA = ROOT / "data"

H_RE = re.compile(r'^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$')
ID_RE = re.compile(r'[ \t]*\{#([^}]+)\}[ \t]*$')
FIG_RE = re.compile(r'^(?P<indent>[ ]{0,8})!\[(?P<alt>[^\]]*)\]\((?P<src>[^)\s]+)(?:\s+"[^"]*")?\)[ \t]*$')
CAP_RE = re.compile(r'^(?P<indent>[ ]{0,8})\*(?P<cap>.+?)\*[ \t]*$')
CAPONLY_RE = re.compile(r'^(?P<indent>[ ]{0,8})\*(?P<cap>图\s*\d+\.\d+[^*\n]*)\*[ \t]*$')
TABLE_RE = re.compile(r'^[ \t]*\|?[\s:|-]*-{3,}[\s:|-]*$')
SEC_RE = re.compile(r'^\d+\.\d+')
FENCE = chr(96) * 3


def load_book():
    cfg = yaml.safe_load((ROOT / "book.yml").read_text(encoding="utf-8"))
    return cfg


def chapter_slug(ch):
    return "ch%02d" % ch["num"]


def cap_html(text):
    s = html.escape(text)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", s)


def make_slug(text):
    t = text.lower().strip()
    t = re.sub(r"\s+", "-", t)
    t = re.sub(r"[^\w\-]", "", t)
    t = re.sub(r"-{2,}", "-", t).strip("-")
    return t or "section"


def cjk_count(text):
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def fmt_words(n):
    return "约 %.1f 万字" % (n / 10000) if n >= 10000 else "约 %d 字" % n


def transform_chapter(ch):
    src = ROOT / ch["src"]
    lines = src.read_text(encoding="utf-8").splitlines()
    for k in range(len(lines) - 1):
        if lines[k].startswith("> 原书章节") and lines[k + 1].startswith("> 术语约定"):
            lines[k] = lines[k] + "  "

    body = "\n".join(lines)
    stats = {
        "cjk": cjk_count(body),
        "figures": len(re.findall(r"!\[[^\]]*\]\([^)]+\)", body)),
        "tables": sum(1 for ln in lines if "|" in ln and TABLE_RE.match(ln)),
    }

    out, sections, used = [], [], {}
    in_fence = False

    def unique(slug):
        if slug not in used:
            used[slug] = 1
            return slug
        used[slug] += 1
        return "%s-%d" % (slug, used[slug])

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith(FENCE) or stripped.startswith("~~~"):
            in_fence = not in_fence
            out.append(line)
            i += 1
            continue

        if not in_fence:
            m = FIG_RE.match(line)
            if m:
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                cap, cap_line = None, None
                if j < len(lines):
                    cm = CAP_RE.match(lines[j])
                    if cm:
                        cap, cap_line = cm.group("cap").strip(), j
                raw_src = m.group("src")
                src_path = raw_src if raw_src.startswith(("http://", "https://", "/")) else "../../" + raw_src
                indent = m.group("indent") or ""
                alt = html.escape(m.group("alt"), quote=True)
                out.append(indent + '<figure class="book-figure">')
                out.append(indent + '  <img class="zoomable" src="%s" alt="%s" loading="lazy" decoding="async">' % (src_path, alt))
                if cap:
                    out.append(indent + "  <figcaption>%s</figcaption>" % cap_html(cap))
                out.append(indent + "</figure>")
                i = (cap_line + 1) if cap_line is not None else i + 1
                continue

            cm = CAPONLY_RE.match(line)
            if cm:
                indent = cm.group("indent") or ""
                out.append(indent + '<p class="book-caption">%s</p>' % cap_html(cm.group("cap").strip()))
                i += 1
                continue

            hm = H_RE.match(line)
            if hm:
                level = len(hm.group(1))
                text = hm.group(2).strip()
                explicit = ID_RE.search(text)
                if explicit:
                    anchor = explicit.group(1)
                    text = ID_RE.sub("", text).strip()
                else:
                    anchor = unique(make_slug(text))
                if level == 1:
                    mm = re.match(r"^第\s*(\d+)\s*章\s*(.*)$", text)
                    if mm:
                        text = "第 %s 章　%s" % (mm.group(1), mm.group(2).strip())
                    out.append("# %s {#%s}" % (text, anchor))
                    out.append("")
                    out.append('<div class="chap-en">Chapter %s · %s</div>' % (ch["num"], html.escape(ch["en"])))
                    out.append("")
                    parts = ["图 %d" % stats["figures"]] if stats["figures"] else []
                    if stats["tables"]:
                        parts.append("表 %d" % stats["tables"])
                    metrics = " · ".join(parts) if parts else "无图表"
                    out.append(
                        '<div class="chap-meta"><span>%s</span><span>阅读约 %d 分钟</span>'
                        "<span>%s</span></div>"
                        % (fmt_words(stats["cjk"]), max(1, round(stats["cjk"] / 430)), metrics)
                    )
                    i += 1
                    continue
                if level == 2:
                    sections.append({"level": 2, "text": text, "anchor": anchor})
                out.append("%s %s {#%s}" % ("#" * level, text, anchor))
                i += 1
                continue

        out.append(line)
        i += 1

    return "\n".join(out), sections, stats


def write_chapters(book):
    CHAPTERS_DIR.mkdir(parents=True, exist_ok=True)
    info = {}
    for ch in book["chapters"]:
        md, sections, stats = transform_chapter(ch)
        (CHAPTERS_DIR / (chapter_slug(ch) + ".md")).write_text(md + "\n", encoding="utf-8")
        info[ch["num"]] = {"sections": sections, "stats": stats}
    return info


def build_volume_cards(book):
    cards = []
    for vi, vol in enumerate(book["volumes"]):
        chapters = [c for c in book["chapters"] if c["vol"] == vi]
        if not chapters:
            continue
        items = "<br>".join("第 %d 章　%s" % (c["num"], html.escape(c["zh"])) for c in chapters)
        cards.append(
            '<a class="vol-card" href="chapters/%s/">'
            '<div class="vol-no">%s</div><div class="vol-title">%s</div>'
            '<div class="vol-en">%s</div><div class="vol-chap">%s</div></a>'
            % (chapter_slug(chapters[0]), vol["no"], html.escape(vol["zh"]), html.escape(vol["en"]), items)
        )
    return "\n".join(cards)


def build_stats(book, info):
    total = sum(v["stats"]["cjk"] for v in info.values())
    figs = sum(v["stats"]["figures"] for v in info.values())
    tables = sum(v["stats"]["tables"] for v in info.values())
    secs = sum(1 for v in info.values() for s in v["sections"] if s["level"] == 2 and SEC_RE.match(s["text"]))
    parts = [
        "<span><b>%d</b> 章</span>" % len(book["chapters"]),
        "<span><b>%d</b> 节</span>" % secs,
        "<span><b>%.1f</b> 万字</span>" % (total / 10000),
        "<span><b>%d</b> 幅插图</span>" % figs,
    ]
    if tables:
        parts.append("<span><b>%d</b> 张表格</span>" % tables)
    return "".join(parts)


def update_region(text, start, end, payload):
    if start not in text or end not in text:
        return text
    pre, rest = text.split(start, 1)
    _, post = rest.split(end, 1)
    return pre + start + "\n" + payload + "\n" + end + post


def build_contents(book, info):
    prefix = "../"
    chunks = ["# 完整目录", ""]
    for vi, vol in enumerate(book["volumes"]):
        chapters = [c for c in book["chapters"] if c["vol"] == vi]
        if not chapters:
            continue
        chunks.append('<div class="toc-vol">')
        chunks.append('<h2 id="vol-%d">%s　%s</h2>' % (vi + 1, vol["no"], html.escape(vol["zh"])))
        chunks.append('<p class="toc-vol-en">Volume %d · %s</p>' % (vi + 1, html.escape(vol["en"])))
        for ch in chapters:
            slug = chapter_slug(ch)
            chunks.append(
                '<a class="toc-ch" href="%schapters/%s/">'
                '<span class="toc-ch-no">第 %d 章</span><span class="toc-ch-title">%s</span>'
                '<span class="toc-ch-en">%s</span></a>'
                % (prefix, slug, ch["num"], html.escape(ch["zh"]), html.escape(ch["en"]))
            )
            secs = [s for s in info[ch["num"]]["sections"] if s["level"] == 2 and SEC_RE.match(s["text"])]
            if secs:
                chunks.append('<div class="toc-secs">')
                for s in secs:
                    chunks.append('<a href="%schapters/%s/#%s">%s</a>' % (prefix, slug, s["anchor"], html.escape(s["text"])))
                chunks.append("</div>")
        chunks.append("</div>")
    return "\n".join(chunks)


def build_glossary(book):
    src = DATA / "glossary.tsv"
    rows = []
    if src.exists():
        for line in src.read_text(encoding="utf-8").splitlines()[1:]:
            cells = line.split("\t")
            if len(cells) >= 4:
                rows.append((cells[0], cells[1], cells[2], cells[3]))
    vol_of = {c["num"]: c["vol"] for c in book["chapters"]}
    groups = {}
    for en, zh, note, ch in rows:
        try:
            vol = vol_of.get(int(ch), 0)
        except ValueError:
            vol = 0
        groups.setdefault(vol, []).append((en, zh, note, ch))

    blocks = [
        "---",
        "title: 术语表",
        "hide:",
        "  - toc",
        "---",
        "",
        "# 术语表",
        "",
        '<p class="page-lead">全书术语按卷汇集，卷内按英文条目排序；「章」列为该词在本卷中首次出现的章节，'
        "说明中的「—」表示暂无单独释义。</p>",
        "",
    ]
    for vi, vol in enumerate(book["volumes"]):
        entries = groups.get(vi)
        if not entries:
            continue
        blocks.append('<h2 id="g-vol-%d">%s　%s</h2>' % (vi + 1, vol["no"], html.escape(vol["zh"])))
        blocks.append("")
        blocks.append("| English | 中文 | 说明 | 章 |")
        blocks.append("|---|---|---|---|")
        for en, zh, note, ch in sorted(entries, key=lambda r: r[0].lower()):
            blocks.append("| %s | %s | %s | %s |" % (en, zh, note or "—", ch))
        blocks.append("")
    return "\n".join(blocks)


def sync_images():
    if not IMAGES_SRC.exists():
        return
    if IMAGES_OUT.exists():
        shutil.rmtree(IMAGES_OUT)
    shutil.copytree(IMAGES_SRC, IMAGES_OUT)


def sync_nav(book):
    """把 nav 与 extra.booknav 写进 mkdocs.yml 的标记区间。"""
    path = ROOT / "mkdocs.yml"
    if not path.exists():
        return
    text = path.read_text(encoding="utf-8")
    nav = ["nav:"]
    for vi, vol in enumerate(book["volumes"]):
        chapters = [c for c in book["chapters"] if c["vol"] == vi]
        if not chapters:
            continue
        nav.append("  - %s　%s:" % (vol["no"], vol["zh"]))
        for c in chapters:
            nav.append("      - 第 %d 章　%s: chapters/%s.md" % (c["num"], c["zh"], chapter_slug(c)))
    nav.append("  - 附录:")
    nav.append("      - 术语表: glossary.md")
    nav.append("      - 关于本书: about.md")

    booknav = ["  booknav:"]
    booknav.append("    - text: 首页")
    booknav.append("      link: .")
    booknav.append("    - text: 目录")
    booknav.append("      link: contents/")
    booknav.append("    - text: 卷")
    booknav.append("      children:")
    for vi, vol in enumerate(book["volumes"]):
        chapters = [c for c in book["chapters"] if c["vol"] == vi]
        if not chapters:
            continue
        booknav.append("        - text: %s　%s" % (vol["no"], vol["zh"]))
        booknav.append("          link: chapters/%s/" % chapter_slug(chapters[0]))
    booknav.append("    - text: 附录")
    booknav.append("      children:")
    booknav.append("        - text: 术语表")
    booknav.append("          link: glossary/")
    booknav.append("        - text: 关于本书")
    booknav.append("          link: about/")

    text = update_region(text, "# NAV:START", "# NAV:END", "\n".join(nav))
    text = update_region(text, "# BOOKNAV:START", "# BOOKNAV:END", "\n".join(booknav))
    path.write_text(text, encoding="utf-8")


def main():
    book = load_book()
    info = write_chapters(book)
    (DOCS / "contents.md").write_text(build_contents(book, info) + "\n", encoding="utf-8")
    (DOCS / "glossary.md").write_text(build_glossary(book) + "\n", encoding="utf-8")
    index = DOCS / "index.md"
    if index.exists():
        text = index.read_text(encoding="utf-8")
        text = update_region(text, "<!-- VOLUMES:START -->", "<!-- VOLUMES:END -->", build_volume_cards(book))
        text = update_region(text, "<!-- STATS:START -->", "<!-- STATS:END -->", build_stats(book, info))
        index.write_text(text, encoding="utf-8")
    sync_images()
    sync_nav(book)
    print("已生成 %d 个章节页、目录、术语表，并同步导航。" % len(book["chapters"]))


if __name__ == "__main__":
    main()
    from split_sections import split_long_chapters
    split_long_chapters()
    from link_internal_refs import link_internal_refs
    link_internal_refs()
