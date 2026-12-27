"""glance: navegador de texto para o terminal que entende perguntas."""
from __future__ import annotations

import asyncio
import itertools
import re
import subprocess
import sys
import time

from textual import events, on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from rich.text import Text
from textual.widgets import Input, Markdown, Static

from . import face
from .home import Home
from .render import halfblock, parse_headings, sidebar
from .sources import (IMG_MARK_RE, LINK_RE, Page, ask, classify, fetch_image, fetch_jina,
                      fetch_page, host, search)

SPIN = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
HINT_CHARS = "asdfghjklqwertyuiopzxcvbnm"
MODE_LABEL = {"read": "LEITURA", "answer": "RESPOSTA", "search": "BUSCA", "error": "ERRO"}

KEY_LIST = [
    ("?", "perguntar ao Claude (rápido)"),
    ("??", "perguntar e pesquisar a fundo"),
    ("o", "abrir URL ou buscar no DuckDuckGo"),
    ("f", "seguir um link pelas letras dele"),
    ("H  L", "voltar · avançar"),
    ("j  k", "rolar linha"),
    ("espaço  b", "rolar página"),
    ("g  G", "topo · fim"),
    ("[  ]", "seção anterior · próxima"),
    ("t", "mostrar/esconder o sumário"),
    ("i", "mostrar/esconder imagens"),
    ("r", "recarregar"),
    ("J", "abrir via r.jina.ai (sites com JavaScript)"),
    ("y", "copiar a URL"),
    ("h  F1", "esta ajuda"),
    ("Esc", "cancelar"),
    ("q", "sair"),
]
KEYS = "\n".join(f"- `{k}` {a}" for k, a in KEY_LIST) + (
    "\n\nPelo terminal: `glance site.com` · `glance \"? pergunta\"` · `glance termos de busca` · `glance --help`\n"
)


class HelpScreen(ModalScreen):
    BINDINGS = [Binding("escape,h,f1,q", "dismiss", "fechar")]
    DEFAULT_CSS = """
    HelpScreen { align: center middle; background: #101216 70%; }
    #help { width: 72; max-width: 95%; height: auto; max-height: 90%; background: #181b21;
            border: round #e8b04f; padding: 1 2; }
    #help Markdown { background: #181b21; margin: 0; padding: 0; }
    """

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="help"):
            yield Markdown("## Comandos do glance\n\n" + KEYS + "\n*Esc, h ou q fecha.*", open_links=False)

CSS = """
Screen { background: #101216; color: #d8d4cc; }
#bar { dock: top; height: 1; background: #181b21; }
#prompt { width: 3; color: #e8b04f; text-style: bold; padding: 0 0 0 1; }
#cmd { border: none; height: 1; padding: 0; background: #181b21; color: #d8d4cc; }
#cmd:focus { border: none; background: #181b21; }
#cmd > .input--placeholder { color: #8b93a1; }
#main { height: 1fr; }
#home { display: none; }
.at-home #home { display: block; }
.at-home #bar, .at-home #view, .at-home #status { display: none; }
.at-home #bottom { height: 1; }
#view { width: 1fr; padding: 1 4 1 4; background: #101216; scrollbar-size-vertical: 1; }
#view Markdown { background: #101216; padding: 0; margin: 0; max-width: 110; }
#side { width: 34; border-left: solid #2a2f38; padding: 1 2; background: #101216; scrollbar-size-vertical: 1; }
#toc { link-style: none; link-background: transparent; link-color: #d8d4cc;
       link-style-hover: bold; link-background-hover: #181b21; link-color-hover: #e8b04f; }
ImageBlock { margin: 0 0 1 0; height: auto; width: auto; color: #8b93a1; }
.imgph { margin: 0 0 1 0; color: #8b93a1; }
#bottom { dock: bottom; height: 2; }
#status { height: 1; background: #181b21; }
#keys { height: 1; background: #101216; color: #8b93a1; padding: 0 1; }
#mode { width: 10; padding: 0 1; background: #e8b04f; color: #101216; text-style: bold; }
#where { width: 1fr; padding: 0 1; color: #8b93a1; }
#info { width: 48; padding: 0 1; color: #8b93a1; text-align: right; }
#face { width: 8; padding: 0 1 0 0; }
.face-top { margin: 0 0 1 0; }
MarkdownH1 { content-align: left top; text-align: left; color: #e8b04f; background: transparent;
             text-style: bold; border-bottom: heavy #e8b04f 50%; padding: 0; margin: 0 0 1 0; }
MarkdownH2 { color: #74c7dc; background: transparent; text-style: bold;
             border-bottom: solid #2a2f38; margin: 1 0 1 0; padding: 0; }
MarkdownH3, MarkdownH4 { color: #74c7dc; background: transparent; text-style: bold; margin: 1 0 0 0; }
"""


class ImageBlock(Static):
    """Uma imagem da página, desenhada em meio-bloco quando termina de baixar."""

    def __init__(self, src: str, alt: str) -> None:
        super().__init__(Text(f"◌ imagem{': ' + alt if alt else ''}", style="#8b93a1"))
        self.src, self.alt = src, alt

    def on_mount(self) -> None:
        self.app.load_image(self)


CHUNK_CHARS = 1500
INITIAL_ITEMS = 12   # blocos montados ao abrir a página
BATCH_ITEMS = 8      # blocos a mais quando a rolagem chega perto do fim
LIST_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")


def split_chunks(md: str) -> list[str]:
    """Agrupa os parágrafos em blocos; cada bloco vira um widget Markdown independente."""
    blocks, buf, fence = [], [], False
    for line in md.split("\n"):
        if line.startswith("```"):
            fence = not fence
        if not fence and not line.strip() and buf:
            blocks.append("\n".join(buf))
            buf = []
        elif line.strip() or fence:
            buf.append(line)
    if buf:
        blocks.append("\n".join(buf))
    chunks, cur, size = [], [], 0
    for b in blocks:
        same_list = cur and LIST_RE.match(cur[-1]) and LIST_RE.match(b)
        if cur and not same_list and (size + len(b) > CHUNK_CHARS or b.startswith("#")):
            chunks.append("\n\n".join(cur))
            cur, size = [], 0
        cur.append(b)
        size += len(b)
    if cur:
        chunks.append("\n\n".join(cur))
    return chunks


def label_links(md: str, labels: list[str], start: int) -> tuple[str, dict[str, str], int]:
    """Insere `rótulo` antes de cada link http do bloco. Devolve o texto, o mapa e o próximo índice."""
    out, last, urls, i = [], 0, {}, start
    for m in LINK_RE.finditer(md):
        if not m.group(2).startswith(("http://", "https://")) or i >= len(labels):
            continue
        out.append(md[last:m.start()])
        out.append(f"`{labels[i]}` {m.group(0)}")
        urls[labels[i]] = m.group(2)
        last, i = m.end(), i + 1
    out.append(md[last:])
    return "".join(out), urls, i


def make_labels(n: int) -> list[str]:
    k = 1
    while len(HINT_CHARS) ** k < n:
        k += 1
    return ["".join(p) for p in itertools.product(HINT_CHARS, repeat=k)][:n]


class Glance(App):
    CSS = CSS
    TITLE = "glance"
    BINDINGS = [
        Binding("question_mark", "ask", "perguntar"),
        Binding("o", "open", "abrir"),
        Binding("f", "hints", "links"),
        Binding("H", "back", "voltar"),
        Binding("backspace", "back", show=False),
        Binding("L", "forward", "avançar"),
        Binding("j", "scroll('down')", show=False),
        Binding("k", "scroll('up')", show=False),
        Binding("space", "scroll('pagedown')", show=False),
        Binding("b", "scroll('pageup')", show=False),
        Binding("g", "scroll('home')", show=False),
        Binding("G", "scroll('end')", show=False),
        Binding("left_square_bracket", "section(-1)", show=False),
        Binding("right_square_bracket", "section(1)", show=False),
        Binding("t", "toggle_side", "sumário"),
        Binding("i", "toggle_images", "imagens"),
        Binding("r", "reload", "recarregar"),
        Binding("J", "jina", "via jina"),
        Binding("y", "copy", "copiar URL"),
        Binding("escape", "cancel", show=False),
        Binding("h,f1", "help", "ajuda"),
        Binding("q", "quit", "sair"),
    ]

    # sem página aberta, estas ações não têm o que fazer
    PAGE_ACTIONS = {"hints", "scroll", "section", "toggle_side", "toggle_images", "reload", "jina", "copy"}

    def __init__(self, start: str = "") -> None:
        super().__init__()
        self.start = start
        self.history: list[tuple[Page, str, str]] = []  # (página, tipo, argumento)
        self.pos = -1
        self.mode = "idle"  # idle | ask | open | hint
        self.labels: dict[str, str] = {}
        self.spin_timer = None
        self.spin_i = 0
        self.spin_t0 = 0.0
        self.spin_label = ""
        self.side_on = True
        self.images_on = True
        self.img_cache: dict = {}
        self.img_sem: asyncio.Semaphore | None = None
        self.headings: list[tuple[int, str]] = []
        self.head_widgets: list | None = None
        self.anchor = None
        self.cur_head = 0
        self.face_tick = 0
        self.face_shown = None

    # ---------- layout ----------
    def compose(self) -> ComposeResult:
        with Horizontal(id="bar"):
            yield Static("›", id="prompt")
            yield Input(id="cmd", placeholder="aperte ? para perguntar ou o para abrir")
        with Horizontal(id="main"):
            yield Home(id="home")
            yield VerticalScroll(id="view")
            with VerticalScroll(id="side"):
                yield Static("", id="toc")
        with Vertical(id="bottom"):
            with Horizontal(id="status"):
                yield Static("", id="mode")
                yield Static("", id="where")
                yield Static("", id="info")
                yield Static("", id="face")
            yield Static("", id="keys")

    async def on_mount(self) -> None:
        self.view = self.query_one("#view", VerticalScroll)
        self.side = self.query_one("#side")
        self.toc = self.query_one("#toc", Static)
        self.hinted: list = []
        self.img_sem = asyncio.Semaphore(4)
        self.set_interval(0.3, self.track_section)
        self.set_interval(0.1, self.tick_face)
        self.home = self.query_one(Home)
        self.view.focus()
        if classify(self.start)[1]:
            self.route(self.start)
        else:
            await self.show(Page("home", "glance", ""), push=True, kind="home", arg="")

    # ---------- estado ----------
    @property
    def current(self) -> Page | None:
        return self.history[self.pos][0] if 0 <= self.pos < len(self.history) else None

    @property
    def at_home(self) -> bool:
        return bool(self.current and self.current.kind == "home")

    def check_action(self, action: str, parameters: tuple) -> bool | None:
        return not (self.at_home and action in self.PAGE_ACTIONS)

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        prompt = {"idle": "›", "ask": "?", "open": "o", "hint": "f"}[mode]
        holder = {
            "idle": "aperte ? para perguntar ou o para abrir",
            "ask": "pergunta (comece com ? para pesquisar a fundo) · Esc cancela",
            "open": "URL ou termos de busca · Esc cancela",
            "hint": "digite as letras do link · Esc cancela",
        }[mode]
        self.query_one("#prompt", Static).update(prompt)
        cmd = self.query_one("#cmd", Input)
        cmd.placeholder = holder
        cmd.value = ""
        if mode == "idle":
            self.query_one("#view").focus()
        else:
            cmd.focus()
        self.refresh_status()

    def face_state(self) -> str:
        if self.spin_timer:
            return "think"
        if self.mode == "hint":
            return "links"
        page = self.current
        return {"read": "read", "search": "search", "answer": "answer", "error": "error"}.get(
            page.kind if page else "", "home")

    def tick_face(self) -> None:
        self.face_tick += 1
        state = self.face_state()
        shown = (state, face.frame(state, self.face_tick))
        if shown != self.face_shown:
            self.face_shown = shown
            self.query_one("#face", Static).update(Text(shown[1], style=face.color(state)))
            self.home.set_face(shown[1], face.color(state))

    FOOTER_KEYS = {
        "home-field": [("Enter", "ir"), ("↑ ↓", "exemplos"), ("F1", "ajuda"), ("Ctrl+Q", "sair")],
        "home": [("o", "digitar"), ("?", "perguntar"), ("h", "ajuda"), ("q", "sair")],
        "idle": [("?", "perguntar"), ("o", "abrir"), ("f", "links"), ("H", "voltar"),
                 ("[ ]", "seções"), ("t", "sumário"), ("i", "imagens"), ("h", "ajuda"), ("q", "sair")],
        "ask": [("Enter", "perguntar"), ("??", "a fundo"), ("Esc", "cancelar")],
        "open": [("Enter", "abrir"), ("Esc", "cancelar")],
        "hint": [("a-z", "letras do link"), ("Esc", "cancelar")],
        "loading": [("Esc", "cancelar")],
    }

    def refresh_keys(self) -> None:
        mode = "loading" if self.spin_timer and self.mode == "idle" else self.mode
        if mode == "idle" and self.at_home:
            mode = "home-field" if self.home.field.has_focus else "home"
        items = self.FOOTER_KEYS[mode]
        if mode == "idle" and self.current and self.current.kind == "read" and "sem texto" in self.current.info:
            items = [("J", "abrir via jina")] + items
        text = "  ".join(f"[b #101216 on #e8b04f] {k} [/] {label}" for k, label in items)
        self.query_one("#keys", Static).update(text)

    def refresh_status(self) -> None:
        self.refresh_keys()
        page = self.current
        if self.mode == "hint":
            label = "LINKS"
        elif self.mode == "ask":
            label = "PERGUNTA"
        elif self.mode == "open":
            label = "ABRIR"
        else:
            label = MODE_LABEL.get(page.kind, "") if page else ""
        self.query_one("#mode", Static).update(label)
        where = (page.url or page.title) if page else ""
        self.query_one("#where", Static).update(where)
        if not self.spin_timer:
            self.query_one("#info", Static).update(page.info if page else "")

    async def show(self, page: Page, push: bool = True, kind: str = "", arg: str = "") -> None:
        if push:
            self.history = self.history[: self.pos + 1] + [(page, kind, arg)]
            self.pos = len(self.history) - 1
        elif 0 <= self.pos < len(self.history):
            self.history[self.pos] = (page, kind, arg)
        await self.render_page(page)

    async def render_page(self, page: Page) -> None:
        """Monta a página aos poucos: só os primeiros blocos agora, o resto conforme a rolagem."""
        self.labels, self.hinted = {}, []
        self.items, self.head_item, self.headings = [], [], []
        was_home = self.screen_stack[0].has_class("at-home")
        self.screen_stack[0].set_class(page.kind == "home", "at-home")
        if page.kind == "home":
            self.mounted, self.head_widgets, self.anchor = 0, None, None
            await self.view.remove_children()
            self.home.reset()
            self.update_side()
            self.refresh_status()
            return
        if was_home:
            self.view.focus()
        parts = IMG_MARK_RE.split(page.markdown)  # texto, índice, texto, índice…
        for i, part in enumerate(parts):
            if i % 2 == 0:
                for chunk in split_chunks(part):
                    heads = parse_headings(chunk)
                    self.headings += heads
                    self.head_item += [len(self.items)] * len(heads)
                    self.items.append(("md", chunk))
            else:
                self.items.append(("img",) + tuple(page.images[int(part)]))
        self.mounted = 0
        with self.batch_update():
            await self.view.remove_children()
            if page.kind == "answer":
                await self.view.mount(Static(Text(face.FACES["answer"][0], style=face.color("answer")),
                                             classes="face-top"))
            await self.mount_more(INITIAL_ITEMS)
        self.head_widgets, self.cur_head = None, 0
        self.view.scroll_home(animate=False)
        self.update_side()
        self.refresh_status()

    def make_widget(self, item):
        if item[0] == "md":
            w = Markdown(item[1], open_links=False)
            w.src_md = item[1]
            return w
        _, src, alt = item
        if self.images_on:
            return ImageBlock(src, alt)
        return Static(Text(f"▣ imagem{': ' + alt if alt else ''}  (i mostra)", style="#8b93a1"), classes="imgph")

    async def mount_more(self, n: int) -> None:
        batch = self.items[self.mounted:self.mounted + n]
        if not batch:
            return
        self.mounted += len(batch)
        await self.view.mount_all([self.make_widget(it) for it in batch])
        self.head_widgets = None

    async def mount_until(self, item_index: int) -> None:
        if item_index >= self.mounted:
            await self.mount_more(item_index - self.mounted + 1 + BATCH_ITEMS)
            await asyncio.sleep(0)  # deixa o layout calcular as posições

    def visible_chunks(self) -> list[Markdown]:
        top = self.view.scroll_y
        bottom = top + self.view.size.height
        out = []
        for w in self.view.query_children(Markdown):
            y = w.virtual_region.y
            if y + w.virtual_region.height >= top and y <= bottom:
                out.append(w)
            elif y > bottom:
                break
        return out

    async def show_hints(self) -> None:
        """Rotula só os links dos blocos visíveis: poucos rótulos, curtos, e sem redesenhar a página."""
        chunks = self.visible_chunks()
        n = sum(1 for w in chunks for m in LINK_RE.finditer(w.src_md) if m.group(2).startswith("http"))
        labels, i, self.labels, self.hinted = make_labels(n), 0, {}, []
        with self.batch_update():
            for w in chunks:
                md, urls, i = label_links(w.src_md, labels, i)
                if urls:
                    await w.update(md)
                    self.labels.update(urls)
                    self.hinted.append(w)
        self.head_widgets = None

    async def clear_hints(self) -> None:
        with self.batch_update():
            for w in self.hinted:
                if w.is_attached:
                    await w.update(w.src_md)
        self.hinted, self.labels, self.head_widgets = [], {}, None

    # ---------- imagens ----------
    @work(group="images")
    async def load_image(self, block: ImageBlock) -> None:
        img = self.img_cache.get(block.src)
        if img is None:
            async with self.img_sem:
                img = await fetch_image(block.src)
            self.img_cache[block.src] = img or False
        if not block.is_attached:
            return
        if not img or img.size[0] < 48 or img.size[1] < 48:  # ícones e falhas somem
            block.display = False
            return
        view = self.query_one("#view")
        cols = min(72, max(20, view.size.width - 10))
        text = await asyncio.to_thread(halfblock, img, cols)
        if block.alt:
            text.append("\n" + block.alt, style="italic #8b93a1")
        if block.is_attached:
            block.update(text)

    # ---------- sumário ----------
    def update_side(self) -> None:
        side = self.side
        page = self.current
        side.display = self.side_on and self.size.width >= 100 and not self.at_home
        if not page or not side.display:
            return
        n_links = sum(1 for m in LINK_RE.finditer(page.markdown) if m.group(2).startswith("http"))
        self.toc.update(
            sidebar(28, self.headings, self.cur_head, page.info, n_links, len(page.images), self.images_on))

    def _heads(self) -> list:
        if self.head_widgets is None:
            self.head_widgets = list(self.view.query("MarkdownH1, MarkdownH2, MarkdownH3"))
        return self.head_widgets

    def _y_in_view(self, widget) -> int:
        view, y, w = self.view, 0, widget
        while w is not None and w is not view:
            y += w.virtual_region.y
            w = w.parent
        return y

    async def track_section(self) -> None:
        if not self.view.is_attached or not hasattr(self, "items"):
            return
        self.follow_anchor()
        view = self.view
        if self.mounted < len(self.items) and view.max_scroll_y - view.scroll_y < view.size.height * 2:
            await self.mount_more(BATCH_ITEMS)
        heads = self._heads()
        if not heads:
            return
        top = self.view.scroll_y + 2
        idx = 0
        for i, w in enumerate(heads):
            if self._y_in_view(w) <= top:
                idx = i
            else:
                break
        if idx != self.cur_head:
            self.cur_head = idx
            self.update_side()

    async def action_goto(self, i: int) -> None:
        if not 0 <= i < len(self.headings):
            return
        await self.mount_until(self.head_item[i])
        heads = self._heads()
        if i < len(heads):
            target = heads[i]

            # imagens acima ainda podem chegar e empurrar o texto: segue a seção por alguns segundos
            self.anchor = [target, time.monotonic() + 4, None]
            self.follow_anchor()
            self.call_after_refresh(self.follow_anchor)
            self.set_timer(0.15, self.follow_anchor)
            self.cur_head = i
            self.update_side()

    def follow_anchor(self) -> None:
        if not self.anchor:
            return
        target, until, last_y = self.anchor
        view = self.view
        if time.monotonic() > until or not target.is_attached or (last_y is not None and round(view.scroll_y) != last_y):
            self.anchor = None  # expirou ou o usuário rolou
            return
        y = min(self._y_in_view(target), round(view.max_scroll_y))
        if round(view.scroll_y) != y:
            view.scroll_to(y=y, animate=False)
        self.anchor[2] = y

    async def action_section(self, step: int) -> None:
        if self.headings:
            await self.action_goto(max(0, min(len(self.headings) - 1, self.cur_head + step)))

    def action_toggle_side(self) -> None:
        self.side_on = not self.side_on
        self.update_side()

    async def action_toggle_images(self) -> None:
        self.images_on = not self.images_on
        if self.current:
            await self.render_page(self.current)
        self.notify("Imagens " + ("ligadas" if self.images_on else "desligadas"))

    def on_resize(self) -> None:
        try:
            self.update_side()
        except Exception:  # antes do layout existir
            pass

    # ---------- carregamento ----------
    def route(self, text: str, mode: str = "idle") -> None:
        text = text.strip()
        if not text:
            return
        if mode == "ask":
            if text.startswith("?"):
                self.load("deep", text.lstrip("? "))
            else:
                self.load("ask", text)
        else:
            kind, arg = classify(text)
            if arg:
                self.load(kind, arg)

    def start_spin(self, label: str) -> None:
        self.stop_spin()
        self.spin_label, self.spin_t0, self.spin_i = label, time.monotonic(), 0
        self.spin_timer = self.set_interval(0.1, self.tick)
        self.tick()
        self.refresh_keys()

    def tick(self) -> None:
        self.spin_i += 1
        dt = time.monotonic() - self.spin_t0
        text = Text.assemble((SPIN[self.spin_i % 10], "#e8b04f"), f" {self.spin_label}… {dt:.1f}s")
        self.query_one("#info", Static).update(text)
        self.home.set_loading(text)

    def stop_spin(self) -> None:
        if self.spin_timer:
            self.spin_timer.stop()
            self.spin_timer = None
            self.home.set_loading(None)
            self.refresh_keys()

    @work(exclusive=True, group="load")
    async def load(self, kind: str, arg: str, push: bool = True) -> None:
        label = {"open": f"abrindo {host(arg) or arg}", "jina": "abrindo via jina", "search": "buscando",
                 "ask": "perguntando ao Claude", "deep": "pesquisando a fundo"}[kind]
        self.start_spin(label)
        timer = self.spin_timer
        try:
            if kind == "open":
                page = await fetch_page(arg)
            elif kind == "jina":
                page = await fetch_jina(arg)
            elif kind == "search":
                page = await search(arg)
            else:
                page = await ask(arg, deep=(kind == "deep"))
        except Exception as e:  # rede, timeout, etc.
            page = Page("error", "erro", f"# Não deu certo\n\n`{type(e).__name__}`: {e}",
                        arg if kind in ("open", "jina") else "")
        finally:
            if self.spin_timer is timer:  # outro carregamento pode já ter tomado o lugar deste
                self.stop_spin()
        await self.show(page, push=push, kind=kind, arg=arg)

    # ---------- entrada ----------
    @on(Input.Submitted, "#cmd")
    def submitted(self, event: Input.Submitted) -> None:
        mode, text = self.mode, event.value
        if mode == "hint":
            return
        self.set_mode("idle")
        self.route(text, mode)

    @on(Input.Submitted, "#home-cmd")
    def home_submitted(self, event: Input.Submitted) -> None:
        self.route(event.value)

    @on(events.DescendantFocus)
    @on(events.DescendantBlur)
    def focus_moved(self) -> None:
        if self.at_home:
            self.call_after_refresh(self.refresh_keys)

    @on(Input.Changed, "#cmd")
    def changed(self, event: Input.Changed) -> None:
        if self.mode != "hint":
            return
        typed = event.value.strip().lower()
        if not typed:
            return
        if typed in self.labels:
            url = self.labels[typed]
            self.set_mode("idle")
            self.load("open", url)
        elif not any(lab.startswith(typed) for lab in self.labels):
            self.bell()
            event.input.value = ""

    @on(Markdown.LinkClicked)
    def link_clicked(self, event: Markdown.LinkClicked) -> None:
        if event.href.startswith(("http://", "https://")):
            if self.mode == "hint":
                self.set_mode("idle")
            self.load("open", event.href)

    # ---------- ações ----------
    def action_help(self) -> None:
        self.push_screen(HelpScreen())

    def action_ask(self) -> None:
        if self.at_home:
            self.home.edit("? ")
            return
        self.set_mode("ask")

    def action_open(self) -> None:
        if self.at_home:
            self.home.field.focus()
            return
        self.set_mode("open")

    async def action_hints(self) -> None:
        page = self.current
        if not page:
            return
        self.set_mode("hint")
        await self.show_hints()
        if not self.labels:
            self.notify("Nenhum link visível aqui.")
            self.set_mode("idle")

    async def action_cancel(self) -> None:
        if self.spin_timer:
            self.workers.cancel_group(self, "load")
            self.stop_spin()
            if self.at_home:  # o texto fica no campo para corrigir
                return
        if self.at_home:
            self.screen.set_focus(None)
            return
        was_hint = self.mode == "hint"
        self.set_mode("idle")
        if was_hint:
            await self.clear_hints()

    async def action_back(self) -> None:
        if self.pos > 0:
            self.pos -= 1
            await self.render_page(self.current)

    async def action_forward(self) -> None:
        if self.pos < len(self.history) - 1:
            self.pos += 1
            await self.render_page(self.current)

    async def action_scroll(self, where: str) -> None:
        self.anchor = None
        view = self.view
        if where == "end" and self.mounted < len(self.items):
            await self.mount_more(len(self.items))
            self.call_after_refresh(lambda: view.scroll_end(animate=False))
            return
        {"down": view.scroll_down, "up": view.scroll_up, "pagedown": view.scroll_page_down,
         "pageup": view.scroll_page_up, "home": view.scroll_home, "end": view.scroll_end}[where](animate=False)

    def action_reload(self) -> None:
        if 0 <= self.pos < len(self.history):
            _, kind, arg = self.history[self.pos]
            if kind and kind != "home":
                self.load(kind, arg, push=False)

    def action_jina(self) -> None:
        page = self.current
        if page and page.url:
            self.load("jina", page.url)

    def action_copy(self) -> None:
        page = self.current
        if page and page.url:
            subprocess.run(["pbcopy"], input=page.url.encode(), check=False)
            self.notify("URL copiada")


def main() -> None:
    args = sys.argv[1:]
    if args and args[0] in ("-h", "--help", "help"):
        print("glance: navegador de texto que entende perguntas\n")
        print("uso: glance [URL | \"? pergunta\" | \"?? pergunta\" | termos de busca]\n")
        for key, action in KEY_LIST:
            print(f"  {key:<12} {action}")
        return
    Glance(" ".join(args)).run()


if __name__ == "__main__":
    main()
