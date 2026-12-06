# ---------------------------------------------------------------------------
# {{TITLE}} · 中文译注 —— MkDocs + Material
# 章节页、目录、术语表由 scripts/build_site.py 生成；nav 会自动写入标记区间
# ---------------------------------------------------------------------------
site_name: {{TITLE}}
site_url: {{SITE_URL}}
site_description: {{DESCRIPTION}}
site_author: {{AUTHORS}}
copyright: 译文仅供学习交流 · 原书版权归原作者与出版方所有

docs_dir: docs
site_dir: site

theme:
  name: material
  custom_dir: overrides
  language: zh
  font: false
  favicon: assets/favicon.svg
  palette:
    - scheme: default
      primary: custom
      accent: custom
      toggle:
        icon: material/weather-night
        name: 切换到深色模式
    - scheme: slate
      primary: custom
      accent: custom
      toggle:
        icon: material/weather-sunny
        name: 切换到浅色模式
  features:
    - navigation.sections
    - navigation.top
    - navigation.footer
    - navigation.tracking
    - search.suggest
    - search.highlight
    - content.code.copy
    - toc.follow

plugins:
  - search:
      lang:
        - zh
        - en
      separator: '[\s\-\.，。；：、！？（）《》]+'

markdown_extensions:
  - admonition
  - attr_list
  - def_list
  - footnotes
  - md_in_html
  - tables
  - toc:
      title: 本页目录
      permalink: true
      toc_depth: 3
  - pymdownx.details
  - pymdownx.superfences
  - pymdownx.highlight:
      pygments_lang_class: true
      anchor_linenums: false
  - pymdownx.inlinehilite

not_in_nav: |
  /index.md
  /contents.md

# NAV:START
nav: []
# NAV:END

extra:
  generator: false
  homepage: .
  repo: {{REPO}}
  # BOOKNAV:START
  booknav: []
  # BOOKNAV:END

extra_css:
  - assets/css/book.css

extra_javascript:
  - assets/js/book.js
