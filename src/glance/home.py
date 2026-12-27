"""A tela inicial: o mascote, um campo já com foco e exemplos do que dá para digitar."""
from __future__ import annotations

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Input, Static

from . import face
from .sources import classify

EXAMPLES = ["docs.python.org", "python asyncio tutorial", "? o que faz git rebase --onto"]
EMPTY_HINT = "digite um endereço, uma busca ou ? e uma pergunta"
FULL_HEIGHT = 8  # linhas para caber tudo; abaixo disso os exemplos somem
FACE_HEIGHT = 4  # abaixo disso sobra só o campo e a prévia


def preview(text: str) -> str:
    """O que o Enter vai fazer com o texto digitado."""
    if not text.strip():
        return EMPTY_HINT
    kind, arg = classify(text)
    if not arg:
        return "escreva a pergunta depois do ?"
    return "Enter: " + {"open": f"abrir {arg}", "search": "buscar no DuckDuckGo",
                        "ask": "perguntar ao Claude", "deep": "pesquisar a fundo com o Claude"}[kind]


class Home(Vertical):
    BINDINGS = [
        Binding("down", "example(1)", show=False),
        Binding("up", "example(-1)", show=False),
    ]
    DEFAULT_CSS = """
    Home { align: center middle; background: #101216; }
    Home #home-box { width: 60; max-width: 100%; height: auto; padding: 0 1; }
    Home #home-face { width: 100%; text-align: center; margin: 0 0 1 0; }
    Home #home-field { height: 1; background: #181b21; }
    Home #home-prompt { width: 2; color: #e8b04f; text-style: bold; }
    Home #home-cmd, Home #home-cmd:focus { width: 1fr; height: 1; border: none; padding: 0;
                                           background: #181b21; color: #d8d4cc; }
    Home #home-preview { height: 1; padding: 0 0 0 2; color: #8b93a1; }
    Home #home-examples { height: auto; margin: 1 0 0 0; }
    """

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.selected = -1  # -1: o texto é da pessoa, não de um exemplo
        self.draft = ""
        self.loading_text: Text | None = None

    def compose(self) -> ComposeResult:
        with Vertical(id="home-box"):
            yield Static("", id="home-face")
            with Horizontal(id="home-field"):
                yield Static("›", id="home-prompt")
                yield Input(id="home-cmd", select_on_focus=False)
            yield Static("", id="home-preview")
            yield Static("", id="home-examples")

    def on_mount(self) -> None:
        self.refresh_text()

    @property
    def field(self) -> Input:
        return self.query_one("#home-cmd", Input)

    def edit(self, text: str) -> None:
        """Põe o texto no campo, com o cursor no fim, e dá foco a ele."""
        self.field.value = text
        self.field.cursor_position = len(text)
        self.field.focus()

    def reset(self) -> None:
        self.selected, self.draft = -1, ""
        self.edit("")
        self.refresh_text()

    def set_face(self, text: str, color: str) -> None:
        line = Text(text, style=color)
        line.append(" glance", style=f"bold {face.DEFAULT_COLOR}")
        self.query_one("#home-face", Static).update(line)

    def set_loading(self, text: Text | None) -> None:
        """Enquanto algo carrega, o aviso ocupa o lugar da prévia."""
        self.loading_text = text
        self.refresh_text()

    def refresh_text(self) -> None:
        shown = self.loading_text or Text(preview(self.field.value), no_wrap=True, overflow="ellipsis")
        self.query_one("#home-preview", Static).update(shown)
        lines = Text(no_wrap=True, overflow="ellipsis")
        for i, example in enumerate(EXAMPLES):
            current = i == self.selected
            lines.append(("● " if current else "  ") + example, style="#e8b04f" if current else "#8b93a1")
            if i < len(EXAMPLES) - 1:
                lines.append("\n")
        self.query_one("#home-examples", Static).update(lines)

    def action_example(self, step: int) -> None:
        if self.selected < 0:
            self.draft = self.field.value
        self.selected = max(-1, min(len(EXAMPLES) - 1, self.selected + step))
        self.edit(self.draft if self.selected < 0 else EXAMPLES[self.selected])
        self.refresh_text()

    @on(Input.Changed, "#home-cmd")
    def changed(self) -> None:
        if self.selected >= 0 and self.field.value != EXAMPLES[self.selected]:
            self.selected = -1
        self.refresh_text()

    def on_resize(self) -> None:
        self.query_one("#home-examples").display = self.size.height >= FULL_HEIGHT
        self.query_one("#home-face").display = self.size.height >= FACE_HEIGHT
