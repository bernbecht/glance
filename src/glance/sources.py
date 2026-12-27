"""De onde vem o conteúdo: páginas (httpx + trafilatura), busca (ddgr) e perguntas (claude)."""
from __future__ import annotations

import asyncio
import json
import re
import shutil
import tempfile
import time
import io
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

import httpx
import trafilatura

UA = "Mozilla/5.0 (compatible; glance/0.1; navegador de texto para terminal)"
LINK_RE = re.compile(r"(?<!!)\[([^\]\n]+)\]\(([^)\s]+)\)")
IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]*)[^)]*\)")
IMG_LINKED_RE = re.compile(r"\[!\[([^\]]*)\]\(([^)\s]*)[^)]*\)\]\([^)]*\)")
IMG_MARK_RE = re.compile(r"^<<IMG (\d+)>>$", re.M)
MAX_IMAGES = 20
MAX_IMAGE_BYTES = 6_000_000


@dataclass
class Page:
    kind: str          # read | answer | search | home | error
    title: str
    markdown: str
    url: str = ""
    info: str = ""
    images: list[tuple[str, str]] = field(default_factory=list)  # (src, legenda)


def looks_like_url(s: str) -> bool:
    s = s.strip()
    return " " not in s and bool(re.match(r"^(https?://)?[\w-]+(\.[\w-]+)+(:\d+)?(/\S*)?$", s))


def classify(text: str) -> tuple[str, str]:
    """Decide o que fazer com o que a pessoa digitou: (deep | ask | open | search, argumento)."""
    text = text.strip()
    if text.startswith("??"):
        return "deep", text[2:].strip()
    if text.startswith("?"):
        return "ask", text[1:].strip()
    return ("open" if looks_like_url(text) else "search"), text


def normalize_url(s: str) -> str:
    s = s.strip()
    return s if re.match(r"^[a-z]+://", s) else "https://" + s


def host(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.")


def _absolutize(md: str, base: str) -> str:
    return LINK_RE.sub(lambda m: f"[{m.group(1)}]({urljoin(base, m.group(2))})", md)


def _img_text(alt: str) -> str:
    alt = alt.strip()
    return f"`[imagem: {alt}]`" if alt else ""


def _extract_images(md: str, base: str) -> tuple[str, list[tuple[str, str]]]:
    """Troca cada imagem fora de tabela por um marcador <<IMG n>>; em tabelas, vira texto."""
    images: list[tuple[str, str]] = []

    def rep(m: re.Match) -> str:
        alt, src = m.group(1).strip(), urljoin(base, m.group(2))
        if not src.startswith(("http://", "https://")) or len(images) >= MAX_IMAGES:
            return _img_text(alt)
        if images and images[-1][0] == src:
            return ""
        images.append((src, alt))
        return f"\n\n<<IMG {len(images) - 1}>>\n\n"

    lines = []
    for line in md.split("\n"):
        if line.lstrip().startswith("|"):
            line = IMG_LINKED_RE.sub(lambda m: _img_text(m.group(1)), line)
            line = IMG_RE.sub(lambda m: _img_text(m.group(1)), line)
        else:
            line = IMG_LINKED_RE.sub(rep, line)
            line = IMG_RE.sub(rep, line)
        lines.append(line)
    return "\n".join(lines), images


EDIT_RE = re.compile(
    r"\\\[\s*\[(?:editar|editar código|edit|edit source)\]\([^)]*\)\s*\|?\s*"
    r"(?:\[(?:editar código|edit source)\]\([^)]*\))?\s*\\\]", re.I)


def _clean(md: str) -> str:
    md = EDIT_RE.sub("", md)                     # "[editar | editar código]" da Wikipédia
    md = re.sub(r"\(\n\n(?=\S)", "(", md)        # legenda quebrada logo após "("
    return re.sub(r"\n{3,}", "\n\n", md).strip()


async def fetch_image(src: str):
    """Baixa e decodifica uma imagem com Pillow. Devolve None se não der."""
    from PIL import Image
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers={"User-Agent": UA}) as client:
            r = await client.get(src)
        if r.status_code != 200 or len(r.content) > MAX_IMAGE_BYTES:
            return None

        def decode():
            img = Image.open(io.BytesIO(r.content))
            img.seek(0)
            img = img.convert("RGBA")
            bg = Image.new("RGBA", img.size, (16, 18, 22, 255))
            return Image.alpha_composite(bg, img).convert("RGB")
        return await asyncio.to_thread(decode)
    except Exception:
        return None


def _read_info(md: str) -> str:
    words = len(md.split())
    return f"{words} palavras · ~{max(1, round(words / 220))} min"


async def fetch_page(url: str) -> Page:
    url = normalize_url(url)
    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=20,
        headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"},
    ) as client:  # cliente novo a cada página: nenhum cookie sobrevive
        r = await client.get(url)
    final = str(r.url)
    ctype = r.headers.get("content-type", "")
    if "html" not in ctype and "xml" not in ctype:
        if ctype.startswith("text/") or "json" in ctype:
            return Page("read", host(final), f"```\n{r.text[:20000]}\n```", final, ctype)
        return Page("error", host(final), f"# {host(final)}\n\nConteúdo `{ctype}` não é texto.", final)
    html = r.text
    md = await asyncio.to_thread(
        trafilatura.extract, html, url=final, output_format="markdown",
        include_links=True, include_tables=True, include_images=True,
        include_comments=False, favor_recall=True,
    )
    meta = await asyncio.to_thread(trafilatura.extract_metadata, html)
    title = (meta.title if meta and meta.title else None) or host(final)
    if not md:
        return Page(
            "read", title,
            f"# {title}\n\n*Não consegui extrair texto desta página. Ela provavelmente depende de JavaScript.*\n\n"
            "Aperte **J** para tentar via r.jina.ai (a URL passa por esse serviço).",
            final, "sem texto",
        )
    md, images = _extract_images(_absolutize(md, final), final)
    md = _clean(md)
    first = md.split("\n", 1)[0]
    heading = first.lstrip("# ").strip().lower()
    # o trafilatura às vezes já traz o título; evita repetir (ex.: "Joy-Con" vs "Joy-Con – Wikipédia")
    if not (first.startswith("#") and (heading == title.lower() or title.lower().startswith(heading))):
        md = f"# {title}\n\n{md}"
    return Page("read", title, md, final, _read_info(md), images)


async def fetch_jina(url: str) -> Page:
    async with httpx.AsyncClient(timeout=40, follow_redirects=True) as client:
        r = await client.get("https://r.jina.ai/" + url, headers={"X-Return-Format": "markdown"})
    text = r.text
    title = host(url)
    m = re.search(r"^Title:\s*(.+)$", text, re.M)
    if m:
        title = m.group(1).strip()
    if "Markdown Content:" in text:
        text = text.split("Markdown Content:", 1)[1]
    md, images = _extract_images(_absolutize(text, url), url)
    md = _clean(md)
    return Page("read", title, f"# {title}\n\n{md}", url, _read_info(md) + " · via jina", images)


async def search(query: str) -> Page:
    if not shutil.which("ddgr"):
        return Page("error", "busca", "# Busca\n\n`ddgr` não está instalado: `brew install ddgr`.")
    proc = await asyncio.create_subprocess_exec(
        "ddgr", "--json", "-n", "12", query,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, stdin=asyncio.subprocess.DEVNULL,
    )
    out, err = await proc.communicate()
    try:
        results = json.loads(out or b"[]")
    except json.JSONDecodeError:
        return Page("error", "busca", f"# Busca\n\nFalhou:\n\n```\n{(err or out).decode()[:2000]}\n```")
    lines = [f"# Busca: {query}", ""]
    for i, res in enumerate(results, 1):
        lines.append(f"{i}. **[{res.get('title', '').strip()}]({res.get('url', '')})**  ")
        lines.append(f"   `{host(res.get('url', ''))}` {res.get('abstract', '').strip()}")
        lines.append("")
    if not results:
        lines.append("*Nenhum resultado.*")
    return Page("search", f"busca: {query}", "\n".join(lines), "", f"{len(results)} resultados · DuckDuckGo")


SYSTEM = (
    "Sua saída aparece num navegador de terminal que renderiza markdown. "
    "NÃO use o bloco Status do CLAUDE.md. Vá direto à resposta. "
    "Cite as fontes como links markdown [título](url) numa lista 'Fontes' no fim."
)
FAST = " Responda em 1-4 frases. Faça no máximo uma busca; só abra páginas se a busca não bastar."


async def ask(question: str, deep: bool = False) -> Page:
    args = ["claude", "-p", "--strict-mcp-config", "--allowedTools", "WebSearch,WebFetch",
            "--output-format", "json"]
    effort = "padrão"
    if not deep:
        args += ["--model", "haiku", "--effort", "low"]
        effort = "low"
    args += ["--append-system-prompt", SYSTEM + ("" if deep else FAST), "--", question]
    t0 = time.monotonic()
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        stdin=asyncio.subprocess.DEVNULL, cwd=tempfile.gettempdir(),
    )
    out, err = await proc.communicate()
    dt = time.monotonic() - t0
    try:
        data = json.loads(out)
        result = data["result"]
    except (json.JSONDecodeError, KeyError, TypeError):
        msg = (err or out or b"sem resposta").decode()[:3000]
        return Page("error", "pergunta", f"# Erro ao perguntar\n\n```\n{msg}\n```")
    usage = data.get("modelUsage") or {}
    models = sorted(usage.items(), key=lambda kv: -(kv[1].get("costUSD") or 0))
    model = models[0][0].removeprefix("claude-") if models else "?"
    searches = sum(v.get("webSearchRequests") or 0 for v in usage.values())
    info = f"{dt:.1f}s · {model} · effort {effort} · {searches} busca(s)"
    md = f"# {question}\n\n{result}"
    return Page("answer", question, md, "", info)
