"""The data model as a picture: one SVG file, drawn here so that nobody needs a tool for it (OB-28).

Boxes stand in the columns of the wizard's map. A line leads from an entity to those that belong
to it or point to it. All lines from one entity have its color and share one track, so they can be
followed. Only presentation attributes are used: the wizard's page allows no styles inside a file.
"""

import textwrap
from html import escape

COLUMNS = [
    ("People", ("patient", "organization-user", "caregiver", "organization")),
    ("Devices", ("device", "command")),
    ("Sessions", ("session",)),
    ("Alerts", ("device-alert", "patient-alert")),
    ("Records", ("record",)),
]
COLORS = ["#4646dc", "#b4540a", "#0f766e", "#a21caf", "#15803d", "#be123c", "#0369a1", "#854d0e"]
INK, SOFT, LINE = "#14143c", "#5a5a78", "#b4b4d2"
FONT = "Helvetica, Arial, sans-serif"
WIDTH, GAP, EDGE = 200, 16, 24  # of a box, between two boxes, around the drawing
SLOT, TRACK, FOOT = 14, 10, 12  # between two ends at a box, between two tracks, crow's foot


def draw(title, nodes, links):
    """`nodes`: dicts with key, kind, label and note. `links`: (one, many) pairs of keys."""
    links = list(dict.fromkeys(links))
    columns = [(name, [n for n in nodes if n["kind"] in kinds]) for name, kinds in COLUMNS]
    columns = [(name, found) for name, found in columns if found]
    column = {n["key"]: i for i, (_, found) in enumerate(columns) for n in found}
    order = [n["key"] for _, found in columns for n in found]
    parents = [key for key in order if any(one == key for one, _ in links)]
    color = {key: COLORS[i % len(COLORS)] for i, key in enumerate(parents)}
    children = {key: [many for one, many in links if one == key] for key in parents}

    # A track is a vertical line in the space left of a column. One entity has one there at most.
    def exit_of(key, child):
        """The space where a line leaves its entity: right of it, or left when it leads back."""
        return column[key] + (column[child] > column[key])

    tracks = [[] for _ in range(len(columns) + 1)]
    for key in parents:
        for gutter in {g for c in children[key] for g in (exit_of(key, c), column[c])}:
            tracks[gutter].append(key)
    lanes = [k for k in parents if any(column[c] != exit_of(k, c) for c in children[k])]

    left, x = [], EDGE
    for index in range(len(columns)):
        x += FOOT + TRACK * (len(tracks[index]) + 1) if tracks[index] else 0
        left.append(x)
        x += WIDTH
    x += TRACK * (len(tracks[-1]) + 1) if tracks[-1] else 0
    track_x = [
        {key: start + TRACK * (i + 1) for i, key in enumerate(keys)}
        for keys, start in zip(tracks, [EDGE, *(at + WIDTH for at in left)], strict=True)
    ]
    top = 104 + TRACK * len(lanes)
    lane_y = {key: 100 + TRACK * i for i, key in enumerate(lanes)}

    boxes, ends, bottom = {}, {}, top
    for index, (_, found) in enumerate(columns):
        y = top
        for node in found:
            key = node["key"]
            incoming = [k for k in parents if key in children[k]]
            slots = [("in", k) for k in incoming]
            sides = {exit_of(key, child) - index for child in children.get(key, [])}
            if 0 in sides:
                slots.append(("out", 0))
            words = textwrap.wrap(node["label"], 25)
            height = max(30 + 17 * len(words), SLOT * (len(slots) + 1))
            boxes[key] = (left[index], y, height, words)
            for i, slot in enumerate(slots):
                ends[(key, *slot)] = y + height * (i + 1) / (len(slots) + 1)
            if 1 in sides:
                ends[key, "out", 1] = y + height / 2
            y += height + GAP
        bottom = max(bottom, y - GAP)

    paths = []
    for key in parents:
        path = {}  # one part of a line that two of them share is drawn once
        for child in children[key]:
            gutter, into = exit_of(key, child), column[child]
            side = gutter - column[key]
            start, track = ends[key, "out", side], track_x[gutter][key]
            path[f"M{boxes[key][0] + side * WIDTH} {start:g}H{track}"] = True
            if into != gutter:
                path[f"M{track} {start:g}V{lane_y[key]}H{track_x[into][key]}"] = True
                start, track = lane_y[key], track_x[into][key]
            y, edge = ends[child, "in", key], boxes[child][0]
            path[
                f"M{track} {start:g}V{y:g}H{edge}M{edge} {y - 5:g}"
                f"L{edge - FOOT + 2} {y:g}L{edge} {y + 5:g}"
            ] = True
        paths.append(
            f'<path d="{"".join(path)}" fill="none" stroke="{color[key]}" stroke-width="1.5"/>'
        )

    out = [_text(EDGE, 34, title, 20, INK, bold=True)]
    out.append(
        _text(
            EDGE,
            56,
            "A line leads from one item to the many that belong to it or point to it. "
            "The fields are in the document “Data model”.",
            13,
            SOFT,
        )
    )
    out += [
        _text(at, 84, name, 13, SOFT, bold=True)
        for at, (name, _) in zip(left, columns, strict=True)
    ]
    out += paths
    for _, found in columns:
        for node in found:
            at, y, height, words = boxes[node["key"]]
            stroke = color.get(node["key"], LINE)
            out.append(
                f'<rect x="{at}" y="{y}" width="{WIDTH}" height="{height}" rx="8" fill="#ffffff" '
                f'stroke="{stroke}" stroke-width="1.5"/>'
            )
            first = y + (height - 17 * len(words) - 14) / 2 + 13
            for i, line in enumerate(words):
                out.append(_text(at + 12, first + 17 * i, line, 14, INK, bold=True))
            out.append(_text(at + 12, first + 17 * len(words), node["note"], 12, SOFT))
    width, height = max(x + EDGE, 780), bottom + EDGE
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
        f'height="{height}" role="img" font-family="{FONT}">\n<title>{escape(title)}</title>\n'
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#ffffff"/>\n'
        + "\n".join(out)
        + "\n</svg>\n"
    )


def _text(x, y, text, size, fill, bold=False):
    weight = ' font-weight="600"' if bold else ""
    return (
        f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{fill}"{weight}>{escape(text)}</text>'
    )
