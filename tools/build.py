"""Builds every SVG asset in the Lakshya Jadon GitHub profile README.

Each SVG is self-contained: Geist, GeistMono, and Oxanium fonts are subsetted
and embedded as base64 WOFF, icons are inlined from tools/icons.json, and live
GitHub metrics use GraphQL or verifiable public REST data. Run: python tools/build.py
"""
import base64
import io
import json
import logging
import os
import urllib.request
from datetime import datetime, timezone
from html import escape

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

logging.getLogger("fontTools").setLevel(logging.ERROR)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
OUT = os.path.join(ROOT, "assets")

USERNAME = os.environ.get("GITHUB_USERNAME", "LakshyaJadon")
TOKEN = os.environ.get("GH_STATS_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""

with open(os.path.join(TOOLS, "icons.json"), "r", encoding="utf-8") as fh:
    ICONS = json.load(fh)

# Agency palette (warm obsidian + electric orange + cream + indigo + violet)
ORANGE = "#ff6a00"
INK = "#0b0c10"
CREAM = "#f7f0dc"
INDIGO = "#2a1b72"
INDIGO_DEEP = "#1e1670"
PINK = "#f472b6"
VIOLET = "#a855f7"
CYAN = "#22d3ee"
GREEN = "#25d366"
BLUE = "#3b82f6"
EMERALD = "#4ade80"

THEMES = {
    "dark": dict(
        bg="#0e0f14",
        card="#13141b",
        card2="#181a23",
        art="#0e0f15",
        line="rgba(255,255,255,0.09)",
        lineHex="#252734",
        text="#f7f0dc",
        muted="#9aa0ad",
        dim="#6b7280",
        chip="#1d1f2a",
        chiptext="#d9dbe2",
        tile="#1b1d27",
        track="#20222f",
    ),
    "light": dict(
        bg="#fbf8f1",
        card="#ffffff",
        card2="#f6f1e4",
        art="#12131a",
        line="rgba(11,12,16,0.10)",
        lineHex="#e5dfd0",
        text="#0b0c10",
        muted="#5d6270",
        dim="#8a8f9e",
        chip="#f2ecdd",
        chiptext="#2a2d36",
        tile="#f4efe3",
        track="#ede7d6",
    ),
}

# ---------------------------------------------------------------- fonts

FONT_SRC = {
    "geist": os.path.join(TOOLS, "fonts", "Geist.ttf"),
    "mono": os.path.join(TOOLS, "fonts", "GeistMono.ttf"),
    "oxanium": os.path.join(TOOLS, "fonts", "Oxanium.ttf"),
}
_static = {}


def static_font(key, weight):
    k = (key, weight)
    if k not in _static:
        f = TTFont(FONT_SRC[key])
        _static[k] = instancer.instantiateVariableFont(f, {"wght": weight})
    return _static[k]


def text_width(s, key, weight, size, spacing=0.0):
    f = static_font(key, weight)
    cmap = f.getBestCmap()
    hmtx = f["hmtx"]
    upm = f["head"].unitsPerEm
    w = 0
    for ch in s:
        g = cmap.get(ord(ch))
        w += hmtx[g][0] if g else upm * 0.5
    return w * size / upm + spacing * max(0, len(s) - 1)


def font_face(key, weight, family, chars):
    f = static_font(key, weight)
    buf = io.BytesIO()
    f.save(buf)
    buf.seek(0)
    sub = TTFont(buf)
    opts = subset.Options()
    opts.flavor = "woff"
    opts.layout_features = ["kern", "liga"]
    s = subset.Subsetter(opts)
    s.populate(text="".join(sorted(set(chars))) + " ")
    s.subset(sub)
    out = io.BytesIO()
    sub.flavor = "woff"
    sub.save(out)
    b64 = base64.b64encode(out.getvalue()).decode()
    return f"@font-face{{font-family:'{family}';src:url(data:font/woff;base64,{b64}) format('woff');}}"


FAMILIES = {
    "G4": ("geist", 400),
    "G5": ("geist", 500),
    "G6": ("geist", 600),
    "G8": ("geist", 800),
    "M5": ("mono", 500),
    "X7": ("oxanium", 700),
}


class Svg:
    """Collects text per font family so only the used glyphs get embedded."""

    def __init__(self, w, h, label=""):
        self.w, self.h = w, h
        self.label = label
        self.parts = []
        self.defs = []
        self.css = []
        self.used = {}

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, fam, size, fill, anchor="start", spacing=0, extra="", cls=""):
        self.used.setdefault(fam, set()).update(s)
        ls = f' letter-spacing="{spacing}"' if spacing else ""
        c = f' class="{cls}"' if cls else ""
        ex = f" {extra}" if extra else ""
        self.add(
            f'<text x="{x}" y="{y}" font-family="{fam}" font-size="{size}" '
            f'fill="{fill}" text-anchor="{anchor}"{ls}{c}{ex}>{escape(s)}</text>'
        )

    def register_chars(self, fam, s):
        self.used.setdefault(fam, set()).update(s)

    def render(self):
        faces = "".join(font_face(*FAMILIES[f], f, chars) for f, chars in self.used.items())
        aria = f' role="img" aria-label="{escape(self.label)}"' if self.label else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
            f'viewBox="0 0 {self.w} {self.h}"{aria}>'
            f'<defs><style>{faces}{"".join(self.css)}</style>{"".join(self.defs)}</defs>'
            f'{"".join(self.parts)}</svg>'
        )


def save(svg, *path):
    p = os.path.join(OUT, *path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    data = svg.render() if isinstance(svg, Svg) else svg
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(data)
    return len(data)


def icon(name, x, y, size, fill):
    d = ICONS[name]
    s = size / 24
    return f'<path transform="translate({x} {y}) scale({s:.4f})" d="{d}" fill="{fill}"/>'


def wrap(s, key, weight, size, maxw):
    words, lines, cur = s.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if text_width(t, key, weight, size) > maxw and cur:
            lines.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines


def card_frame(s, t, w, h, r=24):
    s.defs.append(f'<clipPath id="cf"><rect width="{w}" height="{h}" rx="{r}"/></clipPath>')
    s.add(f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="{r}" fill="{t["card"]}" stroke="{t["line"]}"/>')


def chip_row(s, t, x, y, items, size=13):
    for it in items:
        w = round(text_width(it, "mono", 500, size) + 22)
        s.add(f'<rect x="{x}" y="{y}" width="{w}" height="28" rx="14" fill="{t["chip"]}"/>')
        s.text(x + 11, y + 19, it, "M5", size, t["chiptext"])
        x += w + 8
    return x


# ---------------------------------------------------------------- hero (shared)

def hero():
    W, H = 1280, 560
    s = Svg(W, H, "Lakshya Jadon: BCA '27 student building full-stack web apps, DSA solutions and software systems.")
    s.defs.append(f'''
<clipPath id="frame"><rect width="{W}" height="{H}" rx="28"/></clipPath>
<radialGradient id="gIndigo" cx="0.22" cy="0.05" r="0.75">
  <stop offset="0" stop-color="#3b22b8" stop-opacity="0.95"/>
  <stop offset="0.45" stop-color="{INDIGO_DEEP}" stop-opacity="0.55"/>
  <stop offset="1" stop-color="{INK}" stop-opacity="0"/>
</radialGradient>
<radialGradient id="gOrange" cx="0.65" cy="1.05" r="0.58">
  <stop offset="0" stop-color="{ORANGE}" stop-opacity="0.78"/>
  <stop offset="0.5" stop-color="#b8430a" stop-opacity="0.25"/>
  <stop offset="1" stop-color="{INK}" stop-opacity="0"/>
</radialGradient>
<radialGradient id="gHalo" cx="0.5" cy="0.5" r="0.5">
  <stop offset="0" stop-color="{ORANGE}" stop-opacity="0.48"/>
  <stop offset="0.65" stop-color="{VIOLET}" stop-opacity="0.16"/>
  <stop offset="1" stop-color="{ORANGE}" stop-opacity="0"/>
</radialGradient>
<linearGradient id="gName" x1="0" x2="1">
  <stop offset="0" stop-color="{ORANGE}"/>
  <stop offset="0.55" stop-color="{PINK}"/>
  <stop offset="1" stop-color="{VIOLET}"/>
</linearGradient>
<linearGradient id="gBadge" x1="0" y1="0" x2="1" y2="1">
  <stop offset="0" stop-color="{ORANGE}"/>
  <stop offset="1" stop-color="{VIOLET}"/>
</linearGradient>
<pattern id="grid" width="48" height="48" patternUnits="userSpaceOnUse">
  <path d="M48 0H0V48" fill="none" stroke="#ffffff" stroke-opacity="0.045"/>
</pattern>''')
    s.css.append('''
.up{animation:up .7s cubic-bezier(.2,.7,.2,1) both}
@keyframes up{from{transform:translateY(10px)}to{transform:none}}
.float{animation:float 6s ease-in-out infinite}
@keyframes float{0%,100%{transform:translateY(0)}50%{transform:translateY(-9px)}}
.pulse{animation:pulse 2s ease-out infinite;transform-origin:center;transform-box:fill-box}
@keyframes pulse{0%{opacity:.85;transform:scale(1)}100%{opacity:0;transform:scale(2.7)}}
.blink{animation:blink 1s steps(1) infinite}
@keyframes blink{50%{opacity:0}}
.spin{animation:spin 42s linear infinite;transform-origin:1010px 300px}
@keyframes spin{to{transform:rotate(360deg)}}
''')
    s.add('<g clip-path="url(#frame)">')
    s.add(f'<rect width="{W}" height="{H}" fill="{INK}"/>')
    s.add(f'<rect width="{W}" height="{H}" fill="url(#grid)"/>')
    s.add(f'<rect width="{W}" height="{H}" fill="url(#gIndigo)"/>')
    s.add(f'<rect width="{W}" height="{H}" fill="url(#gOrange)"/>')

    # Right-side layered developer workspace visual + glowing halo
    s.add('<circle cx="1010" cy="300" r="245" fill="url(#gHalo)"/>')
    s.add(f'<circle class="spin" cx="1010" cy="300" r="176" fill="none" stroke="{ORANGE}" stroke-opacity="0.24" stroke-width="1.2" stroke-dasharray="6 9"/>')
    s.add(f'<circle cx="1010" cy="300" r="130" fill="none" stroke="{VIOLET}" stroke-opacity="0.22" stroke-width="1" stroke-dasharray="2 6"/>')

    # Back tilted UI preview card
    s.add('<g transform="translate(868 182) rotate(-3)">')
    s.add('<rect width="276" height="196" rx="18" fill="#171925" stroke="#ffffff" stroke-opacity="0.12"/>')
    s.add(f'<rect x="18" y="18" width="76" height="10" rx="5" fill="{ORANGE}" fill-opacity="0.85"/>')
    s.add('<rect x="18" y="42" width="240" height="58" rx="10" fill="#ffffff" fill-opacity="0.04" stroke="#ffffff" stroke-opacity="0.08"/>')
    s.add(f'<path d="M32 82 L76 68 L118 75 L168 54 L216 60 L244 46" fill="none" stroke="{CYAN}" stroke-width="2" stroke-linecap="round"/>')
    s.add('<rect x="18" y="114" width="114" height="60" rx="10" fill="#ffffff" fill-opacity="0.04"/>')
    s.add('<rect x="144" y="114" width="114" height="60" rx="10" fill="#ffffff" fill-opacity="0.04"/>')
    s.add('</g>')

    # Front glass code card
    s.add('<rect x="876" y="218" width="286" height="184" rx="18" fill="#0d0e14" fill-opacity="0.94" stroke="#ffffff" stroke-opacity="0.16"/>')
    s.add('<line x1="876" y1="252" x2="1162" y2="252" stroke="#ffffff" stroke-opacity="0.09"/>')
    s.add('<circle cx="898" cy="235" r="4.5" fill="#ff5f57"/>')
    s.add('<circle cx="914" cy="235" r="4.5" fill="#febc2e"/>')
    s.add('<circle cx="930" cy="235" r="4.5" fill="#28c840"/>')
    s.text(1024, 239, "lakshya.config.ts", "M5", 11.5, "#8b90a0", anchor="middle")

    s.text(896, 278, "const dev = {", "M5", 13, "#e2e0ec")
    s.text(914, 302, 'focus: "Web + DSA",', "M5", 13, ORANGE)
    s.text(914, 326, 'stack: "React · TS · C++",', "M5", 13, CREAM)
    s.text(914, 350, 'core:  "OOP · DBMS · OS",', "M5", 13, PINK)
    s.text(914, 374, "grad:  2027,", "M5", 13, CYAN)
    s.text(896, 392, "};", "M5", 13, "#e2e0ec")
    s.add(f'<rect class="blink" x="920" y="381" width="7" height="13" rx="1.5" fill="{ORANGE}"/>')

    # Floating tech pills around visual
    chips = [
        ("React", "react", 772, 168, 0),
        ("TypeScript", "typescript", 1096, 148, 1.5),
        ("C++", "cplusplus", 790, 412, 3),
        ("Node.js", "nodedotjs", 1094, 424, 4.5),
    ]
    for label, ic, x, y, d in chips:
        w = round(text_width(label, "geist", 600, 16) + 56)
        s.add(
            f'<g class="float" style="animation-delay:-{d}s">'
            f'<rect x="{x}" y="{y}" width="{w}" height="42" rx="21" fill="#ffffff" fill-opacity="0.08" stroke="#ffffff" stroke-opacity="0.18"/>'
            + icon(ic, x + 15, y + 11, 20, CREAM)
        )
        s.text(x + 43, y + 27, label, "G6", 16, CREAM)
        s.add("</g>")

    # Top bar
    s.add('<rect x="52" y="38" width="48" height="48" rx="14" fill="#161722" stroke="url(#gBadge)" stroke-width="1.5"/>')
    s.text(76, 70, "LJ", "X7", 20, CREAM, anchor="middle")
    s.text(114, 59, "LAKSHYA JADON", "M5", 14.5, CREAM, spacing=2.8)
    s.text(114, 80, "github.com/LakshyaJadon", "M5", 12.5, "#b9b3c9")

    s.add('<rect x="920" y="42" width="312" height="40" rx="20" fill="#000" fill-opacity="0.38" stroke="#ffffff" stroke-opacity="0.15"/>')
    s.add(f'<circle cx="944" cy="62" r="5" fill="{GREEN}"/><circle class="pulse" cx="944" cy="62" r="5" fill="{GREEN}"/>')
    s.text(962, 67, "Open to Internships & SWE Roles", "G5", 14.5, CREAM)

    # Headline
    s.add('<g class="up" style="animation-delay:.08s">')
    s.text(56, 154, "BCA '27  ·  LPU, INDIA  ·  WEB + DSA + SYSTEMS", "M5", 14, ORANGE, spacing=2.6)
    s.add('</g><g class="up" style="animation-delay:.18s">')
    s.text(52, 258, "Meet", "G8", 100, CREAM, spacing=-3)
    mx = 52 + text_width("Meet ", "geist", 800, 100, -3)
    s.text(mx, 258, "Lakshya", "G8", 100, "url(#gName)", spacing=-3)
    s.add("</g>")

    # Typewriter line
    prefix = "I engineer "
    s.text(56, 318, prefix, "G5", 31, "#d6d2e4")
    px = 56 + text_width(prefix, "geist", 500, 31)
    phrases = [
        "full-stack web apps",
        "responsive React UIs",
        "fast C++ & Python code",
        "clean software systems",
    ]
    period, slot = 16, 4
    for i, ph in enumerate(phrases):
        widths = [text_width(ph[:k], "geist", 600, 31) for k in range(len(ph) + 1)]
        n = len(ph)
        t_type, t_hold, t_del = 1.5, 2.9, 3.6
        vals, keys = [], []
        for k in range(n + 1):
            vals.append(widths[k])
            keys.append(t_type * k / n)
        vals.append(widths[n])
        keys.append(t_hold)
        for k in range(n, -1, -1):
            vals.append(widths[k])
            keys.append(t_hold + (t_del - t_hold) * (n - k) / n)
        vals.append(0)
        keys.append(period)
        kt = ";".join(f"{k / period:.4f}" for k in keys)
        vv = ";".join(f"{v:.1f}" for v in vals)
        s.defs.append(
            f'<clipPath id="tw{i}"><rect x="{px:.1f}" y="286" height="44" width="0">'
            f'<animate attributeName="width" values="{vv}" keyTimes="{kt}" calcMode="discrete" dur="{period}s" begin="{i * slot}s" repeatCount="indefinite"/></rect></clipPath>'
        )
        s.add(f'<g clip-path="url(#tw{i})">')
        s.text(f"{px:.1f}", 318, ph, "G6", 31, ORANGE)
        s.add("</g>")
        cx = ";".join(f"{px + v + 3:.1f}" for v in vals)
        s.add(
            f'<rect x="-20" y="292" width="3" height="32" fill="{ORANGE}" opacity="0">'
            f'<animate attributeName="x" values="{cx}" keyTimes="{kt}" calcMode="discrete" dur="{period}s" begin="{i * slot}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="1;1;0;0" keyTimes="0;{t_del / period:.4f};{t_del / period + 0.001:.4f};1" calcMode="discrete" dur="{period}s" begin="{i * slot}s" repeatCount="indefinite"/></rect>'
        )

    # Intro
    for j, ln in enumerate([
        "BCA student building clean full-stack web products while mastering",
        "data structures, algorithms, and core software engineering.",
    ]):
        s.text(56, 372 + j * 29, ln, "G4", 19.5, "#b9b3c9")

    # Bottom 4 stat tiles
    tiles = [
        ("BCA '27", "LPU · INDIA"),
        ("WEB DEV", "REACT + NODE"),
        ("DSA", "C++ · JAVA · PY"),
        ("SINCE '22", "ON GITHUB"),
    ]
    for k, (val, lab) in enumerate(tiles):
        x = 56 + k * 172
        s.add(f'<g class="up" style="animation-delay:{.25 + k * .08:.2f}s">')
        s.add(f'<rect x="{x}" y="446" width="156" height="80" rx="16" fill="#ffffff" fill-opacity="0.06" stroke="#ffffff" stroke-opacity="0.12"/>')
        s.text(x + 18, 488, val, "X7", 28, CREAM)
        s.text(x + 18, 512, lab, "M5", 10.5, "#b9b3c9", spacing=1.4)
        s.add("</g>")

    s.add("</g>")
    s.add(f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="28" fill="none" stroke="#ffffff" stroke-opacity="0.10"/>')
    return s


# ---------------------------------------------------------------- themed pieces

def pill(t, label, ic):
    w = round(text_width(label, "geist", 600, 16) + 66)
    s = Svg(w, 46, label)
    s.add(f'<rect x="0.5" y="0.5" width="{w - 1}" height="45" rx="23" fill="{t["card"]}" stroke="{t["line"]}"/>')
    s.add(icon(ic, 18, 13, 20, ORANGE))
    s.text(46, 29, label, "G6", 16, t["text"])
    return s


def now_strip(t):
    W, H = 1280, 76
    s = Svg(W, H, "Now: Building full-stack web apps, practicing DSA daily & studying CS fundamentals at LPU.")
    s.css.append('.pulse{animation:pulse 2s ease-out infinite;transform-origin:center;transform-box:fill-box}'
                 '@keyframes pulse{0%{opacity:.85;transform:scale(1)}100%{opacity:0;transform:scale(2.7)}}')
    s.add(f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="38" fill="{t["card"]}" stroke="{t["line"]}"/>')
    s.add(f'<rect x="14" y="14" width="96" height="48" rx="24" fill="{ORANGE}"/>')
    s.text(62, 44, "NOW", "M5", 16, "#ffffff", anchor="middle", spacing=3)
    s.add(f'<circle cx="140" cy="38" r="5" fill="{GREEN}"/><circle class="pulse" cx="140" cy="38" r="5" fill="{GREEN}"/>')
    s.text(160, 44, "Building full-stack web apps, grinding DSA & studying CS fundamentals at LPU — open to internships.", "G5", 17.5, t["text"])
    return s


def section(t, num, label, title, note):
    W, H = 1280, 114
    s = Svg(W, H, f"{num} / {label}: {title}")
    s.defs.append(
        f'<linearGradient id="ln" x1="0" x2="1"><stop offset="0" stop-color="{ORANGE}"/>'
        f'<stop offset="0.38" stop-color="{ORANGE}" stop-opacity="0.25"/><stop offset="1" stop-color="{ORANGE}" stop-opacity="0"/></linearGradient>'
    )
    s.text(4, 34, f"{num} / {label}", "M5", 15, ORANGE, spacing=3)
    s.text(0, 84, title, "G8", 44, t["text"], spacing=-1)
    s.text(W - 4, 84, note, "G4", 18, t["muted"], anchor="end")
    s.add(f'<rect x="0" y="106" width="{W}" height="2" fill="url(#ln)"/>')
    return s


# Custom rich artwork headers for the 3 Pillar Showcase cards (412 x 260)
def pillar_art_web(s, W):
    s.add(f'<rect width="{W}" height="260" fill="#0d1018"/>')
    s.add('<defs><radialGradient id="aw" cx="0.2" cy="0.2" r="0.8"><stop offset="0" stop-color="#3b82f6" stop-opacity="0.35"/><stop offset="1" stop-color="#0d1018" stop-opacity="0"/></radialGradient></defs>')
    s.add(f'<rect width="{W}" height="260" fill="url(#aw)"/>')
    # Stylized browser app window
    s.add('<rect x="28" y="28" width="356" height="204" rx="14" fill="#141824" stroke="#ffffff" stroke-opacity="0.12"/>')
    s.add('<line x1="28" y1="58" x2="384" y2="58" stroke="#ffffff" stroke-opacity="0.08"/>')
    s.add('<circle cx="46" cy="43" r="4" fill="#ff5f57"/><circle cx="60" cy="43" r="4" fill="#febc2e"/><circle cx="74" cy="43" r="4" fill="#28c840"/>')
    s.add('<rect x="116" y="36" width="180" height="14" rx="7" fill="#ffffff" fill-opacity="0.06"/>')
    s.text(206, 46, "app.lakshya.dev/dashboard", "M5", 9, "#9aa0ad", anchor="middle")
    # Sidebar + cards inside mockup
    s.add('<rect x="42" y="72" width="74" height="144" rx="8" fill="#ffffff" fill-opacity="0.03"/>')
    s.add(f'<rect x="50" y="84" width="58" height="10" rx="5" fill="{BLUE}" fill-opacity="0.85"/>')
    s.add('<rect x="50" y="104" width="46" height="8" rx="4" fill="#ffffff" fill-opacity="0.16"/>')
    s.add('<rect x="50" y="120" width="52" height="8" rx="4" fill="#ffffff" fill-opacity="0.12"/>')
    s.add('<rect x="50" y="136" width="40" height="8" rx="4" fill="#ffffff" fill-opacity="0.12"/>')
    # Main chart area
    s.add('<rect x="128" y="72" width="242" height="82" rx="10" fill="#ffffff" fill-opacity="0.04" stroke="#ffffff" stroke-opacity="0.07"/>')
    s.add(f'<path d="M144 136 C178 134, 198 102, 232 108 C266 114, 294 84, 354 86" fill="none" stroke="{BLUE}" stroke-width="2.5" stroke-linecap="round"/>')
    s.add(f'<circle cx="354" cy="86" r="4" fill="{CYAN}"/>')
    s.add('<rect x="128" y="164" width="116" height="52" rx="10" fill="#ffffff" fill-opacity="0.04"/>')
    s.text(142, 186, "200 OK", "M5", 11, EMERALD)
    s.text(142, 204, "REST API", "M5", 10, "#9aa0ad")
    s.add('<rect x="254" y="164" width="116" height="52" rx="10" fill="#ffffff" fill-opacity="0.04"/>')
    s.text(268, 186, "<App />", "M5", 11, BLUE)
    s.text(268, 204, "React 19", "M5", 10, "#9aa0ad")


def pillar_art_dsa(s, W):
    s.add(f'<rect width="{W}" height="260" fill="#0d1112"/>')
    s.add('<defs><radialGradient id="ad" cx="0.7" cy="0.3" r="0.8"><stop offset="0" stop-color="#4ade80" stop-opacity="0.28"/><stop offset="1" stop-color="#0d1112" stop-opacity="0"/></radialGradient></defs>')
    s.add(f'<rect width="{W}" height="260" fill="url(#ad)"/>')
    # Illuminated graph / binary tree traversal
    edges = [
        (206, 54, 124, 114, True),
        (206, 54, 288, 114, False),
        (124, 114, 78, 178, False),
        (124, 114, 170, 178, True),
        (288, 114, 242, 178, False),
        (288, 114, 334, 178, False),
        (170, 178, 206, 224, True),
        (242, 178, 206, 224, False),
    ]
    for x1, y1, x2, y2, hi in edges:
        col = EMERALD if hi else "#334155"
        w = 2.6 if hi else 1.5
        s.add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{col}" stroke-width="{w}"/>')
    nodes = [
        (206, 54, "01", True),
        (124, 114, "04", True),
        (288, 114, "07", False),
        (78, 178, "12", False),
        (170, 178, "09", True),
        (242, 178, "15", False),
        (334, 178, "21", False),
        (206, 224, "18", True),
    ]
    for cx, cy, lbl, hi in nodes:
        fill = "#13291d" if hi else "#161b22"
        stroke = EMERALD if hi else "#475569"
        s.add(f'<circle cx="{cx}" cy="{cy}" r="16" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
        s.text(cx, cy + 4, lbl, "M5", 10.5, CREAM if hi else "#94a3b8", anchor="middle")
    # Complexity badge
    s.add('<rect x="24" y="24" width="112" height="28" rx="14" fill="#ffffff" fill-opacity="0.06" stroke="#ffffff" stroke-opacity="0.12"/>')
    s.text(80, 42, "O(N log N)", "M5", 11, EMERALD, anchor="middle")


def pillar_art_systems(s, W):
    s.add(f'<rect width="{W}" height="260" fill="#120d16"/>')
    s.add('<defs><radialGradient id="as" cx="0.5" cy="0.2" r="0.8"><stop offset="0" stop-color="#f472b6" stop-opacity="0.32"/><stop offset="1" stop-color="#120d16" stop-opacity="0"/></radialGradient></defs>')
    s.add(f'<rect width="{W}" height="260" fill="url(#as)"/>')
    # Architecture stack layers + DB schema
    s.add('<line x1="158" y1="92" x2="254" y2="92" stroke="#f472b6" stroke-width="2" stroke-dasharray="4 4"/>')
    s.add('<line x1="206" y1="142" x2="206" y2="168" stroke="#a855f7" stroke-width="2"/>')
    # Left schema card
    s.add('<rect x="30" y="34" width="132" height="108" rx="12" fill="#1a1524" stroke="#ffffff" stroke-opacity="0.14"/>')
    s.text(44, 56, "TABLE users", "M5", 10, PINK)
    s.add('<line x1="30" y1="66" x2="162" y2="66" stroke="#ffffff" stroke-opacity="0.08"/>')
    s.text(44, 86, "id      uuid PK", "M5", 9.5, CREAM)
    s.text(44, 106, "email   text", "M5", 9.5, "#9aa0ad")
    s.text(44, 126, "role    enum", "M5", 9.5, "#9aa0ad")
    # Right schema card
    s.add('<rect x="250" y="34" width="132" height="108" rx="12" fill="#1a1524" stroke="#ffffff" stroke-opacity="0.14"/>')
    s.text(264, 56, "TABLE repos", "M5", 10, VIOLET)
    s.add('<line x1="250" y1="66" x2="382" y2="66" stroke="#ffffff" stroke-opacity="0.08"/>')
    s.text(264, 86, "id      uuid PK", "M5", 9.5, CREAM)
    s.text(264, 106, "user_id uuid FK", "M5", 9.5, PINK)
    s.text(264, 126, "stars   int4", "M5", 9.5, "#9aa0ad")
    # OS / Systems bar
    s.add('<rect x="30" y="168" width="352" height="60" rx="14" fill="#1a1524" stroke="#ffffff" stroke-opacity="0.14"/>')
    for idx, (lbl, col) in enumerate([("OOP", BLUE), ("DBMS", PINK), ("OS", ORANGE), ("GIT", EMERALD)]):
        bx = 44 + idx * 82
        s.add(f'<rect x="{bx}" y="182" width="72" height="32" rx="8" fill="#ffffff" fill-opacity="0.05" stroke="{col}" stroke-opacity="0.5"/>')
        s.text(bx + 36, 202, lbl, "M5", 11, CREAM, anchor="middle")


def pillar_card(t, name, art_fn, tagline, chips, foot_label, accent):
    W, H = 412, 520
    s = Svg(W, H, f"{name}: {tagline}")
    card_frame(s, t, W, H, 24)
    s.add('<g clip-path="url(#cf)">')
    art_fn(s, W)
    s.add("</g>")
    s.add(f'<rect x="0" y="260" width="{W}" height="1" fill="{t["line"]}"/>')
    s.add(f'<rect x="28" y="286" width="8" height="30" rx="4" fill="{accent}"/>')
    s.text(48, 312, name, "X7", 29, t["text"], spacing=0.5)
    for j, ln in enumerate(wrap(tagline, "geist", 400, 17, W - 56)[:3]):
        s.text(28, 350 + j * 25, ln, "G4", 17, t["muted"])
    chip_row(s, t, 28, 434, chips, size=12.5)
    s.text(28, 494, foot_label, "G6", 16.5, ORANGE)
    s.add(f'<path d="M{W - 48} 482 l11 0 m0 0 l0 11 m0 -11 l-13 13" stroke="{ORANGE}" stroke-width="2.4" fill="none" stroke-linecap="round"/>')
    return s


def capability_card(t, title, desc, icons, foot):
    W, H = 412, 232
    s = Svg(W, H, f"{title}: {desc}")
    card_frame(s, t, W, H, 22)
    x = 26
    for ic in icons:
        s.add(f'<rect x="{x}" y="26" width="52" height="52" rx="14" fill="{t["tile"]}" stroke="{t["line"]}"/>')
        s.add(icon(ic, x + 14, 40, 24, ORANGE))
        x += 62
    s.text(26, 114, title, "G6", 22, t["text"])
    for j, ln in enumerate(wrap(desc, "geist", 400, 16, W - 52)[:2]):
        s.text(26, 144 + j * 23, ln, "G4", 16, t["muted"])
    s.add(f'<rect x="26" y="186" width="{W - 52}" height="1" fill="{t["line"]}"/>')
    s.text(26, 214, foot, "M5", 13, ORANGE, spacing=1)
    s.add(f'<path d="M{W - 42} 200 l9 0 m0 0 l0 9 m0 -9 l-11 11" stroke="{ORANGE}" stroke-width="2" fill="none" stroke-linecap="round"/>')
    return s


def stack(t):
    W, H = 1280, 150
    names = [
        ("react", "React"),
        ("typescript", "TypeScript"),
        ("javascript", "JavaScript"),
        ("nextdotjs", "Next.js"),
        ("nodedotjs", "Node.js"),
        ("tailwindcss", "Tailwind"),
        ("html5", "HTML5"),
        ("css", "CSS3"),
        ("cplusplus", "C++"),
        ("openjdk", "Java"),
        ("python", "Python"),
        ("postgresql", "PostgreSQL"),
        ("mongodb", "MongoDB"),
        ("git", "Git"),
        ("github", "GitHub"),
        ("docker", "Docker"),
    ]
    step = 132
    span = step * len(names)
    s = Svg(W, H, "Tech Stack: React, TypeScript, JavaScript, Next.js, Node.js, Tailwind, HTML5, CSS3, C++, Java, Python, PostgreSQL, MongoDB, Git, GitHub, Docker")
    s.defs.append(
        f'<clipPath id="sc"><rect width="{W}" height="{H}" rx="24"/></clipPath>'
        f'<linearGradient id="edge" x1="0" x2="1"><stop offset="0" stop-color="{t["card"]}"/>'
        f'<stop offset="0.07" stop-color="{t["card"]}" stop-opacity="0"/>'
        f'<stop offset="0.93" stop-color="{t["card"]}" stop-opacity="0"/>'
        f'<stop offset="1" stop-color="{t["card"]}"/></linearGradient>'
    )
    s.css.append(f'.mq{{animation:mq 36s linear infinite}}@keyframes mq{{from{{transform:translateX(0)}}to{{transform:translateX(-{span}px)}}}}')
    s.add(f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="24" fill="{t["card"]}" stroke="{t["line"]}"/>')
    s.add('<g clip-path="url(#sc)"><g class="mq">')
    for rep in range(2):
        for k, (ic, lab) in enumerate(names):
            x = 30 + rep * span + k * step
            s.add(f'<rect x="{x}" y="26" width="64" height="64" rx="18" fill="{t["tile"]}" stroke="{t["line"]}"/>')
            s.add(icon(ic, x + 18, 44, 28, t["text"]))
            s.text(x + 32, 120, lab, "M5", 13, t["muted"], anchor="middle")
    s.add("</g></g>")
    s.add(f'<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="24" fill="url(#edge)"/>')
    return s


# ---------------------------------------------------------------- live telemetry

def compute_streaks(weeks):
    days = sorted(
        (d for w in weeks for d in (w.get("contributionDays") or [])),
        key=lambda d: d["date"],
    )
    longest, running = 0, 0
    for d in days:
        if d["contributionCount"] > 0:
            running += 1
            longest = max(longest, running)
        else:
            running = 0
    current = 0
    if days:
        idx = len(days) - 1
        if days[idx]["contributionCount"] == 0 and idx > 0:
            idx -= 1
        while idx >= 0 and days[idx]["contributionCount"] > 0:
            current += 1
            idx -= 1
    return current, longest


def monthly_series(weeks):
    buckets = {}
    for w in weeks:
        for d in w.get("contributionDays") or []:
            ym = d["date"][:7]
            buckets[ym] = buckets.get(ym, 0) + d["contributionCount"]
    items = sorted(buckets.items())[-7:]
    return [{"label": ym[2:], "count": c} for ym, c in items]


def fmt_num(n):
    if n >= 1000:
        return f"{n / 1000:.1f}".rstrip("0").rstrip(".") + "k"
    return str(n)


def fetch_stats():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now = datetime.now(timezone.utc)
    cur_year = now.year
    if TOKEN:
        try:
            q = """
            query($login: String!) {
              user(login: $login) {
                createdAt
                repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
                  totalCount
                  nodes {
                    stargazerCount
                    languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
                      edges { size node { name color } }
                    }
                  }
                }
                contributionsCollection {
                  totalCommitContributions
                  totalPullRequestContributions
                  contributionCalendar {
                    totalContributions
                    weeks { contributionDays { date contributionCount } }
                  }
                }
              }
            }"""
            req = urllib.request.Request(
                "https://api.github.com/graphql",
                data=json.dumps({"query": q, "variables": {"login": USERNAME}}).encode(),
                headers={
                    "Authorization": f"Bearer {TOKEN}",
                    "Content-Type": "application/json",
                    "User-Agent": f"{USERNAME}-profile-builder",
                },
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode())
            u = data["data"]["user"]
            repos = u["repositories"]["nodes"] or []
            stars = sum(r.get("stargazerCount", 0) for r in repos)
            lang_map = {}
            for r in repos:
                for e in (r.get("languages") or {}).get("edges") or []:
                    nm = e["node"]["name"]
                    lang_map[nm] = lang_map.get(nm, 0) + e["size"]
            total_bytes = sum(lang_map.values())
            bars = []
            if total_bytes > 0:
                for nm, b in sorted(lang_map.items(), key=lambda kv: -kv[1])[:4]:
                    pct = round(b * 100 / total_bytes)
                    if pct > 0:
                        bars.append((nm, pct))
            weeks = u["contributionsCollection"]["contributionCalendar"]["weeks"] or []
            cur_st, best_st = compute_streaks(weeks)
            created_yr = int(u["createdAt"][:4])
            total_c = u["contributionsCollection"]["contributionCalendar"]["totalContributions"]
            commits = u["contributionsCollection"]["totalCommitContributions"]
            repo_count = u["repositories"]["totalCount"]
            stars_label = (
                f"PUBLIC REPOS · {fmt_num(stars)} STARS"
                if repo_count <= len(repos)
                else f"PUBLIC REPOS · {fmt_num(stars)} TOP 100 STARS"
            )
            return dict(
                mode="graphql",
                updated=today,
                bars_title="TOP LANGUAGES · LIVE",
                bars=bars,
                series=monthly_series(weeks),
                series_label="ACTIVITY VELOCITY · 7 MONTHS",
                counters=[
                    (fmt_num(total_c), f"CONTRIBUTIONS (1Y) · {fmt_num(commits)} COMMITS"),
                    (f"{cur_st}d", f"CURRENT STREAK · BEST {best_st}d"),
                    (fmt_num(repo_count), stars_label),
                    (str(created_yr), f"ON GITHUB · {max(1, cur_year - created_yr)} YRS ACTIVE"),
                ],
            )
        except (urllib.error.URLError, TimeoutError, KeyError, TypeError, ValueError) as exc:
            print(f"GraphQL fallback ({exc})")

    try:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{USERNAME}-profile-builder",
        }
        if TOKEN:
            headers["Authorization"] = f"Bearer {TOKEN}"
        user_req = urllib.request.Request(f"https://api.github.com/users/{USERNAME}", headers=headers)
        repos_req = urllib.request.Request(
            f"https://api.github.com/users/{USERNAME}/repos?type=owner&per_page=100&sort=pushed",
            headers=headers,
        )
        with urllib.request.urlopen(user_req, timeout=8) as resp:
            user = json.loads(resp.read().decode())
        with urllib.request.urlopen(repos_req, timeout=8) as resp:
            repos = json.loads(resp.read().decode())
        if not isinstance(repos, list):
            raise ValueError("GitHub returned an invalid repository list")
    except (urllib.error.URLError, TimeoutError, KeyError, TypeError, ValueError) as exc:
        raise RuntimeError(f"Unable to fetch public GitHub profile data for {USERNAME}: {exc}") from exc

    month_keys = []
    year, month = now.year, now.month
    for _ in range(7):
        month_keys.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            year -= 1
            month = 12
    month_keys.reverse()

    languages = {}
    pushes = dict.fromkeys(month_keys, 0)
    stars = 0
    for repo in repos:
        stars += int(repo.get("stargazers_count") or 0)
        language = repo.get("language")
        if language:
            languages[language] = languages.get(language, 0) + 1
        pushed_at = repo.get("pushed_at") or ""
        pushed_month = pushed_at[:7]
        if pushed_month in pushes:
            pushes[pushed_month] += 1

    language_total = sum(languages.values())
    bars = [
        (name, round(count * 100 / language_total))
        for name, count in sorted(languages.items(), key=lambda item: -item[1])[:4]
    ] if language_total else []
    repo_count = int(user.get("public_repos", 0))
    created_yr = int(user["created_at"][:4])

    return dict(
        mode="rest",
        updated=today,
        bars_title="LANGUAGE MIX · PUBLIC REPOS",
        bars=bars,
        series=[{"label": key[2:], "count": pushes[key]} for key in month_keys],
        series_label="PUBLIC REPOSITORIES PUSHED · 7 MONTHS",
        counters=[
            (str(created_yr), f"ON GITHUB · {max(1, cur_year - created_yr)} YRS ACTIVE"),
            (fmt_num(repo_count), "PUBLIC REPOSITORIES"),
            (fmt_num(stars), f"STARS · RECENT {len(repos)} REPOS" if repos else "STARS · PUBLIC REPOS"),
            (fmt_num(int(user.get("followers", 0))), "GITHUB FOLLOWERS"),
        ],
    )


def telemetry(t, stats):
    W, H = 1280, 326
    s = Svg(W, H, f"Live GitHub Telemetry for {USERNAME}")
    s.defs.append(
        f'<linearGradient id="tg" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{ORANGE}" stop-opacity="0.28"/>'
        f'<stop offset="1" stop-color="{ORANGE}" stop-opacity="0"/></linearGradient>'
    )
    s.css.append(
        '.bar{animation:grow .9s cubic-bezier(.2,.7,.2,1) both}@keyframes grow{from{transform:scaleX(.18)}to{transform:scaleX(1)}}'
        '.ping{animation:ping 2.2s ease-out infinite}@keyframes ping{0%{transform:scale(.45);opacity:.9}85%,100%{transform:scale(2.8);opacity:0}}'
    )
    card_frame(s, t, W, H, 24)
    s.text(36, 38, "TELEMETRY  ·  LIVE GITHUB METRICS", "M5", 12.5, t["muted"], spacing=2)
    s.text(W - 36, 38, f"Updated {stats['updated']} · @{USERNAME}", "M5", 12, t["dim"], anchor="end")
    s.add(f'<line x1="36" y1="54" x2="{W - 36}" y2="54" stroke="{t["line"]}"/>')
    s.add(f'<line x1="434" y1="74" x2="434" y2="296" stroke="{t["line"]}"/>')
    s.add(f'<line x1="862" y1="74" x2="862" y2="296" stroke="{t["line"]}"/>')

    # Left: Bars
    s.text(36, 82, stats["bars_title"], "M5", 11.5, t["dim"], spacing=1.8)
    max_bw = 360
    if stats["bars"]:
        for i, (nm, pct) in enumerate(stats["bars"][:4]):
            yb = 116 + i * 48
            bw = max(18, round(pct * max_bw / 100))
            fill = ORANGE if i == 0 else (VIOLET if i == 1 else t["text"])
            s.text(36, yb, nm, "G5", 14, t["text"])
            s.text(36 + max_bw, yb, f"{pct}%", "M5", 12.5, t["muted"], anchor="end")
            s.add(f'<rect x="36" y="{yb + 10}" width="{max_bw}" height="8" rx="4" fill="{t["track"]}"/>')
            s.add(f'<rect class="bar" style="transform-origin:36px 0;animation-delay:{0.12 + i * 0.1:.2f}s" x="36" y="{yb + 10}" width="{bw}" height="8" rx="4" fill="{fill}"/>')
    else:
        s.text(36, 156, "No public language data yet", "G5", 14, t["muted"])

    # Middle: Sparkline
    s.text(466, 82, stats["series_label"], "M5", 11.5, t["dim"], spacing=1.8)
    x0, x1, y0, y1 = 470, 826, 118, 246
    if len(stats["series"]) >= 2:
        pts = stats["series"]
        mx_val = max(1, *(p["count"] for p in pts))
        coords = []
        for idx, p in enumerate(pts):
            px = round(x0 + idx * (x1 - x0) / (len(pts) - 1))
            py = round(y1 - (p["count"] / mx_val) * (y1 - y0))
            coords.append((px, py, p["label"]))
        poly = " ".join(f"{x},{y}" for x, y, _ in coords)
        area = f"{x0},{y1} {poly} {x1},{y1}"
        s.add(f'<line x1="{x0}" y1="{y1}" x2="{x1}" y2="{y1}" stroke="{t["line"]}"/>')
        s.add(f'<polygon points="{area}" fill="url(#tg)"/>')
        s.add(f'<polyline points="{poly}" stroke="{ORANGE}" stroke-width="2.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>')
        for idx, (cx, cy, lbl) in enumerate(coords):
            if idx == len(coords) - 1:
                s.add(f'<circle class="ping" style="transform-origin:{cx}px {cy}px" cx="{cx}" cy="{cy}" r="5" stroke="{ORANGE}" stroke-width="1.8" fill="none"/>')
                s.add(f'<circle cx="{cx}" cy="{cy}" r="4.5" fill="{ORANGE}"/>')
            else:
                s.add(f'<circle cx="{cx}" cy="{cy}" r="3.2" fill="{t["text"]}"/>')
            if idx in (0, len(coords) // 2, len(coords) - 1):
                s.text(cx, 272, lbl, "M5", 11, t["dim"], anchor="middle")
        s.text(470, 298, "repositories pushed", "M5", 11.5, ORANGE)
    else:
        s.text(470, 174, "No recent activity data", "G5", 14, t["muted"])

    # Right: Counters
    s.text(894, 82, "KEY COUNTERS", "M5", 11.5, t["dim"], spacing=1.8)
    for i, (val, lab) in enumerate(stats["counters"][:4]):
        y = 122 + i * 52
        s.text(894, y, val, "X7", 34, ORANGE if i == 0 else t["text"])
        s.text(994, y - 6, lab, "M5", 11, t["muted"], spacing=1.3)

    return s


# ---------------------------------------------------------------- cta (shared)

def cta():
    W, H = 1280, 300
    s = Svg(W, H, "Have a project or internship in mind? Let's build it together.")
    s.defs.append(f'''
<clipPath id="cc"><rect width="{W}" height="{H}" rx="28"/></clipPath>
<radialGradient id="ca" cx="0.15" cy="0" r="0.8"><stop offset="0" stop-color="#3b22b8" stop-opacity="0.9"/><stop offset="1" stop-color="{INK}" stop-opacity="0"/></radialGradient>
<radialGradient id="cb" cx="0.85" cy="1.1" r="0.7"><stop offset="0" stop-color="{ORANGE}" stop-opacity="0.8"/><stop offset="1" stop-color="{INK}" stop-opacity="0"/></radialGradient>
<pattern id="cg" width="48" height="48" patternUnits="userSpaceOnUse"><path d="M48 0H0V48" fill="none" stroke="#fff" stroke-opacity="0.045"/></pattern>
<linearGradient id="cn" x1="0" x2="1"><stop offset="0" stop-color="{ORANGE}"/><stop offset="0.55" stop-color="{PINK}"/><stop offset="1" stop-color="{VIOLET}"/></linearGradient>''')
    s.css.append('.sh{animation:sh 3.2s ease-in-out infinite}@keyframes sh{0%,100%{transform:translateX(0)}50%{transform:translateX(6px)}}')
    s.add(f'<g clip-path="url(#cc)"><rect width="{W}" height="{H}" fill="{INK}"/><rect width="{W}" height="{H}" fill="url(#cg)"/>'
          f'<rect width="{W}" height="{H}" fill="url(#ca)"/><rect width="{W}" height="{H}" fill="url(#cb)"/></g>')
    s.text(64, 92, "OPEN FOR INTERNSHIPS & COLLABORATIONS", "M5", 15.5, ORANGE, spacing=2.8)
    s.text(1216, 92, "lakshyajadon1104@gmail.com", "M5", 14.5, "#c9c3d8", anchor="end")
    s.text(60, 168, "Let's build it", "G8", 72, CREAM, spacing=-2)
    tx = 60 + text_width("Let's build it ", "geist", 800, 72, -2)
    s.text(tx, 168, "together.", "G8", 72, "url(#cn)", spacing=-2)
    s.text(64, 222, "Full-stack web apps, SWE internships, and open-source builds — ready to ship.", "G4", 20, "#c9c3d8")
    bx, by = 960, 196
    s.add(f'<g class="sh"><rect x="{bx}" y="{by}" width="256" height="60" rx="30" fill="{ORANGE}"/>')
    s.text(bx + 34, by + 38, "Get in touch", "G6", 21, "#ffffff")
    s.add(f'<path d="M{bx + 206} {by + 24} l12 0 m0 0 l0 12 m0 -12 l-14 14" stroke="#fff" stroke-width="2.6" fill="none" stroke-linecap="round"/></g>')
    s.add(f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="28" fill="none" stroke="#fff" stroke-opacity="0.1"/>')
    return s


# ---------------------------------------------------------------- content

PILLARS = [
    (
        "p-web",
        "FULL-STACK WEB",
        pillar_art_web,
        "Interactive React & TypeScript interfaces backed by clean Node.js APIs and databases.",
        ["React", "TypeScript", "Node.js", "Tailwind"],
        "Frontend + REST APIs",
        BLUE,
    ),
    (
        "p-dsa",
        "DSA & ALGORITHMS",
        pillar_art_dsa,
        "Consistent problem solving across graphs, trees, DP, and time-space optimization.",
        ["C++", "Java", "Python", "O(N log N)"],
        "Problem Solving",
        EMERALD,
    ),
    (
        "p-systems",
        "SYSTEMS & CORE CS",
        pillar_art_systems,
        "Solid computer science foundations in OOP, relational DBMS, OS concepts & Git.",
        ["OOP", "DBMS", "OS", "Git"],
        "Software Fundamentals",
        PINK,
    ),
]

CAPABILITIES = [
    ("sv-frontend", "Frontend & React", "Component systems, hooks, routing, and responsive UIs built with React & TypeScript.", ["react", "nextdotjs"], "REACT · TYPESCRIPT"),
    ("sv-backend", "Backend & APIs", "RESTful services, authentication flows, and relational or document data models.", ["nodedotjs", "postgresql"], "NODE · EXPRESS · SQL"),
    ("sv-ui", "Modern UI & Styling", "Accessible semantic markup, Tailwind design systems, and crisp motion.", ["tailwindcss", "html5"], "TAILWIND · CSS3"),
    ("sv-dsa", "Data Structures", "Arrays, trees, graphs, heaps, tries, and hash maps implemented cleanly.", ["cplusplus", "openjdk"], "C++ · JAVA"),
    ("sv-algo", "Algorithms & Logic", "Dynamic programming, greedy strategies, recursion, and complexity tuning.", ["python", "cplusplus"], "DP · GRAPHS · PYTHON"),
    ("sv-core", "CS & Dev Workflow", "OOP architecture, DBMS normalization, OS concepts, Git branching & Docker.", ["git", "docker"], "OOP · DBMS · OS · GIT"),
]

PILLS = [
    ("email", "Email", "gmail"),
    ("linkedin", "LinkedIn", "linkedin"),
    ("instagram", "Instagram", "instagram"),
    ("github", "GitHub", "github"),
]


def main():
    stats = fetch_stats()
    sizes = {}
    sizes["hero.svg"] = save(hero(), "hero.svg")
    sizes["cta.svg"] = save(cta(), "cta.svg")
    for name, t in THEMES.items():
        sizes[f"{name}/now"] = save(now_strip(t), name, "now.svg")
        for key, label, title, note in [
            ("01", "PILLARS", "Engineering Pillars", "Web development, DSA & core computer science"),
            ("02", "CAPABILITIES", "What I Build & Solve", "Full-stack craft backed by fundamentals"),
            ("03", "STACK", "Tools I Ship With", "Languages, frameworks, databases & tooling"),
            ("04", "ACTIVITY", "Building in Public", "Updated daily by GitHub Actions"),
        ]:
            sizes[f"{name}/s{key}"] = save(section(t, key, label, title, note), name, f"s{key}.svg")
        for slug, nm, art_fn, tag, chips, foot, acc in PILLARS:
            sizes[f"{name}/{slug}"] = save(pillar_card(t, nm, art_fn, tag, chips, foot, acc), name, f"{slug}.svg")
        for slug, title, desc, icons, foot in CAPABILITIES:
            sizes[f"{name}/{slug}"] = save(capability_card(t, title, desc, icons, foot), name, f"{slug}.svg")
        for slug, label, ic in PILLS:
            sizes[f"{name}/l-{slug}"] = save(pill(t, label, ic), name, f"l-{slug}.svg")
        sizes[f"{name}/stack"] = save(stack(t), name, "stack.svg")
        sizes[f"{name}/telemetry"] = save(telemetry(t, stats), name, "telemetry.svg")

    total = sum(sizes.values())
    print(f"Built {len(sizes)} SVGs ({total / 1024:.0f} KB total, telemetry={stats['mode']})")


if __name__ == "__main__":
    main()
