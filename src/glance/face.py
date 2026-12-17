"""O rosto do glance: um kaomoji na barra de status que reage ao que o app está fazendo."""
from __future__ import annotations

# Quadros por estado; o primeiro é o rosto "parado". Alguns glifos (‿ ᵔ ᴗ ◔ ◕ ⊙ ω ╥) não existem em
# Menlo/SF Mono/Monaco: o terminal busca em outra fonte, o que funciona mas pode variar a largura.
FACES: dict[str, list[str]] = {
    "home": ["(•‿•)"] * 5 + ["(-‿-)", "(•‿•)", "(•‿•)", "( •‿•)", "( •‿•)", "(•‿•)"],
    "read": ["(•ω•)", "(•ω• )", "(•ω•)", "( •ω•)"],
    "search": ["(⊙_⊙)", "(⊙_⊙ )", "(⊙_⊙)", "( ⊙_⊙)"],
    "think": ["(◔_◔)", "(◕_◔)", "(◔_◕)", "(◔_◔)"],
    "answer": ["(ᵔᴗᵔ)"],
    "error": ["(╥_╥)"],
    "links": ["(•‿•)/", "(•‿•)~"],
}
SPEED = {"home": 4, "read": 7, "search": 4, "think": 3, "links": 5}  # décimos de segundo por quadro
COLOR = {"answer": "#74c7dc", "error": "#e06c75"}
DEFAULT_COLOR = "#e8b04f"


def frame(state: str, tick: int) -> str:
    """Quadro do rosto para o estado, com `tick` contando décimos de segundo."""
    frames = FACES.get(state, FACES["home"])
    return frames[(tick // SPEED.get(state, 4)) % len(frames)]


def color(state: str) -> str:
    return COLOR.get(state, DEFAULT_COLOR)
