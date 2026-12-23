#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright>=1.49,<2"]
# ///
"""Draw an Excalidraw diagram from a short spec, render it, and list layout problems.

  draw.py NAME.spec.json     write NAME.excalidraw and NAME.png, then check the layout
  draw.py NAME.excalidraw    render and check a file drawn or edited by hand (--refit after an edit)

Excalidraw itself measures the text, binds the arrows and renders, in a headless browser.
The browser may only reach the CDN that serves the pinned library: diagram content stays local.
"""
import argparse
import base64
import json
import math
import sys
from pathlib import Path

LIB = "https://cdn.jsdelivr.net/npm/@excalidraw/excalidraw@0.18.0"
CDN = "https://cdn.jsdelivr.net/"
PAGE = "https://diagram.invalid/"  # never resolved: the browser route below answers it
SOURCE = "excalidraw-diagram"      # marks files this script wrote, so it can spot edited ones

FONTS = {"title": 36, "heading": 24, "body": 18, "small": 14}
# Excalidraw font ids: 5 Excalifont (hand-drawn), 6 Nunito, 3 Cascadia (monospace).
LOOKS = {"clean": {"font": 6, "roughness": 0}, "sketch": {"font": 5, "roughness": 1}}
MONO = 3
ARROW_FONT = 15
ROUND = {"type": 3, "value": 14}
SHAPES = {"box": "rectangle", "ellipse": "ellipse", "diamond": "diamond", "code": "rectangle",
          "dot": "ellipse", "zone": "rectangle"}
SIDES = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}
PLACES = ("at", "right_of", "left_of", "below", "above")
ITEM_KEYS = {"id", "kind", "text", "tone", "font", "wrap", "size", "gap", "align", "shift", "around",
             "dashed", *PLACES}
ARROW_KEYS = {"from", "to", "text", "tone", "route", "via", "dashed", "head", "weight"}

HTML = """<!doctype html><meta charset="utf-8"><body><script type="module">
window.EXCALIDRAW_ASSET_PATH = "%(lib)s/dist/prod/";
try {
  const X = await import("%(lib)s/+esm");
  const opts = (s) => ({ elements: s.elements, files: s.files || {}, exportPadding: 40, appState: {
    viewBackgroundColor: "#ffffff", ...s.appState, exportBackground: true, exportWithDarkMode: false } });

  // An exported SVG carries exactly the font faces its text needs. Putting it in the page
  // loads them, so measuring and canvas rendering use the real fonts for any script.
  const loadFonts = async (scene) => {
    const svg = await X.exportToSvg(opts(scene));
    svg.style.cssText = "position:absolute;visibility:hidden";
    document.body.append(svg);
    await Promise.all([...document.fonts].map((f) => f.load()));
    return svg;
  };
  const textEl = (t, text) => X.convertToExcalidrawElements(
    [{ type: "text", x: 0, y: 0, text, fontSize: t.size, fontFamily: t.family }])[0];

  window.measure = async (texts) => {
    if (!texts.length) return [];
    await loadFonts({ elements: texts.map((t) => textEl(t, t.text)) });
    return texts.map((t) => {
      const lines = [];
      for (const line of t.text.split("\\n")) {
        let run = "";
        for (const word of t.wrap ? line.split(" ") : [line]) {
          const next = run ? run + " " + word : word;
          if (run && textEl(t, next).width > t.wrap) { lines.push(run); run = word; } else run = next;
        }
        lines.push(run);
      }
      const el = textEl(t, lines.join("\\n"));
      return { text: el.text, w: el.width, h: el.height };
    });
  };

  window.build = (skeleton, appState) => JSON.parse(X.serializeAsJSON(
    X.convertToExcalidrawElements(skeleton, { regenerateIds: false }), appState, {}, "local"));

  window.refit = async (elements) => {
    for (const e of elements) if (e.type === "text" && e.originalText) e.text = e.originalText;
    await loadFonts({ elements: elements.filter((e) => !e.isDeleted) });
    return X.restoreElements(elements, null, { refreshDimensions: true, repairBindings: true });
  };

  window.render = async (scene, scale) => {
    scene.elements = scene.elements.filter((e) => !e.isDeleted);
    const svg = await loadFonts(scene);
    const [w, h] = ["width", "height"].map((k) => parseFloat(svg.getAttribute(k)));
    const fit = Math.min(scale, 8000 / Math.max(w, h));
    const blob = await X.exportToBlob({ ...opts(scene), mimeType: "image/png",
      getDimensions: (cw, ch) => ({ width: cw * fit, height: ch * fit, scale: fit }) });
    const url = await new Promise((done) => {
      const r = new FileReader(); r.onload = () => done(r.result); r.readAsDataURL(blob); });
    svg.removeAttribute("style");
    return { png: url.split(",")[1], svg: svg.outerHTML, w, h };
  };
  window.ready = "ok";
} catch (e) { window.ready = "error: " + e.message; }
</script>""" % {"lib": LIB}


class SpecError(Exception):
    pass


# ---------- layout: spec -> Excalidraw element skeletons ----------

class Box:
    """A placed item: top-left corner, size, and an outline to clip arrows against."""

    def __init__(self, x, y, w, h, shape="rectangle"):
        self.x, self.y, self.w, self.h, self.shape = x, y, w, h, shape

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2

    def contains(self, px, py, inset=0.0):
        a, b = self.w / 2 - inset, self.h / 2 - inset
        if a <= 0 or b <= 0:
            return False
        u, v = abs(px - self.cx) / a, abs(py - self.cy) / b
        return {"ellipse": u * u + v * v, "diamond": u + v}.get(self.shape, max(u, v)) < 1

    def holds(self, other, slack=1):
        return (self.x - slack <= other.x and self.y - slack <= other.y
                and self.x + self.w + slack >= other.x + other.w
                and self.y + self.h + slack >= other.y + other.h)

    def overlap(self, other):
        """Depth of the bounding-box overlap; 0 or less means the boxes are apart."""
        return min(min(self.x + self.w, other.x + other.w) - max(self.x, other.x),
                   min(self.y + self.h, other.y + other.h) - max(self.y, other.y))

    def side(self, name, gap):
        dx, dy = SIDES[name]
        return (self.cx + dx * (self.w / 2 + gap), self.cy + dy * (self.h / 2 + gap))


def union(boxes):
    x, y = min(b.x for b in boxes), min(b.y for b in boxes)
    return Box(x, y, max(b.x + b.w for b in boxes) - x, max(b.y + b.h for b in boxes) - y)


def as_list(value):
    return value if isinstance(value, list) else [value]


def is_pair(value):
    return isinstance(value, list) and len(value) == 2 and all(
        isinstance(n, (int, float)) and not isinstance(n, bool) for n in value)


def one_of(value, allowed):
    return isinstance(value, (str, int)) and value in allowed


def validate(spec, palette):
    """Return the items by id. Collects every mistake, so one run is enough to fix them all."""
    if not isinstance(spec, dict) or not isinstance(spec.get("items"), list) or not spec["items"]:
        raise SpecError('the spec needs an object with a non-empty "items" list')
    bad, items = [], {}
    if unknown := set(spec) - {"look", "items", "arrows"}:
        bad.append(f"unknown top-level keys {sorted(unknown)}")
    if not one_of(spec.get("look", "clean"), LOOKS):
        bad.append(f'"look" must be one of {sorted(LOOKS)}')
    for n, item in enumerate(spec["items"]):
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or ":" in item["id"]:
            bad.append(f'items[{n}]: needs a string "id" without ":"')
            continue
        name = item["id"]
        if name in items:
            bad.append(f"{name}: duplicate id")
        items[name] = item
    arrows = spec.get("arrows", [])
    if not isinstance(arrows, list):
        bad.append('"arrows" must be a list')
        arrows = []
    tones = palette["tones"]
    for name, item in items.items():
        kind = item.get("kind", "box")
        if unknown := set(item) - ITEM_KEYS:
            bad.append(f"{name}: unknown keys {sorted(unknown)}")
        if not one_of(kind, [*SHAPES, "text"]):
            bad.append(f'{name}: "kind" must be one of {sorted([*SHAPES, "text"])}')
        if not isinstance(item.get("text", ""), str):
            bad.append(f'{name}: "text" must be a string')
        elif kind in ("text", "code") and not item.get("text", "").strip():
            bad.append(f'{name}: a {kind} item needs "text"')
        elif kind == "dot" and item.get("text"):
            bad.append(f"{name}: a dot has no text; put a text item beside it")
        if not one_of(item.get("tone", "plain"), [*tones, "muted"] if kind == "text" else tones):
            bad.append(f'{name}: "tone" must be one of {sorted(tones)} (or "muted" for text)')
        font = item.get("font", "body")
        if not one_of(font, FONTS) and not (is_pair([font, 0]) and font > 0):
            bad.append(f'{name}: "font" must be a number or one of {sorted(FONTS)}')
        if "wrap" in item and not (is_pair([item["wrap"], 0]) and item["wrap"] > 0):
            bad.append(f'{name}: "wrap" must be a width in pixels')
        if "gap" in item and not is_pair([item["gap"], 0]):
            bad.append(f'{name}: "gap" must be a number')
        if not one_of(item.get("align", "center"), ("start", "center", "end")):
            bad.append(f'{name}: "align" must be start, center or end')
        for key in ("at", "shift", "size"):
            if key in item and not (is_pair(item[key]) and (key != "size" or min(item[key]) > 0)):
                bad.append(f'{name}: "{key}" must be two {"positive " if key == "size" else ""}numbers')
        places = [k for k in (*PLACES, "around") if k in item]
        if kind == "zone" and places != ["around"]:
            bad.append(f'{name}: a zone is placed only by "around": [ids]')
        elif kind != "zone" and ("around" in places or len(places) > 1):
            bad.append(f"{name}: use one of {list(PLACES)}, found {places}")
        for key in places:
            refs = [] if key == "at" else as_list(item[key])
            if key != "at" and not refs:
                bad.append(f'{name}: "{key}" is empty')
            bad += [f'{name}: "{key}" names unknown id {ref!r}' for ref in refs
                    if not isinstance(ref, str) or ref not in items]
    first = next((n for n, i in items.items() if i.get("kind") != "zone"), None)
    needs = {}
    for name, item in items.items():
        places = [k for k in (*PLACES, "around") if k in item]
        if not places and name != first and item.get("kind") != "zone":
            bad.append(f"{name}: has no position; add one of {list(PLACES)}")
        needs[name] = {ref for k in places if k != "at" for ref in as_list(item[k])
                       if isinstance(ref, str) and ref in items}
    while ready := {name for name, refs in needs.items() if not refs & needs.keys()}:
        needs = {name: refs for name, refs in needs.items() if name not in ready}
    if needs:
        bad.append(f"these items are placed in a loop, or behind one: {sorted(needs)}")
    for n, arrow in enumerate(arrows):
        where = f"arrows[{n}]"
        if not isinstance(arrow, dict):
            bad.append(f"{where}: must be an object")
            continue
        where += f" {arrow.get('from')} -> {arrow.get('to')}"
        if unknown := set(arrow) - ARROW_KEYS:
            bad.append(f"{where}: unknown keys {sorted(unknown)}")
        for end in ("from", "to"):
            ref, _, side = str(arrow.get(end)).partition(":")
            if ref not in items:
                bad.append(f'{where}: "{end}" names unknown id {ref!r}')
            if side and side not in SIDES:
                bad.append(f'{where}: side must be one of {sorted(SIDES)}, found {side!r}')
        for key, allowed in (("route", ("straight", "elbow")), ("head", ("end", "both", "none"))):
            if not one_of(arrow.get(key, allowed[0]), allowed):
                bad.append(f'{where}: "{key}" must be one of {list(allowed)}')
        if not one_of(arrow.get("tone", "plain"), tones):
            bad.append(f'{where}: "tone" must be one of {sorted(tones)}')
        if not one_of(arrow.get("weight", 2), (1, 2, 4)):
            bad.append(f'{where}: "weight" must be 1, 2 or 4')
        if not isinstance(arrow.get("text", ""), str):
            bad.append(f'{where}: "text" must be a string')
        via = arrow.get("via", [])
        if not isinstance(via, list) or not all(map(is_pair, via)):
            bad.append(f'{where}: "via" must be a list of [x, y] points')
        elif str(arrow.get("from")).split(":")[0] == str(arrow.get("to")).split(":")[0] and not via:
            bad.append(f'{where}: a self-loop needs "via" points')
    if bad:
        raise SpecError("\n".join(bad))
    return items


def font_size(item):
    default = {"code": 15, "zone": "small"}.get(item.get("kind"), "body")
    font = item.get("font", default)
    return FONTS.get(font, font)


def natural_size(item, text):
    """Size that fits the measured text, given how much of each shape is usable for a label."""
    kind = item.get("kind", "box")
    w, h = (text["w"], text["h"]) if text else (0, 0)
    if kind == "text":
        return w, h
    if kind == "dot":
        return 14, 14
    if kind == "code":
        return w + 36, h + 32
    if kind == "ellipse":
        return max(110, (w + 28) * math.sqrt(2)), max(64, (h + 18) * math.sqrt(2))
    if kind == "diamond":
        return max(130, 2 * (w + 24)), max(90, 2 * (h + 16))
    return max(120, w + 44), max(60, h + 32)


def place(items, texts):
    """Resolve positions in dependency order. `validate` made sure that every item can be placed."""
    boxes, waiting = {}, dict(items)
    while waiting:
        for name, item in list(waiting.items()):
            key = next((k for k in (*PLACES, "around") if k in item), "at")
            refs = [] if key == "at" else as_list(item[key])
            if any(ref not in boxes for ref in refs):
                continue
            if key == "around":
                inner, pad = union([boxes[r] for r in refs]), 28
                title = texts.get(name)
                top = pad + (title["h"] + 12 if title else 0)
                w = max(inner.w + 2 * pad, title["w"] + 2 * pad if title else 0)
                boxes[name] = Box(inner.x - pad, inner.y - top, w, inner.h + top + pad)
            else:
                w, h = item.get("size") or natural_size(item, texts.get(name))
                x, y = item.get("at", (0, 0))
                if refs:
                    ref, gap = union([boxes[r] for r in refs]), item.get("gap", 100)
                    t = {"start": 0, "center": 0.5, "end": 1}[item.get("align", "center")]
                    x, y = ref.x + (ref.w - w) * t, ref.y + (ref.h - h) * t
                    if key == "right_of":
                        x = ref.x + ref.w + gap
                    elif key == "left_of":
                        x = ref.x - w - gap
                    elif key == "below":
                        y = ref.y + ref.h + gap
                    else:
                        y = ref.y - h - gap
                dx, dy = item.get("shift", (0, 0))
                kind = SHAPES.get(item.get("kind", "box"), "rectangle")
                boxes[name] = Box(x + dx, y + dy, w, h, kind)
            del waiting[name]
    return boxes


def clip(box, inside, outside, gap):
    """Point where the segment leaves the box, moved `gap` further along it."""
    lo, hi = 0.0, 1.0
    if not box.contains(*inside) or box.contains(*outside):
        return inside
    for _ in range(30):
        mid = (lo + hi) / 2
        p = [a + (b - a) * mid for a, b in zip(inside, outside)]
        lo, hi = (mid, hi) if box.contains(*p) else (lo, mid)
    t = min(1, hi + gap / max(1, math.dist(inside, outside)))
    return tuple(a + (b - a) * t for a, b in zip(inside, outside))


def aim(a, b, offset):
    """Centre-to-centre line, straightened when the boxes face each other."""
    p, q, straight = [a.cx, a.cy], [b.cx, b.cy], None
    spans = ((a.x, a.w, b.x, b.w), (a.y, a.h, b.y, b.h))
    for axis, (lo_a, len_a, lo_b, len_b) in enumerate(spans):
        lo, hi = max(lo_a, lo_b), min(lo_a + len_a, lo_b + len_b)
        start_a, depth_a, start_b, depth_b = spans[1 - axis]
        apart = start_a + depth_a <= start_b or start_b + depth_b <= start_a
        small = p[axis] if len_a < len_b else q[axis]
        # The line runs through the smaller item's centre, so only the larger one must be a box:
        # a box can be met anywhere along its side, a round or pointed shape only near its centre.
        boxy = (b if len_a < len_b else a).shape == "rectangle" and lo + 16 <= small <= hi - 16
        if apart and hi > lo and (boxy or abs(q[axis] - p[axis]) < 0.5 * min(len_a, len_b)):
            p[axis] = q[axis] = min(max(small, lo), hi)
            straight = axis
    if offset:
        length = math.dist(p, q) or 1
        nx, ny = -(q[1] - p[1]) / length * offset, (q[0] - p[0]) / length * offset
        p, q = [p[0] + nx, p[1] + ny], [q[0] + nx, q[1] + ny]
    return tuple(p), tuple(q), straight


def sides_for(a, b, side_a, side_b):
    if not side_a or not side_b:
        across = max(b.x - a.x - a.w, a.x - b.x - b.w) >= max(b.y - a.y - a.h, a.y - b.y - b.h)
        if across:
            auto = ("right", "left") if b.cx >= a.cx else ("left", "right")
        else:
            auto = ("bottom", "top") if b.cy >= a.cy else ("top", "bottom")
        side_a, side_b = side_a or auto[0], side_b or auto[1]
    return side_a, side_b


def elbow(a, b, side_a, side_b, gap_a, gap_b, bus):
    p, q = a.side(side_a, gap_a), b.side(side_b, gap_b)
    flat_a, flat_b = SIDES[side_a][0] != 0, SIDES[side_b][0] != 0
    if flat_a != flat_b:
        mid = [(q[0], p[1])] if flat_a else [(p[0], q[1])]
    else:
        axis = 0 if flat_a else 1
        if side_a == side_b:  # a U-turn, outside both boxes
            turn = max(p[axis], q[axis]) + 40 if sum(SIDES[side_a]) > 0 else min(p[axis], q[axis]) - 40
        else:
            turn = (p[axis] + q[axis]) / 2 if bus is None else bus
        mid = [(turn, p[1]), (turn, q[1])] if axis == 0 else [(p[0], turn), (q[0], turn)]
    points = [p, *mid, q]
    return [pt for i, pt in enumerate(points) if i == 0 or math.dist(pt, points[i - 1]) > 0.5]


def ends_of(arrow, boxes):
    (na, _, side_a), (nb, _, side_b) = (arrow[k].partition(":") for k in ("from", "to"))
    a, b = boxes[na], boxes[nb]
    if arrow.get("route") == "elbow" and not arrow.get("via"):
        side_a, side_b = sides_for(a, b, side_a, side_b)
    return na, nb, a, b, side_a, side_b


def bus_for(arrow, arrows, boxes):
    """Elbows that share an end turn at one line, halfway to the nearest of the other ends."""
    na, nb, a, b, side_a, side_b = ends_of(arrow, boxes)
    axis = 0 if SIDES[side_a][0] else 1
    best = None
    for near, far in ((0, 1), (1, 0)):
        me, my_side = (na, nb)[near], (side_a, side_b)[near]
        root, reach = (a, b)[near].side(my_side, 0)[axis], []
        for other in arrows:
            if other.get("route") == "elbow" and not other.get("via"):
                o = ends_of(other, boxes)
                if o[near] == me and o[4 + near] == my_side and o[4 + far] == (side_a, side_b)[far]:
                    reach.append(o[2 + far].side(o[4 + far], 0)[axis] - root)
        if len(reach) > 1 and best is None:
            best = root + min(reach, key=abs) / 2
    return best


def route(arrow, arrows, boxes, offset):
    _, _, a, b, side_a, side_b = ends_of(arrow, boxes)
    gap_a, gap_b = 5, 5 if arrow.get("head") == "none" else 7
    if arrow.get("head") == "none":  # a plain line joins its ends, as on a timeline
        gap_a = gap_b = 1
    via = [tuple(p) for p in arrow.get("via", [])]
    if arrow.get("route") == "elbow" and not via:
        return elbow(a, b, side_a, side_b, gap_a, gap_b, bus_for(arrow, arrows, boxes))
    p, q, straight = aim(a, b, offset if not via else 0)

    def anchor(box, side, gap, aimed):
        if not side:
            return aimed
        point = list(box.side(side, gap))
        if straight is not None and not via and SIDES[side][straight] == 0 and box.shape == "rectangle":
            point[straight] = aimed[straight]
        return tuple(point)

    p, q = anchor(a, side_a, gap_a, p), anchor(b, side_b, gap_b, q)
    chain = [p, *via, q]
    if not side_a:
        chain[0] = clip(a, p, chain[1], gap_a)
    if not side_b:
        chain[-1] = clip(b, q, chain[-2], gap_b)
    return chain


def skeletons(spec, items, boxes, texts, palette):
    look = LOOKS[spec.get("look", "clean")]
    ink, out = palette["ink"], []

    def base(name, box):
        return {"id": name, "x": box.x, "y": box.y, "width": box.w, "height": box.h,
                "roughness": look["roughness"], "fillStyle": "solid", "strokeWidth": 2}

    def words(name, content, x, y, size, color, **extra):
        return {"type": "text", "id": name, "x": x, "y": y, "text": content, "fontSize": size,
                "fontFamily": look["font"], "strokeColor": color, **extra}

    # Bigger zones first, so nested ones stay visible.
    # Generated ids contain ":", which item ids may not, so the two never collide.
    zones = sorted((n for n, i in items.items() if i.get("kind") == "zone"),
                   key=lambda n: -boxes[n].w * boxes[n].h)
    for name in zones + [n for n in items if n not in zones]:
        item, box, kind = items[name], boxes[name], items[name].get("kind", "box")
        tone = palette["tones"].get(item.get("tone", "gray" if kind == "zone" else "plain"))
        size, text = font_size(item), item.get("text", "")
        if kind == "text":
            color = ink if "tone" not in item else palette["muted"] if item["tone"] == "muted" else tone["stroke"]
            out.append(words(name, texts[name]["text"], box.x, box.y, size, color))
            continue
        el = {**base(name, box), "type": SHAPES[kind], "strokeColor": tone["stroke"],
              "backgroundColor": tone["fill"]}
        if item.get("dashed"):
            el["strokeStyle"] = "dashed"
        if kind == "zone":
            depth = sum(boxes[z].holds(box) for z in zones if z != name)
            el.update(backgroundColor=palette["canvas" if depth % 2 else "zone"], strokeWidth=1, roundness=ROUND)
        elif kind == "dot":
            el["backgroundColor"] = tone["stroke"]
        elif kind == "code":
            el.update(strokeColor=palette["code"]["fill"], backgroundColor=palette["code"]["fill"], roughness=0)
        elif kind == "box":
            el["roundness"] = ROUND
        out.append(el)
        if kind == "zone" and text:
            el["groupIds"] = [f"{name}:group"]  # so the title moves with its zone
            out.append(words(f"{name}:title", texts[name]["text"], box.x + 28, box.y + 20, size, tone["stroke"],
                             groupIds=el["groupIds"]))
        elif kind == "code":
            # Free text keeps indentation and line breaks exactly; a bound label would rewrap them.
            out.append({**words(f"{name}:text", text, box.x + 18, box.y + 16, size, palette["code"]["text"]),
                        "fontFamily": MONO, "groupIds": [f"{name}:group"]})
            el["groupIds"] = [f"{name}:group"]
        elif text:
            el["label"] = {"id": f"{name}:label", "text": text, "fontSize": size, "strokeColor": ink,
                           "fontFamily": look["font"], "roughness": look["roughness"]}

    arrows = spec.get("arrows", [])
    pairs = [tuple(sorted(a[k].split(":")[0] for k in ("from", "to"))) for a in arrows]
    direct = [a.get("route") != "elbow" and not a.get("via") and ":" not in a["from"] + a["to"] for a in arrows]
    for n, arrow in enumerate(arrows):
        # Arrows that join the same two items run side by side instead of on top of each other.
        same = [m for m, pair in enumerate(pairs) if pair == pairs[n] and direct[m]]
        offset = 0
        if direct[n] and len(same) > 1:
            a, b = (boxes[name] for name in pairs[n])
            step, room = 36, min(a.h, b.h) - 16
            if abs(b.cy - a.cy) > abs(b.cx - a.cx):  # vertical: labels sit beside each other
                step = max([36] + [texts[f"arrow:{m}"]["w"] + 24 for m in same if f"arrow:{m}" in texts])
                room = min(a.w, b.w) - 24
            offset = (same.index(n) - (len(same) - 1) / 2) * min(step, max(room, 12) / (len(same) - 1))
        if arrow["from"].split(":")[0] != pairs[n][0]:
            offset = -offset
        points = route(arrow, arrows, boxes, offset)
        (x0, y0), stroke = points[0], palette["tones"][arrow.get("tone", "plain")]["stroke"]
        xs, ys = zip(*points)
        el = {"type": "arrow", "id": f"arrow:{n}", "x": x0, "y": y0, "width": max(xs) - min(xs),
              "height": max(ys) - min(ys), "points": [[x - x0, y - y0] for x, y in points],
              "strokeColor": stroke, "strokeWidth": arrow.get("weight", 2), "roughness": look["roughness"],
              "startArrowhead": "arrow" if arrow.get("head") == "both" else None,
              "endArrowhead": None if arrow.get("head") == "none" else "arrow",
              "strokeStyle": "dashed" if arrow.get("dashed") else "solid"}
        for end, key in (("start", "from"), ("end", "to")):
            ref = arrow[key].split(":")[0]
            el[end] = {"id": ref}
            if items[ref].get("kind") == "text":
                el[end].update(type="text", text=texts[ref]["text"])
        if arrow.get("text"):
            el["label"] = {"id": f"arrow:{n}:label", "text": arrow["text"], "fontSize": ARROW_FONT,
                           "fontFamily": look["font"], "strokeColor": ink}
        out.append(el)
    return out


# ---------- checks: final elements -> layout problems ----------

def segments_cross(p, q, r, s):
    def turn(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return turn(p, q, r) * turn(p, q, s) < 0 and turn(r, s, p) * turn(r, s, q) < 0


def check(elements):
    els = [e for e in elements if not e.get("isDeleted")]
    by_id = {e["id"]: e for e in els}
    box = {e["id"]: Box(e["x"], e["y"], e.get("width", 0), e.get("height", 0), e["type"]) for e in els}
    for e in els:
        if e["type"] in ("arrow", "line") and e.get("points"):  # x, y is where a line starts, not its corner
            box[e["id"]] = union([Box(e["x"] + px, e["y"] + py, 0, 0) for px, py in e["points"]])
    texts = [e for e in els if e["type"] == "text"]
    shapes = [e for e in els if e["type"] in ("rectangle", "ellipse", "diamond", "image")]
    lines = [e for e in els if e["type"] in ("arrow", "line") and len(e.get("points") or []) > 1]
    owner = {t["id"]: t.get("containerId") for t in texts}
    for t in texts:  # a code block or titled zone is a shape grouped with its text
        if not owner[t["id"]] and t.get("groupIds"):
            owner[t["id"]] = next((s["id"] for s in shapes if s.get("groupIds") == t["groupIds"]
                                   and box[s["id"]].holds(box[t["id"]])), None)
    # A shape drawn around other things is a background: arrows and text may enter it.
    backgrounds = {s["id"] for s in shapes for o in shapes + texts
                   if o is not s and owner.get(o["id"]) != s["id"] and box[s["id"]].holds(box[o["id"]])}
    solid = {s["id"] for s in shapes} - backgrounds  # reported as the shape, not again as its text
    found = []

    def label(el):
        text = el.get("text") or next((t["text"] for t in texts if owner[t["id"]] == el["id"]), "")
        text = " ".join(text.split())
        return f'{el["id"]} "{text[:28]}{"…" if len(text) > 28 else ""}"' if text else el["id"]

    for i, a in enumerate(shapes):
        for b in shapes[i + 1:]:
            A, B = box[a["id"]], box[b["id"]]
            if A.overlap(B) > 2 and not A.holds(B) and not B.holds(A):
                found.append(f"{label(a)} overlaps {label(b)}")
    for i, a in enumerate(texts):
        A = box[a["id"]]
        for b in texts[i + 1:]:
            if A.overlap(box[b["id"]]) > 3:
                found.append(f"text {label(a)} overlaps text {label(b)}")
        for s in shapes:
            S = box[s["id"]]
            if owner[a["id"]] == s["id"]:
                if not S.holds(A):
                    found.append(f"text {label(a)} spills out of its shape: widen the shape, or --refit an edited drawing")
            elif A.overlap(S) > 3 and (not S.holds(A) or by_id.get(owner[a["id"]], {}).get("type") == "arrow"
                                       and s["id"] not in backgrounds):
                found.append(f"text {label(a)} runs into {label(s)}")
        original = a.get("originalText") or a["text"]
        if "".join(a["text"].split()) != "".join(original.split()):
            found.append(f"text {label(a)} differs from its originalText: set both to the new label, then --refit")
        elif set(a["text"].split()) - set(original.split()):
            found.append(f"text {label(a)} breaks inside a word: widen its shape")

    paths, loose = {}, []
    for e in lines:
        pts = [(e["x"] + p[0], e["y"] + p[1]) for p in e["points"]]
        paths[e["id"]] = pts
        ends = {(e.get(k) or {}).get("elementId") for k in ("startBinding", "endBinding")} - {None}
        if missing := ends - set(by_id):
            found.append(f"{label(e)} is bound to missing {sorted(missing)}")
        if any(e["id"] not in {b["id"] for b in by_id[end].get("boundElements") or []} for end in ends & set(by_id)):
            loose.append(e["id"])
        if e["type"] == "arrow" and len(ends) == 0:
            found.append(f"{label(e)} is attached to nothing")
        length = sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))
        if e["type"] == "arrow" and e.get("endArrowhead") and length < 24:
            found.append(f"{label(e)} is only {length:.0f}px long")
        for t in texts:
            if owner[t["id"]] == e["id"]:
                flat = abs(pts[-1][0] - pts[0][0]) >= abs(pts[-1][1] - pts[0][1])
                span = box[t["id"]].w if flat else box[t["id"]].h
                if span > length - (48 if e.get("endArrowhead") else 30):  # the head needs its own room
                    found.append(f"label {label(t)} covers its arrow: widen the gap or shorten the label")
        dots = [(p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n) for p, q in zip(pts, pts[1:])
                for n in [max(1, int(math.dist(p, q) // 4))] for k in range(n + 1)]
        for o in shapes + texts:
            if o["id"] in ends | backgrounds or owner.get(o["id"]) in ends | {e["id"]} | solid:
                continue
            if e["type"] == "line" and o["type"] == "ellipse" and o["width"] <= 24:
                continue  # marker dots sit on lines
            if sum(box[o["id"]].contains(*d, inset=3) for d in dots) > 1:
                found.append(f"{label(e)} runs through {label(o)}")
    if loose:
        found.append(f"{', '.join(loose)} will stay behind when a shape is dragged, because the shape does not "
                     "list the arrow: --refit repairs this")
    ids = list(paths)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if any(segments_cross(p, q, r, s) for p, q in zip(paths[a], paths[a][1:])
                   for r, s in zip(paths[b], paths[b][1:])):
                found.append(f"{label(by_id[a])} crosses {label(by_id[b])}")
    if texts:
        whole = union(list(box.values()))
        small = min(texts, key=lambda t: t["fontSize"])
        seen = small["fontSize"] * min(1, 1600 / max(whole.w, whole.h))
        if seen < 9:
            found.append(f"the drawing is {whole.w:.0f}x{whole.h:.0f}: text {label(small)} shrinks to "
                         f"{seen:.0f}px when shown 1600px wide. Close empty gaps, stack it the other way, or split it")
    return found


# ---------- browser ----------

class Browser:
    def __enter__(self):
        try:
            from playwright.sync_api import Error, sync_playwright
        except ImportError:
            sys.exit("error: Playwright is missing. Run this script with uv: uv run --script draw.py ...")
        self.manager = sync_playwright()
        play = self.manager.__enter__()
        try:
            try:
                browser = play.chromium.launch(channel="chrome")
            except Error:
                browser = play.chromium.launch()
        except Error:
            from importlib.metadata import version
            self.manager.__exit__(None, None, None)
            sys.exit("error: no Chrome or Chromium found. Install one with:\n"
                     f"  uvx playwright@{version('playwright')} install chromium")
        self.page = browser.new_page()
        self.failed = []
        self.page.on("requestfailed", lambda r: self.failed.append(r.url))
        self.page.route("**/*", self.gate)
        try:
            self.page.goto(PAGE)
            self.page.wait_for_function("window.ready", timeout=60_000)
            state = self.page.evaluate("window.ready")
        except Error as err:
            state = f"error: {err.message.splitlines()[0]}"
        if state != "ok":
            self.__exit__(None, None, None)
            sys.exit(f"error: Excalidraw did not load from {CDN} ({state})\n"
                     "The renderer needs network access to that host. "
                     f"Failed requests: {self.failed[:3] or 'none'}")
        return self

    @staticmethod
    def gate(route):
        url = route.request.url
        if url == PAGE:
            route.fulfill(body=HTML, content_type="text/html")
        elif url.startswith((CDN, "data:", "blob:")):
            route.continue_()
        else:
            route.abort()

    def call(self, name, *args):
        return self.page.evaluate(f"(args) => window.{name}(...args)", list(args))

    def __exit__(self, *exc):
        self.manager.__exit__(*exc)


def draw(spec, items, palette, browser):
    look = LOOKS[spec.get("look", "clean")]
    named = [n for n, i in items.items() if i.get("text")]
    labels = {f"arrow:{n}": a["text"] for n, a in enumerate(spec.get("arrows", [])) if a.get("text")}

    def wrap(item):
        kind = item.get("kind", "box")
        if "\n" in item["text"] and "wrap" not in item:
            return 0  # the author chose the line breaks
        ems = {"text": 30, "box": 13, "ellipse": 11, "diamond": 8}.get(kind)
        return item.get("wrap", font_size(item) * ems) if ems else 0

    texts = dict(zip([*named, *labels], browser.call("measure", [
        {"text": items[n]["text"], "size": font_size(items[n]),
         "family": MONO if items[n].get("kind") == "code" else look["font"],
         "wrap": wrap(items[n])} for n in named] + [
        {"text": t, "size": ARROW_FONT, "family": look["font"], "wrap": 0} for t in labels.values()])))
    boxes = place(items, texts)
    parts = skeletons(spec, items, boxes, texts, palette)
    scene = browser.call("build", parts, {"viewBackgroundColor": palette["canvas"]})
    scene["source"] = SOURCE
    return scene


def agree(el):
    return "".join(el["text"].split()) == "".join((el.get("originalText") or el["text"]).split())


def refit(elements, browser):
    """Rewrap and resize labels after an edit, centre them again, and repair arrow bindings."""
    if odd := [e["id"] for e in elements if e["type"] == "text" and not agree(e)]:
        raise SpecError(f'"text" and "originalText" differ in {odd}: set both to the new label')
    elements = browser.call("refit", elements)
    by_id = {e["id"]: e for e in elements}
    for e in elements:
        holder = by_id.get(e.get("containerId"))
        if holder and holder["type"] != "arrow":
            if e["textAlign"] == "center":
                e["x"] = holder["x"] + (holder["width"] - e["width"]) / 2
            if e["verticalAlign"] == "middle":
                e["y"] = holder["y"] + (holder["height"] - e["height"]) / 2
        for key in ("startBinding", "endBinding"):
            shape = by_id.get((e.get(key) or {}).get("elementId"))
            if shape and e["id"] not in {b["id"] for b in shape.get("boundElements") or []}:
                shape["boundElements"] = [*(shape.get("boundElements") or []), {"id": e["id"], "type": "arrow"}]
    return elements


def measured(elements, browser):
    """Copies whose text boxes have their real size: a hand-edited file may store an old one."""
    texts = [e for e in elements if e["type"] == "text" and e["text"].strip() and not e.get("isDeleted")]
    sizes = browser.call("measure", [{"text": e["text"], "size": e["fontSize"], "family": e["fontFamily"],
                                      "wrap": 0} for e in texts])
    real = {}
    for e, size in zip(texts, sizes):
        shift = {"left": 0, "center": 0.5, "right": 1}.get(e.get("textAlign"), 0)
        drop = {"top": 0, "middle": 0.5, "bottom": 1}.get(e.get("verticalAlign"), 0)
        h = (e["text"].count("\n") + 1) * e["fontSize"] * e["lineHeight"] if e.get("lineHeight") else size["h"]
        real[e["id"]] = {**e, "x": e["x"] + (e["width"] - size["w"]) * shift, "width": size["w"],
                         "y": e["y"] + (e["height"] - h) * drop, "height": h}
    return [real.get(e["id"], e) for e in elements]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", type=Path, help="NAME.spec.json or NAME.excalidraw")
    ap.add_argument("--svg", action="store_true", help="also write NAME.svg")
    ap.add_argument("--scale", type=float, default=2, help="PNG pixels per drawing unit (default 2)")
    ap.add_argument("--palette", type=Path, help="JSON file whose keys override the default palette")
    ap.add_argument("--refit", action="store_true",
                    help="after editing NAME.excalidraw: rewrap and resize its labels, repair its arrow bindings")
    ap.add_argument("--force", action="store_true", help="replace a drawing this script did not write")
    args = ap.parse_args()

    def load(path):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as err:
            sys.exit(f"error: cannot read {path}: {err}")

    data = load(args.file)
    from_spec = args.file.suffix != ".excalidraw"
    stem = args.file.with_suffix("")
    if from_spec and stem.suffix == ".spec":
        stem = stem.with_suffix("")
    drawing, png = Path(f"{stem}.excalidraw"), Path(f"{stem}.png")
    if from_spec and args.refit:
        sys.exit("error: --refit is for a .excalidraw file; a spec is always fitted")
    if from_spec and not args.force:
        if drawing.exists() and load(drawing).get("source") != SOURCE:
            sys.exit(f"error: {drawing} was edited outside this script and would be lost. Render it directly, "
                     "use another name, or pass --force to replace it")
        if png.exists() and not drawing.exists():
            sys.exit(f"error: {png} already exists and is not a render of this drawing. "
                     "Use another name, or pass --force to replace it")
    if not from_spec and not (isinstance(data, dict) and data.get("elements")):
        sys.exit(f"error: {args.file} has no elements")

    palette = load(Path(__file__).with_name("palette.json"))
    if args.palette:
        for key, value in load(args.palette).items():
            palette[key] = {**palette[key], **value} if isinstance(palette.get(key), dict) else value

    try:
        items = validate(data, palette) if from_spec else None
        with Browser() as browser:
            if from_spec:
                data = draw(data, items, palette, browser)
            elif args.refit:
                data["elements"] = refit(data["elements"], browser)
                if data.get("source") == SOURCE:
                    data["source"] = f"{SOURCE} (edited)"  # so a rebuild from the spec asks first
            seen = data["elements"] if from_spec else measured(data["elements"], browser)
            shot = browser.call("render", data, args.scale)
    except SpecError as err:
        sys.exit(f"error: {args.file} needs fixing\n{err}")
    if from_spec or args.refit:
        drawing.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {drawing}")
    png.write_bytes(base64.b64decode(shot["png"]))
    print(f"wrote {png} ({shot['w']:.0f}x{shot['h']:.0f} drawing units)")
    if args.svg:
        Path(f"{stem}.svg").write_text(shot["svg"], encoding="utf-8")
        print(f"wrote {stem}.svg")
    problems = check(seen)
    print(f"{len(problems)} layout problem(s)" + (":" if problems else ""))
    for problem in problems:
        print(f"- {problem}")


if __name__ == "__main__":
    main()
