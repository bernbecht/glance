"""Desenho em texto: imagens em meio-bloco (▀) e o sumário lateral."""
from __future__ import annotations

import re

from rich.color import Color
from rich.style import Style
from rich.text import Text

from .sources import LINK_RE

HEAD_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*#*\s*$")
AMBER, CYAN, DIM, FG = "#e8b04f", "#74c7dc", "#8b93a1", "#d8d4cc"


def halfblock(img, cols: int, max_rows: int = 28) -> Text:
    """Cada célula mostra dois pixels: o de cima na cor do texto (▀), o de baixo no fundo."""
    from PIL import Image
    w, h = img.size
    cols = max(8, min(cols, w))
    rows2 = max(2, round(h * cols / w))          # altura em pixels; cada linha de texto = 2 pixels
    if rows2 > max_rows * 2:                      # imagem alta: encolhe mantendo a proporção
        cols = max(8, round(cols * max_rows * 2 / rows2))
        rows2 = max_rows * 2
    rows2 += rows2 % 2
    small = img.resize((cols, rows2), Image.LANCZOS)
    px = small.load()
    text = Text(no_wrap=True, overflow="crop")
    for y in range(0, rows2, 2):
        for x in range(cols):
            top, bottom = px[x, y], px[x, y + 1]
            text.append("▀", Style(color=Color.from_rgb(*top), bgcolor=Color.from_rgb(*bottom)))
        if y < rows2 - 2:
            text.append("\n")
    return text


def _plain(s: str) -> str:
    s = LINK_RE.sub(lambda m: m.group(1), s)
    return re.sub(r"[*_`]", "", s).strip()


def parse_headings(md: str) -> list[tuple[int, str]]:
    out, fence = [], False
    for line in md.splitlines():
        if line.startswith("```"):
            fence = not fence
            continue
        m = None if fence else HEAD_RE.match(line)
        if m:
            out.append((len(m.group(1)), _plain(m.group(2))))
    return out


def _section(title: str, width: int) -> Text:
    t = Text(title + " ", style=f"bold {DIM}")
    t.append("─" * max(0, width - len(title) - 1), style="#2a2f38")
    return t


def sidebar(width: int, headings: list[tuple[int, str]], current: int,
            info: str, n_links: int, n_images: int, images_on: bool) -> Text:
    out = Text()
    if len(headings) >= 2:
        out.append_text(_section("SUMÁRIO", width))
        out.append("\n")
        for i, (level, title) in enumerate(headings):
            indent = "  " * (level - 1)
            is_cur = i == current
            mark = "● " if is_cur else ("○ " if level <= 2 else "· ")
            room = width - len(indent) - 2
            label = title if len(title) <= room else title[: room - 1] + "…"
            style = f"bold {AMBER}" if is_cur else (FG if level <= 2 else DIM)
            line = Text(indent + mark + label, style=style)
            line.stylize(Style(meta={"@click": f"app.goto({i})"}))
            out.append_text(line)
            out.append("\n")
        out.append("\n")
    out.append_text(_section("PÁGINA", width))
    out.append("\n")
    for part in [p for p in info.split(" · ") if p][:3]:
        out.append(part + "\n", style=FG)
    out.append(f"{n_links} links", style=FG)
    if n_images:
        out.append(f" · {n_images} imagens" + ("" if images_on else " (ocultas)"), style=FG)
    out.append("\n\n")
    out.append_text(_section("PRIVACIDADE", width))
    out.append("\n")
    for k, v in (("cookies", "nenhum"), ("javascript", "desligado"), ("rastreio", "nenhum")):
        out.append(f"{k:<11}", style=DIM)
        out.append(v + "\n", style="#94cf7d")
    return out
