# Docs that tidy themselves

Hub 1.326.0. A project where agents write down what they did only grows: a note for each change, a history with every note word for word, finished sections nobody takes out, a page for each release. Agents read those pages at the start of their work, so old text costs every one of them time and usage. With this setting the hub keeps the docs small by itself and loses nothing that is still open.

## Turn it on

It is off until you choose it, for each project: the project's **Settings**, *Merge pending notes*, **By themselves, one line each: the docs stay small**. When more than ten notes wait and nothing merges them, the project's Overview offers **Let them tidy themselves**. Settings, Projects sets it for every project without a choice of its own. An agent may set it with `project_state_configure merge=tidy`.

## What it does

| What piled up | What becomes of it |
| --- | --- |
| A note in docs/pending that nobody changed for a day | One line in the history: the day, its title, its opening, where the full text is |
| A section of the work page (docs/in-progress.md) with a line `State: done` (or live, shipped, dropped) | The same |
| What a note or section leaves open | A line on the open items page (docs/open-items.md), each with where it came from |
| A ticked box on the open items page | It goes |
| A history longer than its limit (100,000 bytes) | Its oldest long entries become one line each; when only lines are left, the oldest give way to one line that says where they are |
| Release pages (docs/releases/1.2.0.md) past the newest 30 | One line each in docs/releases/older.md |
| Links in the project's Markdown pages to a page that went | They lead to the page that has its line |

**What counts as open:** a box without a tick, what follows `Next:`, `TODO:`, `Open:` or `Blockers:`, and each point under a heading or label such as *Risks*, *Still open*, *Not tried yet*, *Follow-ups* or *Found on the way*. "None" does not count. The hub goes by these words and reads no meaning into them, so a note that hides an open point in the middle of a paragraph loses it from the list (not from the older revision).

## When

At most once a day, as one revision named "Tidied the docs", once the project has been quiet for the start page's quiet minutes, and only when enough waits: ten finished notes and sections, or one that has waited a week, a history over its limit, or more than ten release pages too many. It waits while someone holds a lock on a page concerned and in the middle of a save in parts. **Tidy the docs now** on the Overview (`project_notes_merge`) does it at once, notes of today included. A save an agent made on the revision before goes onto it by itself.

While this is on, a save that makes the start page or the work page longer than it should be is told so in its answer. It is never refused.

## The way back

The revision before each tidying gets the name "Before tidying (revision 12)", and a named revision is never pruned. Every line names that revision, so an agent reads the full text with `read_file` and `revision=12`. In History you can bring back one file or all of them. A project holds up to 500 names: when they are used up, the hub stops tidying and says so when you press the button.

## Settings

In `project_state_configure` and the project's Settings: `open_file` (docs/open-items.md), `work_file` (docs/in-progress.md), `archive_limit` (bytes, 100000) and `releases_keep` (30; 0 leaves release pages alone). `project_context_tidy` (Work Log, Tidy preview) says beforehand how much there is.

## For agents

- Leave one note in docs/pending when you finish: `# Title - YYYY-MM-DD (who)`, an opening of one or two sentences that says what changed, and a heading `## Still open` with one point each for what is left. Checks and reasons may follow; they stay in the older revision.
- Put `State: done` in your section of the work page, or take the section out.
- Settle a line of the open items page by deleting it.

In the code: `hubstore/docs_tidy.py`, `hub_tests/docs_tidy_cases.py`.

## Not tried yet

- It reads headings and labels in English only.
- A project with more than 3,000 Markdown pages: links in the pages past that number are left as they are.
