#!/usr/bin/env python3
"""Сборка «просто HTML с текстом книги» — чистая читаемая версия .dungeon.

Берёт content/*.html, убирает декоративную оболочку (оконные рамки, разделители,
картинки, pdf-теги) и собирает один простой HTML-файл: заголовки h1–h4,
абзацы, списки и таблицы. Никаких шрифтов-картинок и стилей вёрстки.

Результат: dotdungeon-ru/dotDungeon_text.html
"""
import glob
import html
import os
import re
from html.parser import HTMLParser

BASE = os.path.dirname(os.path.abspath(__file__))
PARTS = sorted(glob.glob(os.path.join(BASE, "content", "*.html")))
OUT = os.path.join(BASE, "dotDungeon_text.html")

VOID = {"br", "img", "meta", "link", "hr", "input", "col", "area", "base", "source", "wbr"}
SKIP_TAGS = {"img", "script", "style", "head", "meta", "link", "hr"}
SKIP_CLASSES = {"pagebreak", "rule", "rule-thin", "sep", "gap", "man-head", "man-foot", "fig", "cap"}
WINBAR_RE = re.compile(r"\[\s*_?\s*\]\s*\[\s*□\s*\]\s*\[\s*×\s*\]")


class Node:
    __slots__ = ("tag", "attrs", "children", "text")

    def __init__(self, tag=None, text=None, attrs=None):
        self.tag = tag
        self.text = text
        self.attrs = attrs or {}
        self.children = []

    def cls(self):
        return set(self.attrs.get("class", "").split())


class TreeParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        if tag.startswith("pdf:"):
            return
        node = Node(tag, attrs=dict(attrs))
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        if tag.startswith("pdf:"):
            return
        self.stack[-1].children.append(Node(tag, attrs=dict(attrs)))

    def handle_endtag(self, tag):
        if tag in VOID or tag.startswith("pdf:"):
            return
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(Node(text=data))


def clean_ws(s):
    return s.replace("\xa0", " ").replace("\u200b", "")


def esc(s):
    return html.escape(clean_ws(s), quote=False)


def norm(s):
    return " ".join(clean_ws(s).split())


def text_of(node):
    if node.tag is None:
        return node.text or ""
    if node.tag == "br":
        return " "
    if node.tag in SKIP_TAGS:
        return ""
    return "".join(text_of(c) for c in node.children)


def lines_of(node):
    """Текст с разбиением по <br> на строки."""
    parts = []

    def walk(n):
        if n.tag is None:
            parts.append(n.text or "")
        elif n.tag == "br":
            parts.append("\n")
        elif n.tag in ("div", "p"):
            if parts and not parts[-1].endswith("\n"):
                parts.append("\n")
            for c in n.children:
                walk(c)
            if parts and not parts[-1].endswith("\n"):
                parts.append("\n")
        elif n.tag in SKIP_TAGS:
            return
        else:
            for c in n.children:
                walk(c)

    walk(node)
    raw = clean_ws("".join(parts))
    return [ln.strip() for ln in raw.split("\n")]


def clean_title(s):
    return norm(WINBAR_RE.sub("", s))


def render_inline(node):
    """Содержимое абзаца с сохранением <b>/<i>."""
    out = []

    def walk(n):
        for c in n.children:
            if c.tag is None:
                out.append(esc(c.text or ""))
            elif c.tag == "br":
                out.append("<br>")
            elif c.tag in ("b", "strong"):
                out.append("<b>%s</b>" % norm(text_of(c)))
            elif c.tag in ("i", "em"):
                out.append("<i>%s</i>" % norm(text_of(c)))
            elif c.tag in SKIP_TAGS:
                continue
            else:
                walk(c)

    walk(node)
    s = clean_ws("".join(out))
    s = re.sub(r"\s+", " ", s).strip()
    s = s.replace("<br> ", "<br>").replace(" <br>", "<br>")
    return s


def collect_rows(table):
    rows = []

    def walk(n):
        for c in n.children:
            if c.tag == "tr":
                cells = []
                for cell in c.children:
                    if cell.tag in ("td", "th"):
                        cells.append((cell.tag, norm(text_of(cell))))
                if any(t for _, t in cells):
                    rows.append(cells)
            elif c.tag in ("tbody", "thead", "tfoot"):
                walk(c)

    walk(table)
    return rows


def is_winbar_table(table):
    txt = text_of(table)
    return bool(WINBAR_RE.search(txt)) and len(norm(txt)) < 160


def render_table(rows):
    ncols = max(len(r) for r in rows)
    out = ["\n<table>\n"]
    for row in rows:
        cells = []
        for tag, txt in row:
            t = "th" if tag == "th" else "td"
            span = ' colspan="%d"' % ncols if (len(row) == 1 and ncols > 1) else ""
            cells.append("<%s%s>%s</%s>" % (t, span, esc(txt if txt else "—"), t))
        out.append("<tr>%s</tr>\n" % "".join(cells))
    out.append("</table>\n")
    return "".join(out)


TOC = []
_SLUGS = set()


def slugify(text):
    t = text.lower()
    t = re.sub(r"[^a-zA-Zа-яА-Я0-9]+", "-", t).strip("-") or "section"
    base, n = t[:60], 2
    while t in _SLUGS:
        t = "%s-%d" % (base, n)
        n += 1
    _SLUGS.add(t)
    return t


def render_node(node, out):
    t = node.tag
    if t is None:
        txt = norm(node.text or "")
        if txt:
            out.append("\n<p>%s</p>\n" % esc(txt))
        return

    if t in SKIP_TAGS:
        return

    if t in ("root", "body", "html"):
        for c in node.children:
            render_node(c, out)
        return

    cls = node.cls()
    if cls & SKIP_CLASSES:
        return

    if t in ("h1", "h2", "h3", "h4"):
        txt = clean_title(text_of(node))
        if txt:
            if t == "h1":
                sid = slugify(txt)
                TOC.append((sid, txt))
                out.append('\n\n<h1 id="%s">%s</h1>\n\n' % (sid, esc(txt)))
            else:
                out.append("\n\n<%s>%s</%s>\n\n" % (t, esc(txt), t))
        return

    if t == "p":
        inner = render_inline(node)
        if inner:
            out.append("\n<p>%s</p>\n" % inner)
        return

    if t in ("ul", "ol"):
        out.append("\n<%s>\n" % t)
        for c in node.children:
            render_node(c, out)
        out.append("</%s>\n" % t)
        return

    if t == "li":
        txt = norm(text_of(node))
        if txt:
            out.append("<li>%s</li>\n" % esc(txt))
        return

    if t == "pre":
        txt = "\n".join(l.rstrip() for l in clean_ws(text_of(node)).strip("\n").split("\n"))
        if txt.strip():
            out.append("\n<pre>%s</pre>\n" % html.escape(txt))
        return

    if t == "table":
        if "cols" in cls:
            # layout-обёртка из колонок: раскрываем по колонкам как обычные блоки
            for tr in node.children:
                if tr.tag != "tr":
                    continue
                for td in tr.children:
                    if td.tag in ("td", "th"):
                        for c in td.children:
                            render_node(c, out)
            return
        if is_winbar_table(node):
            return
        rows = collect_rows(node)
        if rows:
            out.append(render_table(rows))
        return

    if t == "br":
        return

    if t == "div":
        if "bar" in cls:
            txt = clean_title(text_of(node))
            if txt:
                out.append("\n<h4>%s</h4>\n" % esc(txt))
            return
        if "code" in cls:
            lines = [clean_title(l) for l in lines_of(node)]
            lines = [l for l in lines if l]
            if lines:
                out.append("\n<pre>%s</pre>\n" % html.escape("\n".join(lines)))
            return
        if "term" in cls:
            for l in lines_of(node):
                if l:
                    out.append("\n<p>%s</p>\n" % esc(clean_title(l)))
            return
        if "note" in cls or "bul" in cls:
            for l in lines_of(node):
                if l:
                    out.append("\n<p>%s</p>\n" % esc(clean_title(l)))
            return
        if "title-big" in cls:
            txt = clean_title(text_of(node))
            if txt and txt.lower() != ".dungeon":
                out.append("\n\n<h1>%s</h1>\n\n" % esc(txt))
            return
        if "title-sub" in cls:
            # подзаголовок титула: оставляем, если это не задняя обложка (она без картинки)
            pass
            return
        if "man-head" in cls or "man-foot" in cls:
            return
        # обычный контейнер — рендерим содержимое
        for c in node.children:
            render_node(c, out)
        return

    # инлайновые и прочие теги на блочном уровне
    if t in ("span", "b", "strong", "i", "em", "a"):
        txt = norm(text_of(node))
        if txt:
            out.append("\n<p>%s</p>\n" % esc(txt))
        return

    for c in node.children:
        render_node(c, out)
    if node.text and norm(node.text):
        out.append("\n<p>%s</p>\n" % esc(norm(node.text)))


TEMPLATE_CSS = """
  html { -webkit-text-size-adjust: 100%; }
  body { font-family: Georgia, "Times New Roman", serif; font-size: 17px; line-height: 1.55;
         max-width: 780px; margin: 0 auto; padding: 24px 20px 80px; color: #1a1a1a; background: #fff; }
  h1 { font-family: Arial, Helvetica, sans-serif; font-size: 28px; margin: 48px 0 16px; padding-bottom: 6px;
       border-bottom: 2px solid #1a1a1a; }
  h2 { font-family: Arial, Helvetica, sans-serif; font-size: 21px; margin: 28px 0 8px; }
  h3 { font-family: Arial, Helvetica, sans-serif; font-size: 17px; margin: 20px 0 6px; }
  h4 { font-family: Arial, Helvetica, sans-serif; font-size: 15px; margin: 14px 0 4px; color: #333; }
  p { margin: 0 0 10px; }
  table { border-collapse: collapse; width: 100%; margin: 10px 0 18px; font-size: 15px; }
  th, td { border: 1px solid #bbb; padding: 4px 7px; text-align: left; vertical-align: top; }
  th { background: #eee; font-family: Arial, Helvetica, sans-serif; font-size: 13px; }
  tr:nth-child(even) td { background: #f7f7f7; }
  pre { white-space: pre-wrap; font-size: 14px; background: #f4f4f4; padding: 8px 10px; }
  h1.book-title { font-size: 40px; border-bottom: 2px solid #1a1a1a; margin-top: 8px; }
  p.book-sub { font-size: 19px; font-style: italic; margin-bottom: 4px; }
  p.book-note { color: #555; font-size: 14px; margin-bottom: 24px; }
  .toc ol { columns: 2; column-gap: 32px; padding-left: 22px; margin: 12px 0 20px; font-family: Arial, Helvetica, sans-serif; font-size: 15px; }
  .toc li { margin: 0 0 4px; break-inside: avoid; }
  .toc a { color: #1a1a1a; text-decoration: none; }
  .toc a:hover { text-decoration: underline; }
  @media (max-width: 600px) { body { font-size: 16px; } table { font-size: 14px; } }
"""


def main():
    out = []
    for path in PARTS:
        s = open(path, encoding="utf-8").read()
        # комментарии-разделители и pdf-теги не парсим
        s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
        s = re.sub(r"<pdf:[^>]*/?>", "", s)
        p = TreeParser()
        p.feed(s)
        render_node(p.root, out)
    body = "".join(out)

    body = re.sub(r"<p>\s*\[ _ \]\[ □ \]\[ × \]\s*</p>", "", body, flags=re.S)
    body = re.sub(r"<p>\s*\[ _ \]\s*(?:<br>\s*)?\[ □ \]\s*(?:<br>\s*)?\[ × \]\s*</p>", "", body, flags=re.S)
    for pat in (
        r"<p>\s*\.dungeon // руководство · рус\. изд\.[^<]*</p>",
        r"<p>\s*\.dungeon@annwn:~\$ \./dotdungeon[^<]*</p>",
        r"<p>\s*\.dungeon // русское издание · руководство[^<]*(?:<br>стр\.[^<]*)?</p>",
        r"<p>\s*DOTDUNGEON\.EXE —[^<]*</p>",
    ):
        body = re.sub(pat, "", body)
    body = re.sub(r"<h4>\s*</h4>", "", body)
    # Вместо служебной подписи — статическое оглавление по h1.
    toc_html = ['<nav class="toc"><ol>']
    for sid, txt in TOC:
        if txt.strip().upper() == "СОДЕРЖАНИЕ":
            continue
        toc_html.append('<li><a href="#%s">%s</a></li>' % (sid, html.escape(txt)))
    toc_html.append("</ol></nav>\n")
    body = body.replace(
        "<p>Оглавление собирается автоматически из заголовков разделов и подразделов.</p>",
        "".join(toc_html),
    )
    body = re.sub(r"<p>\s*</p>", "", body)
    body = re.sub(r"\n{3,}", "\n\n", body)
    # Оглавление — в начало документа, перед ним — титульный блок
    m = re.search(r'<h1 id="содержание">СОДЕРЖАНИЕ</h1>\s*<nav class="toc">.*?</nav>\s*', body, re.S)
    title_block = (
        '<h1 class="book-title">.dungeon</h1>\n'
        '<p class="book-sub">Настольная ролевая игра о умирающем MMO,<br>'
        'которое цепляется за жизнь на тайных серверах</p>\n'
        '<p class="book-note">Русское издание · текст книги</p>\n\n'
    )
    if m:
        block = m.group(0)
        body = body[:m.start()] + body[m.end():]
        body = title_block + block + body
    else:
        body = title_block + body
    body = body.strip() + "\n"

    doc = (
        "<!DOCTYPE html>\n"
        '<html lang="ru">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>.dungeon — текст книги (русское издание)</title>\n"
        "<style>" + TEMPLATE_CSS + "</style>\n"
        "</head>\n"
        "<body>\n" + body + "</body>\n"
        "</html>\n"
    )
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(doc)
    print("Готово:", OUT, os.path.getsize(OUT) // 1024, "КБ")


if __name__ == "__main__":
    main()
