<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/logo-dark.svg">
    <img src="assets/logo/logo-light.svg" alt="glance" width="420">
  </picture>
</p>

<p align="center">Read the web and ask questions without leaving your terminal.</p>

glance is a text browser for the terminal. Give it a URL and it shows the readable part of the page. Give it a question and Claude answers with links to its sources, which you can open right there with the same keys.

```sh
glance docs.python.org/3/library/asyncio.html   # read a page
glance "? what does git rebase --onto do"       # ask a question
glance "?? uv vs poetry for a monorepo"         # research it in depth
glance python asyncio tutorial                  # search DuckDuckGo
```

## Install

You need Python 3.10+ and [uv](https://docs.astral.sh/uv/).

```sh
uv tool install git+https://github.com/bernbecht/glance
```

Reading pages works right away. Two features rely on other command-line tools:

| To use | Install |
| --- | --- |
| Questions (`?` and `??`) | [Claude Code](https://code.claude.com/docs), signed in |
| Search | [ddgr](https://github.com/jarun/ddgr): `brew install ddgr` |

## What you get

- **Pages without the clutter.** glance extracts the text, links, tables and images. It runs no JavaScript and keeps no cookies between pages.
- **Answers you can check.** `?` gives a short answer using Claude Haiku. `??` uses your default Claude Code model and takes longer to research. Both are asked to list their sources as links.
- **Links by letter.** Press `f`, type the letters next to a link, and it opens.
- **Images in the terminal.** They are drawn with colored half-blocks. Press `i` to hide them.
- **A table of contents.** It appears in windows at least 100 columns wide. Press `t` to toggle it, and `[` or `]` to jump between sections.
- **A face that reacts.** The one in the status bar changes when glance is reading, searching or thinking. `(⊙_⊙)`

## Keys

| Key | Action |
| --- | --- |
| `?` | Ask Claude, quick answer |
| `??` | Ask Claude, in-depth research |
| `o` | Open a URL or search |
| `f` | Follow a link by its letters |
| `H` `L` | Back, forward |
| `j` `k` | Scroll by line |
| `space` `b` | Scroll by page |
| `g` `G` | Top, bottom |
| `[` `]` | Previous, next section |
| `t` | Toggle the table of contents |
| `i` | Toggle images |
| `r` | Reload |
| `J` | Reopen through r.jina.ai |
| `y` | Copy the URL |
| `h` `F1` | Help |

## Good to know

- **Pages that need JavaScript** may come up empty. Press `J` to load them through [r.jina.ai](https://r.jina.ai), which sends the page's URL to that service.
- **Questions go to Claude** through your own Claude Code account and count toward its usage.
- **The interface is in Portuguese** for now. You can ask questions in any language.

## Development

```sh
git clone https://github.com/bernbecht/glance
cd glance
uv run glance
```

The app lives in `src/glance/`:

- `app.py`: interface, keys and navigation
- `home.py`: start screen
- `sources.py`: pages, search and questions
- `render.py`: images and table of contents
- `face.py`: the face
