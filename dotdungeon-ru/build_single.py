#!/usr/bin/env python3
"""Сборка единого HTML-файла русского издания .dungeon.

Содержимое content/*.html склеивается в один документ:
  - style.css вставляется в <style>;
  - картинки из img/ заменяются на data:URI (base64);
  - шрифты DejaVu из fonts/ встраиваются как @font-face data:URI;
  - pdf-специфичные теги xhtml2pdf (<pdf:toc/>, <pdf:nextpage/>...) удаляются;
  - генерируется статическое СОДЕРЖАНИЕ со ссылками-якорями на h1-разделы.

Результат: dotdungeon-ru/dotDungeon_ru.html (один самодостаточный файл).
"""
import base64
import glob
import mimetypes
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
PARTS = sorted(glob.glob(os.path.join(BASE, "content", "*.html")))
OUT = os.path.join(BASE, "dotDungeon_ru.html")

FONTS = {
    "Sans": ("fonts/DejaVuSans.ttf", "fonts/DejaVuSans-Bold.ttf"),
    "Mono": ("fonts/DejaVuSansMono.ttf", "fonts/DejaVuSansMono-Bold.ttf"),
}


def data_uri(path, mime=None):
    if not os.path.isabs(path):
        path = os.path.join(BASE, path)
    with open(path, "rb") as f:
        b = f.read()
    if mime is None:
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    return "data:%s;base64,%s" % (mime, base64.b64encode(b).decode("ascii"))


def font_faces():
    out = []
    for name, (reg, bold) in FONTS.items():
        out.append(
            "@font-face { font-family: \"%s\"; src: url(\"%s\") format(\"truetype\"); font-weight: normal; font-style: normal; }"
            % (name, data_uri(reg, "font/ttf"))
        )
        out.append(
            "@font-face { font-family: \"%s\"; src: url(\"%s\") format(\"truetype\"); font-weight: bold; font-style: normal; }"
            % (name, data_uri(bold, "font/ttf"))
        )
    return "\n".join(out)


def replace_imgs(html):
    def repl(m):
        src = m.group(1)
        if src.startswith("data:"):
            return m.group(0)
        return 'src="%s"' % data_uri(src)
    return re.sub(r'src="([^"]+)"', repl, html)


def slugify(used, text):
    s = re.sub(r"[^a-zA-Zа-яА-Я0-9]+", "-", text.lower()).strip("-")
    s = s[:60] or "section"
    base = s
    n = 2
    while s in used:
        s = "%s-%d" % (base, n)
        n += 1
    used.add(s)
    return s


def inject_ids(html):
    """Проставляет id="..." в h1 и собирает список для оглавления."""
    used = set()
    entries = []

    def repl(m):
        attrs, text = m.group(1), m.group(2)
        clean = re.sub(r"<[^>]+>", "", text).strip()
        sid = slugify(used, clean)
        entries.append((sid, clean))
        if 'id="' in attrs:
            return m.group(0)
        return '<h1%s id="%s">%s</h1>' % (attrs, sid, text)

    html = re.sub(r"<h1([^>]*)>(.*?)</h1>", repl, html, flags=re.S)
    return html, entries


def build_toc_html(entries):
    trs = []
    for i, (sid, title) in enumerate(entries):
        cls = ' class="alt"' if i % 2 else ""
        trs.append('<tr%s><td class="num">%02d</td><td><a href="#%s">%s</a></td></tr>' % (cls, i + 1, sid, title))
    return (
        '<table class="t compact toc-static">\n'
        '<tr><th style="width:8%;">№</th><th>РАЗДЕЛ</th></tr>\n'
        + "\n".join(trs)
        + "\n</table>"
    )


SCALE = 1.65


def scale_pt(text):
    """Масштабирует все размеры в pt (для экранной читаемости)."""
    def repl(m):
        v = float(m.group(1)) * SCALE
        return ("%.1f" % v).rstrip("0").rstrip(".") + "pt"
    return re.sub(r"(\d+(?:\.\d+)?)pt", repl, text)


SCREEN_CSS = """
/* ---------- Экранный режим единого HTML ---------- */
body.page {
  max-width: 920px;
  margin: 0 auto;
  padding: 28px 26px 80px 26px;
  background-color: #ffffff;
}
body.page img { max-width: 100%; height: auto; }
.pagebreak { border-top: 1.5pt solid #111111; margin: 30pt 0 16pt 0; height: 0; }
.toc-static a { color: #111111; text-decoration: none; }
.toc-static a:hover { text-decoration: underline; }
.toc-static td { padding-top: 1.5pt; padding-bottom: 1.5pt; }
@media print {
  @page { size: A4; margin: 14mm 12mm; }
  body.page { max-width: none; padding: 0; font-size: 10pt; }
  .pagebreak { border-top: none; margin: 0; page-break-before: always; }
}
"""


def main():
    style = open(os.path.join(BASE, "style.css"), encoding="utf-8").read()
    # Убираем pdf-специфичные @page-блоки и относительные @font-face (их заменяют data-URI выше).
    style = re.sub(r"@page[^{]*\{(?:[^{}]*\{[^{}]*\}[^{}]*)*\}", "", style)
    style = re.sub(r"@font-face\s*\{[^}]*\}", "", style)
    style = re.sub(r"\n{3,}", "\n\n", style)
    # На экране CSS-размеры в pt слишком мелкие — масштабируем их.
    style = scale_pt(style) + SCREEN_CSS
    body_parts = []
    for path in PARTS:
        body_parts.append(open(path, encoding="utf-8").read())
    body = "\n".join(body_parts)

    # 0. Маркер оглавления (до удаления pdf-тегов).
    body = body.replace('<pdf:toc leader=" . " />', "<!-- TOC_PLACEHOLDER -->")

    # 1. Убираем xhtml2pdf-специфичные теги.
    body = re.sub(r"<pdf:[^>]*/>", "", body)
    body = re.sub(r"<pdf:[^>]*>.*?</pdf:[^>]*>", "", body, flags=re.S)

    # 2. Проставляем якоря на h1 и строим статическое оглавление.
    body, entries = inject_ids(body)
    toc_html = build_toc_html(entries)
    body = body.replace("<!-- TOC_PLACEHOLDER -->", toc_html)

    # 2b. Масштабируем pt-размеры во встроенных style="..." (кроме ширины в cm).
    body = re.sub(r'style="([^"]*)"', lambda m: 'style="%s"' % scale_pt(m.group(1)), body)

    # 3. Картинки → data URI.
    body = replace_imgs(body)

    # 4. Шрифты в стили.
    style_full = font_faces() + "\n" + style

    html = """<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>.dungeon — русское издание (документация)</title>
<meta name="author" content="Snow; перевод на русский язык — сообщество">
<meta name="description" content=".dungeon — настольная ролевая игра о мёртвом MMO. Русский перевод, оформление в стиле компьютерной документации.">
<style>
%s
</style>
</head>
<body class="page">
%s
</body>
</html>
""" % (style_full, body)

    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    print("Готово:", OUT, os.path.getsize(OUT) // 1024, "КБ")


if __name__ == "__main__":
    main()
