#!/usr/bin/env python3
"""Сборка русского PDF-издания .dungeon из HTML-частей.

Требуется: pip install xhtml2pdf pymupdf
Запуск:    python3 build.py
Результат: dotdungeon-ru/dotDungeon_ru.pdf
"""
import glob
import os
import sys

from xhtml2pdf import pisa

BASE = os.path.dirname(os.path.abspath(__file__))
PARTS = sorted(glob.glob(os.path.join(BASE, "content", "*.html")))


def main(out_name="dotDungeon_ru.pdf"):
    style = open(os.path.join(BASE, "style.css"), encoding="utf-8").read()
    body = []
    for path in PARTS:
        body.append(open(path, encoding="utf-8").read())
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
<body>
%s
</body>
</html>
""" % (style, "\n".join(body))

    out_path = os.path.join(BASE, out_name)
    # xhtml2pdf берёт каталог ресурсов из dirname(path), поэтому передаём
    # путь к файлу-«документу» внутри каталога сборки, а не сам каталог.
    doc_path = os.path.join(BASE, "index.html")
    with open(out_path, "wb") as f:
        result = pisa.CreatePDF(
            html.encode("utf-8"),
            dest=f,
            path=doc_path,
            encoding="utf-8",
        )
    if result.err:
        print("ОШИБКИ СБОРКИ:", result.err, file=sys.stderr)
        sys.exit(1)
    print("Готово:", out_path, os.path.getsize(out_path) // 1024, "КБ")


if __name__ == "__main__":
    main(*sys.argv[1:])
