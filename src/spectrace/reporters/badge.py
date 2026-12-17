# OZ-015: SVG badge (shields.io flat style, no external fonts)
"""Render a shields.io-style SVG badge. Pure stdlib, no package imports."""
from __future__ import annotations

from xml.sax.saxutils import escape

# Approximate Verdana 11px advance widths (px), good enough for badge layout.
_WIDTHS = {
    **{c: 3.9 for c in "ijl.,:;'!|"},
    **{c: 4.6 for c in "I1()[]{}/\\- "},
    **{c: 6.1 for c in "frt"},
    **{c: 6.2 for c in "Jc"},
    **{c: 6.9 for c in "szxkvyJ"},
    **{c: 7.0 for c in "aeo0234567890"},
    **{c: 7.0 for c in "bdghnpqu"},
    **{c: 7.5 for c in "%+=<>~"},
    **{c: 7.3 for c in "CEFLPSTZ"},
    **{c: 8.0 for c in "ABKRVXY"},
    **{c: 8.5 for c in "DGHNOQU"},
    "m": 10.7, "M": 9.6, "w": 9.4, "W": 11.3,
}
_DEFAULT_WIDTH = 7.2


def text_width(text: str) -> float:
    """Approximate rendered width of ``text`` in Verdana 11px."""
    return sum(_WIDTHS.get(ch, _DEFAULT_WIDTH) for ch in text)


def color_for(pct: float) -> str:
    """Badge color by tested percentage (OZ-015 thresholds)."""
    if pct >= 90:
        return "#4c1"
    if pct >= 70:
        return "#a4a61d"
    if pct >= 50:
        return "#dfb317"
    return "#e05d44"


def badge_svg(label: str, value: str, color_hex: str) -> str:
    """Return a flat shields.io-style SVG for ``label | value``."""
    label = str(label)
    value = str(value)
    pad = 6
    lw = int(round(text_width(label))) + 2 * pad
    vw = int(round(text_width(value))) + 2 * pad
    total = lw + vw
    vx = (lw + vw / 2) * 10
    lx = lw / 2 * 10
    title = escape(f"{label}: {value}", {'"': "&quot;"})
    el, ev = escape(label), escape(value)
    color = escape(str(color_hex), {'"': "&quot;"})
    tl = int(round(text_width(label) * 10))
    tv = int(round(text_width(value) * 10))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="20" '
        f'role="img" aria-label="{title}">\n'
        f"<title>{title}</title>\n"
        '<linearGradient id="s" x2="0" y2="100%">'
        '<stop offset="0" stop-color="#bbb" stop-opacity=".1"/>'
        '<stop offset="1" stop-opacity=".1"/></linearGradient>\n'
        f'<clipPath id="r"><rect width="{total}" height="20" rx="3" fill="#fff"/></clipPath>\n'
        '<g clip-path="url(#r)">'
        f'<rect width="{lw}" height="20" fill="#555"/>'
        f'<rect x="{lw}" width="{vw}" height="20" fill="{color}"/>'
        f'<rect width="{total}" height="20" fill="url(#s)"/></g>\n'
        '<g fill="#fff" text-anchor="middle" '
        'font-family="Verdana,Geneva,DejaVu Sans,sans-serif" '
        'text-rendering="geometricPrecision" font-size="110">'
        f'<text aria-hidden="true" x="{lx:.0f}" y="150" fill="#010101" fill-opacity=".3" '
        f'transform="scale(.1)" textLength="{tl}">{el}</text>'
        f'<text x="{lx:.0f}" y="140" transform="scale(.1)" textLength="{tl}">{el}</text>'
        f'<text aria-hidden="true" x="{vx:.0f}" y="150" fill="#010101" fill-opacity=".3" '
        f'transform="scale(.1)" textLength="{tv}">{ev}</text>'
        f'<text x="{vx:.0f}" y="140" transform="scale(.1)" textLength="{tv}">{ev}</text>'
        "</g>\n</svg>\n"
    )


def _fmt_pct(pct: float) -> str:
    s = f"{pct:.1f}".rstrip("0").rstrip(".")
    return s or "0"


def render(report: dict, *, color: bool = False) -> str:
    """Badge for the report's tested percentage. ``color`` is ignored."""
    summary = (report or {}).get("summary") or {}
    try:
        pct = float(summary.get("tested_pct", 100.0))
    except (TypeError, ValueError):
        pct = 0.0
    pct = max(0.0, min(100.0, pct))
    return badge_svg("spectrace", f"{_fmt_pct(pct)}% tested", color_for(pct))
