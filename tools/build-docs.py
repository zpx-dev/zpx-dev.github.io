#!/usr/bin/env python3
"""Build docs/index.html from the zpx README.

    python3 tools/build-docs.py PATH/TO/zpx/README.md [docs/index.html]

The README is rendered from its first "## " heading on (the banner, badges
and table of contents above it are left out) into tools/docs-template.html.
Each "## " heading opens a <section> listed in the sidebar. Ids follow
GitHub's anchors (lower case, punctuation and emoji dropped, spaces to "-"),
so the README's own links such as #-performance and #tcp-routers keep
working. Links to other files of the repository point at GitHub.

Needs markdown-it-py.
"""
import html
import re
import sys
from pathlib import Path

from markdown_it import MarkdownIt

REPO_BLOB = "https://github.com/zpx-dev/zpx/blob/main/"
HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "docs-template.html"


def slugify(text, seen):
    """GitHub's heading anchor for text, made unique with -1, -2, ..."""
    s = re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")
    if s in seen:
        seen[s] += 1
        s = f"{s}-{seen[s]}"
    else:
        seen[s] = 0
    return s


def nav_label(text):
    """Heading text without the leading emoji."""
    return re.sub(r"^[^\w]+", "", text).strip()


def esc(s):
    return html.escape(s, quote=False)


def split_comment(line):
    """(code, comment) split at the first # outside a string."""
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == "\\":
                continue
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#":
            return line[:i], line[i:]
    return line, ""


def toml_value(v):
    """Strings as .s, true/false and numbers as .v, the rest plain."""
    out = []
    for tok in re.split(r"(\"(?:[^\"\\]|\\.)*\"|'[^']*')", v):
        if not tok:
            continue
        if tok[0] in "\"'":
            out.append(f'<span class="s">{esc(tok)}</span>')
        else:
            out.append(re.sub(r"\b(true|false|-?\d[\d_.]*)\b",
                              r'<span class="v">\1</span>', esc(tok)))
    return "".join(out)


def highlight_toml(code):
    lines = []
    for line in code.split("\n"):
        body, comment = split_comment(line)
        stripped = body.strip()
        if stripped.startswith("["):
            out = f'<span class="h">{esc(body)}</span>'
        elif "=" in body:
            key, value = body.split("=", 1)
            out = f'<span class="k">{esc(key.rstrip())}</span>{esc(key[len(key.rstrip()):])}={toml_value(value)}'
        else:
            out = toml_value(body)
        if comment:
            out += f'<span class="c">{esc(comment)}</span>'
        lines.append(out)
    return "\n".join(lines)


def render_fence(self, tokens, idx, options, env):
    tok = tokens[idx]
    lang = tok.info.strip().split()[0] if tok.info.strip() else ""
    code = tok.content.rstrip("\n")
    if lang == "mermaid":
        return f'<pre class="mermaid">\n{esc(code)}\n</pre>\n'
    if lang == "toml":
        return f"<pre><code>{highlight_toml(code)}</code></pre>\n"
    return f"<pre><code>{esc(code)}</code></pre>\n"


ALERT = re.compile(r"<blockquote>\s*<p>\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*")


def alerts(body):
    def repl(m):
        kind = m.group(1).lower()
        return f'<blockquote class="{kind}">\n<p class="alert-title">{kind.capitalize()}</p>\n<p>'
    return ALERT.sub(repl, body)


def relative_links(body):
    def repl(m):
        attr, url = m.group(1), m.group(2)
        if url.startswith("#"):
            # GitHub keeps an emoji's variation selector (U+FE0F) in some anchors; the ids here drop it.
            return f'{attr}="{url.replace("%EF%B8%8F", "")}"'
        if re.match(r"^(https?:|mailto:)", url):
            return m.group(0)
        return f'{attr}="{REPO_BLOB}{url}"'
    return re.sub(r'(href|src)="([^"]*)"', repl, body)


def sections(body):
    """Ids on h2/h3/h4, a <section> per h2, and the sidebar entries."""
    seen, nav, parts = {}, [], []
    pos, open_section = 0, False
    for m in re.finditer(r"<(h[234])>(.*?)</\1>", body, re.S):
        tag, inner = m.group(1), m.group(2)
        text = html.unescape(re.sub(r"<[^>]+>", "", inner))
        slug = slugify(text, seen)
        parts.append(body[pos:m.start()])
        if tag == "h2":
            if open_section:
                parts.append("</section>\n\n")
            parts.append(f'<section id="{slug}">\n<h2>{inner}</h2>')
            open_section = True
            nav.append(f'    <li><a href="#{slug}">{esc(nav_label(text))}</a></li>')
        else:
            parts.append(f'<{tag} id="{slug}">{inner}</{tag}>')
        pos = m.end()
    parts.append(body[pos:])
    if open_section:
        parts.append("</section>\n")
    return "".join(parts), "\n".join(nav)


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    readme = Path(sys.argv[1]).read_text()
    out = Path(sys.argv[2] if len(sys.argv) == 3 else HERE.parent / "docs" / "index.html")

    zig = re.search(r"badge/zig-([0-9][0-9.]*[0-9])-", readme)
    start = re.search(r"^## ", readme, re.M)
    if not start:
        sys.exit("no '## ' heading in the README")
    md = readme[start.start():]

    parser = MarkdownIt("commonmark", {"html": True}).enable("table").enable("strikethrough")
    parser.add_render_rule("fence", render_fence)
    body = parser.render(md)
    body = alerts(relative_links(body))
    body, nav = sections(body)

    page = TEMPLATE.read_text()
    page = page.replace("{{NAV}}", nav).replace("{{CONTENT}}", body)
    page = page.replace("{{ZIG}}", zig.group(1) if zig else "")
    out.write_text(page)
    print(f"wrote {out}: {nav.count('<li>')} sections")


if __name__ == "__main__":
    main()
