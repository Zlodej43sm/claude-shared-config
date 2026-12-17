# feature-map data format

One JSON file per feature, `.claude/feature-maps/<slug>/feature.json`. `scripts/build_feature_map.py` checks it and
renders `index.html` next to it. Example: `examples/sample.json`.

## Top level

| Field | Required | Meaning |
|---|---|---|
| `mode` | yes | `"current"` (what the code does) or `"plan"` (the design to build) |
| `title` | yes | Plain-words headline: what the user gets, not the ticket title |
| `subtitle` | no | One sentence: who, what, when |
| `facts` | no | 2–4 key numbers: `[{ "big": "5 h", "text": "late opt-in window" }]` |
| `flows` | yes | One entry per path a user or system can take (see below) |
| `rulesTitle`, `rules` | no | Who qualifies / business rules as tiles: `[{ "emoji": "🥇", "text": "First order" }]` |
| `overview` | yes | The whole picture, always the last section of the page: every service, store and broker in one diagram (see below) |
| `gaps` | no | Known gaps (current) or open questions (plan), one line each |
| `source` | no | What the map was built from: branches or commits, ticket, date |

## A flow

| Field | Required | Meaning |
|---|---|---|
| `title` | yes | The path in plain words ("Order on the partner marketplace") |
| `emoji`, `hint`, `color` | no | `color`: blue, green, pink, orange, purple, teal. Different per flow |
| `nodes` | yes | `{ "<id>": { "name", "col", "row", "emoji", "tech", "new" } }` |
| `steps` | yes | Ordered list, at most 10; split a longer flow in two |

**Node:** `name` is a plain role ("Order desk", "Rules engine"); `tech` is the real service, table or vendor
name, shown small. `col` 0–3 and `row` 0–2 place it on a 4×3 grid, one node per cell. `new: true` marks a node the
work adds or changes (dashed outline and a NEW / CHANGED tag).

**Step:**

| Field | Required | Meaning |
|---|---|---|
| `from`, `to` | yes | Node ids |
| `label` | yes | 1–4 words, shown on the arrow when the step is lit ("Book it", "First time?") |
| `text` | yes | One plain sentence, ≤ 140 characters, shown under the diagram |
| `tech` | no | The method, route, event or query, e.g. `POST /orders` or `event order.paid` |
| `event` | no | `true` for an async message (dashed arrow); omit for a call that waits for an answer |
| `new` | no | `true` for a step the work adds or changes |

## Layout tips

- Put the entry point at col 0, row 0 and let the flow move right, then down. Keep callers above the services they
  call, stores and third parties on the bottom row.
- A node can appear in several flows; keep it in the same cell in each, so readers recognise it.
- Two steps between the same pair of nodes are drawn side by side automatically.

## The overview (the whole picture)

The last section of every page, after the rules, the engineers table and the gaps: one diagram with every box from every flow plus the stores and the message broker. Its arrows
are built from the flows, coloured per flow; readers pick a flow (chips) or point at a box to light up its links
and labels.

| Field | Required | Meaning |
|---|---|---|
| `nodes` | yes | Like flow nodes, plus `kind`: `service` (default), `store` (database, cache, file store), `broker` (queue, topic, event bus), `external` (third party, user, vendor). Grid col 0–5, row 0–4, one node per cell |
| `broker` | no | Node id of the message broker: every `event: true` step is drawn through it (A → broker → B) |
| `extraEdges` | no | Links no flow step shows, such as a service writing its database: `[{ "from", "to", "label", "event" }]` |
| `title`, `hint` | no | Defaults: "The whole picture" and a one-line how-to |

A flow node joins the overview node with the same id; give it `ref` when the ids differ (for example two flows
call the same service `g` and `google`). Every flow node must map to an overview node.

Layout: callers on the left and top, stores and the broker in the middle rows, async workers at the bottom. Leave
the cell an arrow crosses empty, and check the page: an arrow must never run through a box.
