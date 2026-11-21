"""Graphiques SVG de `fygo data` (EXPÉRIMENTAL, V0.9) : barres, histogramme, courbe temporelle, nuage de points.

Bibliothèque standard seulement. Principes (docs/DONNEES.md, CB-07) :
- **accessibles** : `role="img"`, `<title>` et `<desc>` reliés par `aria-labelledby`, axes titrés et gradués ; chaque point
  ou barre porte un `<title>` (valeur exacte au survol, lue par les lecteurs d'écran) ;
- **sûrs** : tout texte venu des données est débarrassé des caractères de contrôle puis échappé (`html.escape`) ;
- **déterministes** : mêmes données → mêmes octets (coordonnées arrondies à 2 décimales, identifiants dérivés d'une
  empreinte des données, aucun horodatage).
"""
from __future__ import annotations

import hashlib
import html
import json
import math
import re
from datetime import date, datetime

_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
BLUE = "#3b6ea5"
AXIS = "#444444"
GRID = "#dddddd"


def fmt(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, bool):
        return "vrai" if v else "faux"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if v == 0:
            return "0"
        return f"{v:.6g}" if abs(v) < 1e15 else repr(v)
    return str(v)


def text(s, width: int = 40) -> str:
    """Texte des données pour un nœud SVG : contrôles retirés, longueur bornée, échappé (y compris les guillemets)."""
    s = _CTRL.sub("", str(s))
    s = s if len(s) <= width else s[:width - 1] + "…"
    return html.escape(s, quote=True)


def _uid(*parts) -> str:
    return "g" + hashlib.sha256(json.dumps(parts, ensure_ascii=False, default=str).encode()).hexdigest()[:10]


def _n(x: float) -> str:
    s = f"{x:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _open(w: int, h: int, title: str, desc: str, uid: str) -> list[str]:
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-labelledby="{uid}-t {uid}-d" font-family="sans-serif" font-size="12">',
            f'<title id="{uid}-t">{text(title, 200)}</title>',
            f'<desc id="{uid}-d">{text(desc, 600)}</desc>',
            f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
            f'<text x="10" y="22" font-size="14" font-weight="bold">{text(title, 95)}</text>']


def nice_ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    """Graduations « rondes » (1, 2, 5 × 10^k) couvrant [lo ; hi]."""
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return [0.0]
    if lo == hi:
        lo, hi = (lo - 1, hi + 1) if lo == 0 else (lo - abs(lo) * 0.1, hi + abs(hi) * 0.1)
    raw = (hi - lo) / max(n, 1)
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    start = math.floor(lo / step) * step
    ticks, k = [], 0
    while True:
        v = start + k * step
        ticks.append(round(v, 12))
        if v >= hi - 1e-12 * max(1.0, abs(hi)):
            break
        k += 1
        if k > 50:
            break
    return ticks


def bar(title: str, labels: list, values: list, *, desc: str = "", value_label: str = "valeur",
        category_label: str = "", unit: str = "") -> str:
    """Barres horizontales (une par étiquette), axe des valeurs gradué en bas."""
    n = len(labels)
    w, left, top, bh = 720, 220, 46, 22
    plot_w = w - left - 90
    h = top + n * bh + 60
    nums = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    vmax = max([abs(v) for v in nums] or [1]) or 1
    ticks = nice_ticks(0, vmax, 5)
    scale = plot_w / (ticks[-1] or 1)
    uid = _uid("bar", title, labels, values)
    desc = desc or f"Diagramme en barres : {value_label} pour {n} {category_label or 'catégories'}."
    p = _open(w, h, title, desc, uid)
    if category_label:
        p.append(f'<text x="{left - 6}" y="{top - 6}" text-anchor="end" font-style="italic">{text(category_label)}</text>')
    base = top + n * bh
    for t in ticks:
        x = left + t * scale
        p.append(f'<line x1="{_n(x)}" y1="{top}" x2="{_n(x)}" y2="{base}" stroke="{GRID}"/>')
        p.append(f'<text x="{_n(x)}" y="{base + 14}" text-anchor="middle">{text(fmt(t))}</text>')
    p.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{base}" stroke="{AXIS}"/>')
    p.append(f'<line x1="{left}" y1="{base}" x2="{left + plot_w}" y2="{base}" stroke="{AXIS}"/>')
    p.append(f'<text x="{left + plot_w / 2:.0f}" y="{base + 32}" text-anchor="middle">{text(value_label + (f" ({unit})" if unit else ""), 80)}</text>')
    for k, (lab, v) in enumerate(zip(labels, values)):
        y = top + k * bh
        num = isinstance(v, (int, float)) and not isinstance(v, bool)
        bw = abs(v) * scale if num else 0
        p.append(f'<text x="{left - 6}" y="{y + 15}" text-anchor="end">{text(lab)}</text>')
        p.append(f'<rect x="{left}" y="{y + 3}" width="{_n(bw)}" height="{bh - 6}" fill="{BLUE}">'
                 f'<title>{text(lab, 80)} : {text(fmt(v) + unit)}</title></rect>')
        p.append(f'<text x="{_n(left + bw + 4)}" y="{y + 15}">{text(fmt(v) + unit)}</text>')
    p.append("</svg>")
    return "\n".join(p)


ORANGE = "#c8732a"


def compare_bars(title: str, labels: list, series: list, *, desc: str = "", value_label: str = "valeur",
                 category_label: str = "") -> str:
    """V0.12 : barres horizontales GROUPÉES (deux séries au plus, ex. N−1 et N) par étiquette, légende en haut. Une valeur
    absente (None) est dessinée comme une barre vide étiquetée « — »."""
    colors = [ORANGE, BLUE]
    n, ns = len(labels), len(series)
    w, left, top, bh = 720, 120, 66, 16
    group = bh * ns + 8
    plot_w = w - left - 110
    h = top + n * group + 60
    nums = [v for _, vs in series for v in vs if isinstance(v, (int, float)) and not isinstance(v, bool)]
    ticks = nice_ticks(0, max([abs(v) for v in nums] or [1]) or 1, 5)
    scale = plot_w / (ticks[-1] or 1)
    uid = _uid("cmp", title, labels, series)
    p = _open(w, h, title, desc or f"Barres groupées : {value_label} pour {n} {category_label or 'catégories'}.", uid)
    for k, (sname, _) in enumerate(series):
        x = left + k * 140
        p.append(f'<rect x="{x}" y="34" width="12" height="12" fill="{colors[k % 2]}"/>')
        p.append(f'<text x="{x + 16}" y="45">{text(sname, 20)}</text>')
    if category_label:
        p.append(f'<text x="{left - 6}" y="{top - 6}" text-anchor="end" font-style="italic">{text(category_label, 20)}</text>')
    base = top + n * group
    for t in ticks:
        x = left + t * scale
        p.append(f'<line x1="{_n(x)}" y1="{top}" x2="{_n(x)}" y2="{base}" stroke="{GRID}"/>')
        p.append(f'<text x="{_n(x)}" y="{base + 14}" text-anchor="middle">{text(fmt(t))}</text>')
    p.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{base}" stroke="{AXIS}"/>')
    p.append(f'<line x1="{left}" y1="{base}" x2="{left + plot_w}" y2="{base}" stroke="{AXIS}"/>')
    p.append(f'<text x="{left + plot_w / 2:.0f}" y="{base + 32}" text-anchor="middle">{text(value_label, 80)}</text>')
    for i, lab in enumerate(labels):
        y0 = top + i * group
        p.append(f'<text x="{left - 6}" y="{y0 + group / 2 + 4:.0f}" text-anchor="end">{text(lab)}</text>')
        for k, (sname, vs) in enumerate(series):
            v = vs[i]
            num = isinstance(v, (int, float)) and not isinstance(v, bool)
            bw = abs(v) * scale if num else 0
            y = y0 + 4 + k * bh
            p.append(f'<rect x="{left}" y="{y}" width="{_n(bw)}" height="{bh - 3}" fill="{colors[k % 2]}">'
                     f'<title>{text(lab, 40)} {text(sname, 20)} : {text(fmt(v))}</title></rect>')
            p.append(f'<text x="{_n(left + bw + 4)}" y="{y + 11}" font-size="10">{text(fmt(v))}</text>')
    p.append("</svg>")
    return "\n".join(p)


def histogram(title: str, bins: list, *, column: str, desc: str = "") -> str:
    """`bins` : [[borne_basse, borne_haute, effectif], …] (dernière classe fermée à droite)."""
    labels = [f"[{fmt(a)} ; {fmt(b)}{']' if k == len(bins) - 1 else '['}" for k, (a, b, _) in enumerate(bins)]
    total = sum(c for _, _, c in bins)
    return bar(title, labels, [c for _, _, c in bins], value_label="effectif", category_label=f"classes de {column}",
               desc=desc or f"Histogramme de {column} : {total} valeurs réparties en {len(bins)} classes de même largeur.")


def _to_dt(s) -> datetime:
    if isinstance(s, datetime):
        return s
    if isinstance(s, date):
        return datetime(s.year, s.month, s.day)
    return datetime.fromisoformat(str(s))


def _plot_frame(p, left, top, pw, ph, xticks, xlab, yticks, ylab, xpos, ypos):
    base = top + ph
    for t in yticks:
        y = ypos(t)
        p.append(f'<line x1="{left}" y1="{_n(y)}" x2="{left + pw}" y2="{_n(y)}" stroke="{GRID}"/>')
        p.append(f'<text x="{left - 6}" y="{_n(y + 4)}" text-anchor="end">{text(fmt(t))}</text>')
    for t, lab in xticks:
        x = xpos(t)
        p.append(f'<line x1="{_n(x)}" y1="{base}" x2="{_n(x)}" y2="{base + 5}" stroke="{AXIS}"/>')
        p.append(f'<text x="{_n(x)}" y="{base + 18}" text-anchor="middle">{text(lab, 20)}</text>')
    p.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{base}" stroke="{AXIS}"/>')
    p.append(f'<line x1="{left}" y1="{base}" x2="{left + pw}" y2="{base}" stroke="{AXIS}"/>')
    p.append(f'<text x="{left + pw / 2:.0f}" y="{base + 38}" text-anchor="middle">{text(xlab, 80)}</text>')
    p.append(f'<text x="16" y="{top + ph / 2:.0f}" text-anchor="middle" transform="rotate(-90 16 {top + ph / 2:.0f})">'
             f'{text(ylab, 80)}</text>')


def line(title: str, points: list, *, x_label: str, y_label: str, desc: str = "") -> str:
    """Courbe temporelle : `points` = [[date ISO, valeur], …] triés par date (les valeurs None interrompent la courbe)."""
    w, h, left, top, pw, ph = 720, 400, 80, 46, 600, 280
    pts = [(_to_dt(d), v) for d, v in points]
    xs = [d.timestamp() for d, _ in pts]
    ys = [v for _, v in pts if v is not None]
    uid = _uid("line", title, points)
    desc = desc or (f"Courbe de {y_label} selon {x_label} : {len(pts)} points"
                    + (f", du {pts[0][0].date().isoformat()} au {pts[-1][0].date().isoformat()}" if pts else "") + ".")
    p = _open(w, h, title, desc, uid)
    if not pts or not ys:
        p += [f'<text x="{w / 2:.0f}" y="{h / 2:.0f}" text-anchor="middle">aucune donnée</text>', "</svg>"]
        return "\n".join(p)
    x0, x1 = min(xs), max(xs)
    if x0 == x1:
        x0, x1 = x0 - 86400, x1 + 86400
    yt = nice_ticks(min(ys), max(ys), 5)
    y0, y1 = yt[0], yt[-1]
    xpos = lambda t: left + (t - x0) / (x1 - x0) * pw                          # noqa: E731
    ypos = lambda v: top + ph - (v - y0) / ((y1 - y0) or 1) * ph               # noqa: E731
    k = min(6, len(pts))
    idx = sorted({round(i * (len(pts) - 1) / max(k - 1, 1)) for i in range(k)})
    xticks = [(xs[i], pts[i][0].date().isoformat() if pts[i][0].time() == datetime.min.time()
               else pts[i][0].isoformat(timespec="minutes")) for i in idx]
    _plot_frame(p, left, top, pw, ph, xticks, x_label, yt, y_label, xpos, ypos)
    seg = []
    for (d, v), t in zip(pts, xs):
        if v is None:
            if len(seg) > 1:
                p.append(f'<polyline fill="none" stroke="{BLUE}" stroke-width="2" points="{" ".join(seg)}"/>')
            seg = []
            continue
        seg.append(f"{_n(xpos(t))},{_n(ypos(v))}")
    if len(seg) > 1:
        p.append(f'<polyline fill="none" stroke="{BLUE}" stroke-width="2" points="{" ".join(seg)}"/>')
    if len(pts) <= 400:
        for (d, v), t in zip(pts, xs):
            if v is not None:
                p.append(f'<circle cx="{_n(xpos(t))}" cy="{_n(ypos(v))}" r="3" fill="{BLUE}">'
                         f'<title>{text(d.date().isoformat() if d.time() == datetime.min.time() else d.isoformat())} : {text(fmt(v))}</title></circle>')
    p.append("</svg>")
    return "\n".join(p)


def scatter(title: str, points: list, *, x_label: str, y_label: str, desc: str = "") -> str:
    """Nuage de points : `points` = [[x, y], …] (nombres)."""
    w, h, left, top, pw, ph = 720, 460, 80, 46, 600, 340
    uid = _uid("scatter", title, points)
    desc = desc or f"Nuage de {len(points)} points : {y_label} en fonction de {x_label}."
    p = _open(w, h, title, desc, uid)
    if not points:
        p += [f'<text x="{w / 2:.0f}" y="{h / 2:.0f}" text-anchor="middle">aucune donnée</text>', "</svg>"]
        return "\n".join(p)
    xs, ys = [x for x, _ in points], [y for _, y in points]
    xt, yt = nice_ticks(min(xs), max(xs), 6), nice_ticks(min(ys), max(ys), 5)
    xpos = lambda v: left + (v - xt[0]) / ((xt[-1] - xt[0]) or 1) * pw         # noqa: E731
    ypos = lambda v: top + ph - (v - yt[0]) / ((yt[-1] - yt[0]) or 1) * ph     # noqa: E731
    _plot_frame(p, left, top, pw, ph, [(t, fmt(t)) for t in xt], x_label, yt, y_label, xpos, ypos)
    titled = len(points) <= 1000
    for x, y in points:
        tip = f"<title>{text(fmt(x))} ; {text(fmt(y))}</title>" if titled else ""
        p.append(f'<circle cx="{_n(xpos(x))}" cy="{_n(ypos(y))}" r="2.5" fill="{BLUE}" fill-opacity="0.6">{tip}</circle>')
    p.append("</svg>")
    return "\n".join(p)
