---
name: excalidraw-diagram
description: Draw an Excalidraw diagram (editable .excalidraw file plus PNG or SVG) of a system, flow, sequence, timeline, comparison or idea, from a description or from code, and check the render before handing it over. Use whenever the user asks for an Excalidraw file, a diagram, an architecture or flow drawing, a whiteboard sketch or "a picture of how this works", or wants an existing .excalidraw file rendered, checked or changed.
---

# Excalidraw diagram

You write a short **spec**. `scripts/draw.py` turns it into a `.excalidraw` file and a PNG, and lists layout problems. The script measures text, sizes shapes, binds arrows and routes them, so spend your effort on what the diagram says.

## 1. Find the claim

Write one sentence that the reader should believe after ten seconds with the diagram: "A crash after the insert loses nothing, because the worker polls the table." That sentence is the title, or close to it. If you can only write a topic ("Payment architecture"), ask what the reader has to decide or do, and look again.

Then collect the facts. For a real system, read the code, config or docs and use the actual names: routes, tables, events, commands, limits. When something is not confirmed by a source, leave it out or tell the user it is an assumption.

Done when you have the claim, and a source for each name that will appear.

## 2. Let the claim pick the layout

| The claim is about | Layout |
| --- | --- |
| Order or cause | One line of steps: left to right up to about five, top to bottom past that |
| Which outcome a case gets | Decisions down the middle, each exit to the right with its own outcome shape and a note beside it |
| Who talks to whom | Parties as shapes, each message a labelled arrow, a zone per owner or trust boundary |
| When things happen | A line of dots joined by `"head": "none"` arrows, with text beside them |
| One thing feeding many, or many feeding one | A hub placed `left_of` or `right_of` the whole list, with elbow arrows |
| A choice between options | The same structure twice, side by side, with a colour only where they differ |
| Something that repeats | A loop whose return arrow is labelled with what triggers it |
| What contains what | Nested zones |

A diagram that is only equal boxes in a grid is a list: write a list instead, or find the relationship that is missing.

- **Emphasis.** One thing is the point of the diagram. Give it the strongest tone, the larger font or the most space, and keep the rest `plain` or `gray`.
- **Colour.** A tone means one thing throughout, such as "ours" or "fails". Use three tones or fewer. Explain them in the diagram if the labels do not.
- **Evidence.** Where the exact shape of the data matters, show it in a `code` item: a real payload, query or signature, cut to the lines that support the claim.
- **Text.** Labels are two to five words. Explanations are `text` items next to what they explain.
- **Size.** Up to about 15 shapes, not counting text. Past that, draw an overview and one diagram per part.

## 3. Write the spec

Save it as `<name>.spec.json` where the user keeps diagrams, or in the current folder.

```json
{
  "items": [
    { "id": "stripe", "kind": "ellipse", "text": "Stripe" },
    { "id": "api", "text": "POST /webhooks", "right_of": "stripe", "gap": 180 },
    { "id": "events", "text": "events table", "tone": "green", "font": "heading", "right_of": "api", "gap": 150 },
    { "id": "worker", "text": "worker", "right_of": "events", "gap": 150 },
    { "id": "ours", "kind": "zone", "text": "Our service", "around": ["api", "events", "worker"] },
    { "id": "title", "kind": "text", "text": "A crash after the insert loses nothing", "font": "title",
      "above": ["stripe", "ours"], "align": "start", "gap": 40 }
  ],
  "arrows": [
    { "from": "stripe", "to": "api", "text": "event" },
    { "from": "api", "to": "stripe", "text": "200 OK", "dashed": true },
    { "from": "api", "to": "events", "text": "insert" },
    { "from": "worker", "to": "events", "text": "poll" }
  ]
}
```

Position items relative to each other; the order in the file does not matter. Shapes fit their text, so give a `size` only to shapes that share a row or column: equal sizes keep the row straight. All keys, tones and routing options are in [references/spec.md](references/spec.md). Read it before your first spec in a session.

## 4. Draw, look, fix

```bash
<skill folder>/scripts/draw.py <name>.spec.json
```

It needs [uv](https://docs.astral.sh/uv/), Chrome or Chromium, and network access to `cdn.jsdelivr.net` for the pinned Excalidraw library. The diagram itself stays on the machine. If something is missing, the script says what to install.

Every run, do both:

1. **Clear the problem list.** Fix each one in the spec, usually with a larger `gap`, another side (`"api:bottom"`), `"route": "elbow"` or a shorter label. Keep a crossing only if every other layout is worse.
2. **Open the PNG and read it as the user will.** The script cannot see these: is the claim obvious, does the eye start in the right place, is there a dead area or a crowded one, could a label belong to two arrows?

Done when the list is empty or each remaining line is deliberate, and you have looked at the final PNG, not the one before it.

## 5. Hand over

Show the PNG, and give the paths of the `.excalidraw` file (opens at excalidraw.com or in the VS Code extension) and the spec. State any assumption you drew. Add `--svg` if the diagram goes into a web page or docs.

## Existing drawings

- **A drawing with a spec beside it:** change the spec and run the script again. If the script refuses because the drawing was edited by hand, the user has changes in it. Edit the `.excalidraw` file itself, and pass `--force` only if the user agrees to lose them.
- **A drawing without a spec:** run `draw.py <name>.excalidraw` to render and check it. Edit the elements in place and keep the user's ids, colours and style.
  - To change a label, set both `text` and `originalText`, then run with `--refit`. It rewraps, resizes and centres labels and repairs arrow bindings, and saves the file.
  - To move a shape, move its label and the ends of its arrows by the same amount.
  - Change positions only as far as the request needs. If the user asks for it to look right, closing gaps and straightening rows is part of that; a different layout is not.
