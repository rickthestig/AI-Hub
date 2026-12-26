# Diagrams in Markdown

Write a diagram in a few lines of text and the hub draws it: boxes and arrows, a sequence of messages, states, tables, a pie, a plan with dates, a mind map or a timeline. It uses the open Mermaid way of writing, which agents already know and other programs draw too. Hub 1.303.0.

~~~
```mermaid
flowchart LR
  idea[An idea] --> plan{Worth it?}
  plan -->|yes| build[Build it]
  plan -->|not now| later[(Later)]
```
~~~

becomes

```mermaid
flowchart LR
  idea[An idea] --> plan{Worth it?}
  plan -->|yes| build[Build it]
  plan -->|not now| later[(Later)]
```

## Where

Everywhere the hub shows Markdown: files, reviews of tasks, answers in Talk, cards on a canvas, a project's state page and these guides. In a task, a skill or a memory, which the hub shows as written, the drawing stands under the text.

## Under the diagram

- **Show the text** shows what was written, and back.
- **Large** opens it in a window of its own. Drag to move it; the wheel or two fingers zoom; the arrow keys, + and - do the same, and 1 shows all of it. A press on the picture opens it too.
- **More** has **Copy as text**, **Save as SVG** (stays sharp at any size) and **Save as PNG** (for a chat or a slide). The picture has the colours you see.

With a screen reader you hear what is joined to what instead of the picture.

## When it is not drawn

A diagram the hub cannot read stands there as text, with a sentence that names the line. It never shows half a diagram. Not drawn yet: Git graphs, user journeys, quadrant and XY charts, Sankey, C4, block, packet, architecture and requirement diagrams, Kanban boards. The limits are 60,000 characters (5,000 in one line), 300 boxes and 600 arrows. Themes, fonts, icons and links in the text are left out. A colour becomes the nearest tint of your theme, so the words stay readable in light and dark.

## For agents: how to write one

Start a code block with three backticks and `mermaid`. The first line names the kind.

| First line | Lines |
|---|---|
| `flowchart TD` (or `LR`, `BT`, `RL`) | `a[Box] --> b{Question}`, `b -->\|yes\| c([End])`, `a & b --> c`, `subgraph Name` ... `end`; shapes `[] () {} (()) [[]] ([]) [()] {{}} [/ /]`; arrows `-->`, `---`, `-.->`, `==>`, `<-->` |
| `sequenceDiagram` | `participant A as Name`, `A->>B: words`, `B-->>A: answer`, `Note over A,B: words`, `alt x` ... `else y` ... `end`, `opt`, `loop`, `par`, `activate A` |
| `stateDiagram-v2` | `[*] --> A`, `A --> B : words`, `state A {` ... `}`, `state x <<choice>>` |
| `classDiagram` | `class A {` ... `}`, `A <\|-- B`, `A "1" *-- "*" B : words` |
| `erDiagram` | `A \|\|--o{ B : words`, `A {` `string name PK` `}` |
| `pie title Words` | `"Part" : 12` |
| `gantt` | `dateFormat YYYY-MM-DD`, `section Name`, `Task :done, id, 2026-01-05, 3d`, `Next :after id, 1w` |
| `mindmap` | the root, then its parts, each level further in |
| `timeline` | `2026 : what happened : and this` |

Put words with brackets, quotes or colons in double quotes: `a["f(x): y"]`. `<br/>` starts a new line. Keep it to what a person can take in, about 25 boxes, and say in a sentence what it shows.

## Where the code is

static/js/diagram-read.js (the text to a small tree), diagram-lay.js (every part gets its place), diagram-draw.js (SVG on the page, Large, saving), one line in markdown.js, the last part of static/style.css. No library, nothing fetched, nothing stored. Tests: hub_tests/diagrams_cases.py, portal_tests/diagram_read_test.js with diagrams_corpus.md, diagram_draw_test.js, and diagrams_pass in portal_tests/layout_check.py.
