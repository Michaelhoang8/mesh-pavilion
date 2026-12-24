"""Draw a gauge the way a machine shop expects it: plan, side view, and a table of every pin."""

from __future__ import annotations

from html import escape
from pathlib import Path

W, H, M = 1189, 841, 24  # an A0-shaped sheet, one unit per millimetre of paper


def draw(part: dict, g: dict, path: Path) -> None:
    x0, y0, x1, y1 = g["plate"]
    wide, tall = x1 - x0, y1 - y0
    ox, oy = g["holes"][0]["at"]
    scale = min(640 / wide, 470 / tall, 8)
    left, top = 90, 150
    X = lambda u: left + (u - x0) * scale  # noqa: E731
    Y = lambda v: top + (y1 - v) * scale  # noqa: E731
    s: list[str] = []
    line = lambda a, b, c, d, k="": s.append(f'<path class="{k}" d="M{a:.2f} {b:.2f}L{c:.2f} {d:.2f}"/>')  # noqa: E731
    text = lambda x, y, t, k="", a="start": s.append(f'<text class="{k}" x="{x:.1f}" y="{y:.1f}" text-anchor="{a}">{escape(str(t))}</text>')  # noqa: E731

    s.append(f'<rect class="thick" x="{M}" y="{M}" width="{W - 2 * M}" height="{H - 2 * M}"/>')
    text(left - 30, 84, f"{part['title']}: gauge for the {g['title'].lower()}", "title")
    text(left - 30, 112, "Tool steel. All sizes in millimetres. Break sharp edges. Plan is seen from above, pins pointing down.", "")
    # Plan, seen from the pin side of the part.
    s.append(f'<rect class="thick" x="{X(x0):.2f}" y="{Y(y1):.2f}" width="{wide * scale:.2f}" height="{tall * scale:.2f}" rx="{min(8, tall / 4) * scale:.1f}"/>')
    letters = {}
    for i, h in enumerate(g["holes"]):
        u, v = h["at"]
        r = h["made"] / 2 * scale
        name = chr(65 + i) if i < 26 else str(i)
        letters[i] = name
        s.append(f'<circle class="thick" cx="{X(u):.2f}" cy="{Y(v):.2f}" r="{r:.2f}"/>')
        line(X(u) - r - 7, Y(v), X(u) + r + 7, Y(v), "centre")
        line(X(u), Y(v) - r - 7, X(u), Y(v) + r + 7, "centre")
        if r > 20:
            text(X(u) + 5, Y(v) - 6, name, "letter")
        elif X(u) + r + 18 > X(x1) - 4:
            text(X(u) - r - 6, Y(v) - r - 4, name, "letter", "end")
        else:
            text(X(u) + r + 5, Y(v) - r - 4, name, "letter")

    def across(a, b, y, value):
        line(X(a), y - 22, X(a), y + 6, "thin")
        line(X(b), y - 22, X(b), y + 6, "thin")
        line(X(a), y, X(b), y, "arrow")
        text((X(a) + X(b)) / 2, y - 6, value, "size", "middle")

    across(x0, x1, Y(y0) + 48, f"{wide:.1f}")
    yy = X(x1) + 40
    line(yy - 22, Y(y1), yy + 6, Y(y1), "thin")
    line(yy - 22, Y(y0), yy + 6, Y(y0), "thin")
    line(yy, Y(y1), yy, Y(y0), "arrow")
    s.append(f'<text class="size" text-anchor="middle" transform="translate({yy - 6:.1f} {(Y(y0) + Y(y1)) / 2:.1f}) rotate(-90)">{tall:.1f}</text>')
    # Side view.
    base = Y(y0) + 90
    s.append(f'<rect class="thick" x="{X(x0):.2f}" y="{base:.2f}" width="{wide * scale:.2f}" height="{g["thick"] * scale:.2f}"/>')
    done = set()
    for h in g["holes"]:
        key = (round(h["at"][0], 2), h["length"], h["made"])
        if key in done:
            continue
        done.add(key)
        r, a, b = h["made"] / 2 * scale, X(h["at"][0]), base + g["thick"] * scale
        s.append(f'<path class="thick" d="M{a - r:.2f} {b:.2f}V{b + h["length"] * scale - 4:.2f}l3 4H{a + r - 3:.2f}l3 -4V{b:.2f}"/>')
    # Pin table.
    tx, ty = 800, 150
    columns = [(0, "Pin"), (112, "X"), (190, "Y"), (272, "Diameter"), (334, "Length")]
    text(tx, ty - 26, f"Measured from pin {letters[0]}", "head")
    for dx, name in columns:
        text(tx + dx, ty, name, "head", "end" if dx else "start")
    line(tx - 4, ty + 9, tx + 338, ty + 9)
    row = 26 if len(g["holes"]) < 14 else 23
    for i, h in enumerate(g["holes"]):
        y = ty + 32 + i * row
        u, v = h["at"][0] - ox, h["at"][1] - oy
        for (dx, _), value in zip(columns, (letters[i], f"{u + 0:.3f}", f"{v + 0:.3f}", f"{h['made']:.3f}", f"{h['length']:.1f}"), strict=True):
            text(tx + dx, y, "0.000" if value == "-0.000" else value, "", "end" if dx else "start")
    tightest = min(h["tolerance"] for h in g["holes"])
    y = ty + 32 + len(g["holes"]) * row + 24
    notes = [
        f"Pin places: within {tightest * 0.05:.3f} of the table.",
        "Pin diameters: +0.005, never under.",
        "Pins square to the plate face.",
    ]
    if not g["loose"]:
        notes.append(f"Pins {letters[0]} and {letters[1]}: expanding, shown closed.")
    for i, n in enumerate(notes):
        text(tx, y + i * 23, n)
    style = (
        "svg{background:#fff}rect,circle,path{fill:none;stroke:#16206b;stroke-width:1}.thick{stroke-width:2.2}"
        ".thin{stroke-width:.8}.centre{stroke-width:.8;stroke-dasharray:9 3 2 3}.arrow{stroke-width:.9;marker-start:url(#a);marker-end:url(#a)}"
        "text{font:15px Archivo,Arial,sans-serif;fill:#16206b}.title{font-size:28px;font-weight:700}.head{font-weight:700}.letter{font-weight:700;font-size:15px}.size{font-size:17px}"
    )
    path.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}"><style>{style}</style>'
        '<defs><marker id="a" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse">'
        '<path d="M0 2L10 5L0 8z" style="fill:#16206b;stroke:none"/></marker></defs>' + "".join(s) + "</svg>\n",
        encoding="utf-8",
    )
