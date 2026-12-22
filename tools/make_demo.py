#!/usr/bin/env python3
"""Draw docs/demo.svg from the real output that tests/e2e/readme_demo.sh wrote.

  make_demo.py FOLDER      (the folder with before.txt, doctor.txt and after.txt)

Every line in the terminal parts must exist in these files, otherwise the tool stops.
"""
import difflib
import os
import sys
import textwrap
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WIDTH, LEFT, COLUMNS = 980, 292, 82
INK, DARK, PALE, WHITE, MARIGOLD, MUTED = "#10343a", "#0d2a2f", "#e4efec", "#ffffff", "#f7a928", "#55767a"
TERMINAL = {"$": "#f7a928", "ERROR": "#ff9d8a", "FAILED": "#ff9d8a", "FAIL": "#ff9d8a", "NO": "#ff9d8a", "PASS": "#7fe0a8", "ok": "#7fe0a8", "+": "#7fe0a8", "-": "#ff9d8a"}
SANS = "ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'DejaVu Sans Mono', 'Liberation Mono', monospace"


def recorded(folder, name, *starts):
    """The lines of a recorded file that start with these words, in this order."""
    with open(os.path.join(folder, name), encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    result = []
    for start in starts:
        found = [line for line in lines if line.strip().startswith(start)]
        if not found:
            sys.exit(f"{name} has no line that starts with {start!r}, run readme_demo.sh again")
        result.append(found[0])
    return result


def color(line):
    if "NO ANSWER" in line:
        return TERMINAL["NO"]
    return TERMINAL.get(line.split(" ")[0], "#d5e6e3")


def source(name):
    with open(os.path.join(ROOT, "tests", "bots", "weather", name), encoding="utf-8") as fh:
        return fh.read().splitlines()


def wrap(line):
    if len(line) <= COLUMNS:
        return [line]
    if line.startswith("$"):
        cut = line.rindex(" -- ")
        return [line[:cut] + " \\", "    " + line[cut + 1:]]
    indent = " " * (len(line) - len(line.lstrip()) + 5)
    return textwrap.wrap(line, COLUMNS, subsequent_indent=indent, drop_whitespace=True)


def terminal(y, lines):
    out = []
    for line in lines:
        bold = ' font-weight="700"' if line.strip().startswith(("$", "PASS", "FAIL", "API error", "your code")) else ""
        for part in wrap(line) if line else [""]:
            if part:
                out.append(f'<text x="{LEFT + 22}" y="{y}" fill="{color(line)}"{bold} xml:space="preserve">{escape(part)}</text>')
            y += 19 if part else 10
    return out, y


def chat(y, title, answer, bad):
    text = "#b3261e" if bad else INK
    bubble = "" if bad else f'<rect x="58" y="{y + 72}" width="206" height="38" rx="10" fill="{WHITE}"/>'
    return f'''<text x="20" y="{y}" font-size="13" fill="{MUTED}">{title}</text>
<circle cx="36" cy="{y + 33}" r="13" fill="#2b8a83"/><text x="36" y="{y + 38}" font-size="14" font-weight="700" fill="{WHITE}" text-anchor="middle">A</text>
<text x="58" y="{y + 38}" font-size="14.5" fill="{INK}"><tspan font-weight="700">Ada</tspan> used <tspan font-weight="700" fill="#0b6b66">/weather</tspan></text>
<svg x="22" y="{y + 64}" width="28" height="28" viewBox="0 0 64 64"><path d="M14 5h36a9 9 0 0 1 9 9v25a9 9 0 0 1-9 9H30L16 60V48h-2a9 9 0 0 1-9-9V14a9 9 0 0 1 9-9z" fill="{MARIGOLD}"/><path d="M36 14 26 39" stroke="{INK}" stroke-width="7" stroke-linecap="round"/></svg>
<text x="58" y="{y + 63}" font-size="13" font-weight="700" fill="{INK}">Weather Bot</text>
{bubble}<text x="{58 if bad else 70}" y="{y + (83 if bad else 96)}" font-size="{13.5 if bad else 15}" fill="{text}">{escape(answer)}</text>'''


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    folder = sys.argv[1]
    run = "$ fake_discord.py run --do \"/weather city:Oslo\""
    first = [run + " -- node bot.js", *recorded(folder, "before.txt", "online", "Ada", "bot", "ERROR", "FAILED"), "",
             "$ error_doctor.py bot.log", *recorded(folder, "doctor.txt", "API error 10062", "your code", "Fix: Defer first")]
    second = [line for line in difflib.ndiff(source("before.js"), source("after.js")) if line[0] in "+-" and "//" not in line] + ["",
              run + " --do 'expect \"light rain\"' -- node bot.js"]
    second += [*recorded(folder, "after.txt", "Ada", "bot       defers", "bot       answers", "ok", "PASS")]
    answer = recorded(folder, "after.txt", "bot       answers")[0].split('"')[1]
    top, y1 = terminal(62, first)
    split = y1 + 4
    bottom, y2 = terminal(split + 62, second)
    height = y2 + 2
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img" aria-labelledby="t d">
<title id="t">Testing a Discord bot without a token</title>
<desc id="d">Before: the user sees that the application did not respond, the fake Discord reports error 10062 and the error doctor names bot.js line 15 and the fix, defer first. After the fix the same test passes and the user sees the weather report.</desc>
<defs><clipPath id="c"><rect width="{WIDTH}" height="{height}" rx="14"/></clipPath></defs>
<g clip-path="url(#c)">
<rect width="{WIDTH}" height="{height}" fill="{DARK}"/><rect width="{LEFT}" height="{height}" fill="{PALE}"/>
<rect y="{split}" width="{LEFT}" height="2" fill="{INK}" opacity=".18"/><rect x="{LEFT}" y="{split}" width="{WIDTH - LEFT}" height="2" fill="#2a5158"/>
<g font-family="{SANS}">
{chat(36, "What the user sees", "The application did not respond", True)}
{chat(split + 36, "After the fix", answer, False)}
<text x="{LEFT + 22}" y="36" font-size="13" fill="#8fb3b0">What your agent sees, without a token</text>
<text x="{LEFT + 22}" y="{split + 36}" font-size="13" fill="#8fb3b0">The fix, and the same test again</text>
</g>
<g font-family="{MONO}" font-size="13">
{chr(10).join(top + bottom)}
</g></g></svg>
'''
    with open(os.path.join(ROOT, "docs", "demo.svg"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(svg)
    print(f"docs/demo.svg, {WIDTH} x {height}")


if __name__ == "__main__":
    main()
