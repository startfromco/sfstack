# Spec format

```json
{ "look": "clean", "items": [], "arrows": [] }
```

`look` is `clean` (default: straight edges, Nunito) or `sketch` (hand-drawn edges and lettering, for ideas still open to change).

Unknown keys, unknown ids and wrong values are all reported in one run, before anything is written.

## Items

| Key | Value |
| --- | --- |
| `id` | Required and unique, without `:` |
| `kind` | `box` (default), `ellipse`, `diamond`, `text`, `code`, `dot`, `zone` |
| `text` | Label. `\n` breaks a line. A label without `\n` wraps by itself, except in `code` and `zone`; one with `\n` keeps exactly your lines. |
| `tone` | `plain` (default), `gray`, `blue`, `teal`, `green`, `amber`, `red`, `violet`. Text items also take `muted`. |
| `font` | `title` 36, `heading` 24, `body` 18 (default), `small` 14, or a number |
| `wrap` | Width in pixels at which the label wraps. Default, as a multiple of the font size: text 30, box 13, ellipse 11, diamond 8. |
| `size` | `[width, height]`, to make shapes in a row or column match |
| `dashed` | `true` for an outline that means planned, optional or external |

What the kinds are for: `box` is a component or step, `ellipse` is an outside party or a start or end, `diamond` is a decision, `code` is literal text on a dark block with its spacing kept, `dot` is a timeline mark without text, `zone` is a labelled background around other items.

### Position

Use one of these per item. The first item may have none.

| Key | Value |
| --- | --- |
| `right_of`, `left_of`, `below`, `above` | An id, or a list of ids to place against the whole group |
| `at` | `[x, y]` of the top-left corner; x grows to the right, y grows down |
| `around` | Zones only: the ids inside, which may include other zones |

With a relative position you can add:

- `gap`: distance in pixels, default 100. An arrow with a label needs the label's width plus 60 when it is horizontal, and at least 80 when it is vertical.
- `align`: `start`, `center` (default) or `end`, along the shared edge.
- `shift`: `[dx, dy]`, added last.

A zone reaches 28px past its items, and about 60px above them when it has a title. Leave more than that between a zone's items and anything outside it. Placing an outside item against the zone's own id does this for you.

## Arrows

| Key | Value |
| --- | --- |
| `from`, `to` | An item id, with an optional side: `"api"`, `"api:bottom"` |
| `text` | Short label, drawn in the middle of the arrow |
| `route` | `straight` (default) or `elbow` for right angles |
| `via` | `[[x, y], …]`, points the arrow passes through; required for an arrow from an item to itself |
| `head` | `end` (default), `both`, `none` |
| `tone` | As for items |
| `weight` | 1, 2 (default) or 4 |
| `dashed` | `true` for replies, async or optional paths |

- A side means its middle. A straight arrow between boxes that face each other moves along the side to stay straight, so several can land on one wide box.
- Two arrows between the same two items run side by side. A vertical pair with labels needs both items to be about as wide as the two labels together.
- Elbows that leave or reach the same side of an item share one trunk. Use this for fan-out and fan-in.
- An elbow from a side to the same side of another item (`"d:bottom"` to `"a:bottom"`) makes a U-turn around both. Use it for the return arrow of a loop.

## Patterns

Fan-out with the hub centred on its targets:

```json
{
  "items": [
    { "id": "email", "text": "email" },
    { "id": "sms", "text": "sms", "below": "email", "gap": 40 },
    { "id": "push", "text": "push", "below": "sms", "gap": 40 },
    { "id": "hub", "text": "order.paid", "tone": "blue", "left_of": ["email", "sms", "push"], "gap": 160 }
  ],
  "arrows": [
    { "from": "hub:right", "to": "email:left", "route": "elbow" },
    { "from": "hub:right", "to": "sms:left", "route": "elbow" },
    { "from": "hub:right", "to": "push:left", "route": "elbow" }
  ]
}
```

Timeline:

```json
{
  "items": [
    { "id": "t1", "kind": "dot", "tone": "blue" },
    { "id": "t2", "kind": "dot", "tone": "red", "right_of": "t1", "gap": 240 },
    { "id": "t1-text", "kind": "text", "text": "09:00 deploy", "font": "small", "below": "t1", "gap": 12 },
    { "id": "t2-text", "kind": "text", "text": "09:04 errors reach 5%", "font": "small", "below": "t2", "gap": 12 }
  ],
  "arrows": [{ "from": "t1", "to": "t2", "head": "none" }]
}
```

## Command options

| Option | Effect |
| --- | --- |
| `--svg` | Also write an SVG with its fonts embedded |
| `--scale N` | PNG pixels per drawing unit, default 2 |
| `--palette FILE` | Override colours. Same shape as `scripts/palette.json`; give only the keys that change, and add tones under any name. Keep the file in the user's project, because updating the skill replaces its folder. |
| `--refit` | For an edited `.excalidraw` file: rewrap, resize and centre its labels, repair its arrow bindings, and save it |
| `--force` | Replace a drawing or PNG that this script did not write |
