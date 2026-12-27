# Bring in the rules and chats you already have

You have probably told an agent how you work before: in a `CLAUDE.md`, an `AGENTS.md`, the rules of your editor, or in years of chats. **Bring in**
turns that into [memories](memories.md), one piece at a time, and you pick what to keep. New in hub 1.250.0.

You find it on the **Memories** page, beside Import, and on the page itself while it is empty. On a hub for more than one person everybody has it on
their own page, for their own projects. For pages, cards and lists from Notion, Trello or a sheet there is [Bring your work over](bring-your-work.md).

## 1. From where

- **Files.** Choose them, drop them on the pop-up or paste the text: `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.cursorrules`, `.mdc`,
  `copilot-instructions.md`, `.windsurfrules`, or any other Markdown or text file of up to 5 MB.
- **A project on this hub.** Lists the rule files saved in your projects. Their pieces go to that project.
- **Chats.** The `.zip` or `.json` export of ChatGPT or Claude, or a session file (`.jsonl`) of Claude Code or Codex. You see the conversations by title
  and date, none ticked. For the ticked ones, **Find what I said about how I work** looks through *your* messages for sentences with words such as
  "always", "never", "I prefer", "from now on" or "remember that". No model runs. It knows English only for now. What the app itself remembered about you, or
  your custom instructions there, are offered as well when the export has them.

**Where do I find these?** in the pop-up says for each tool where its file is.

## 2. Check

One card is one memory. Each shows its whole text, where it came from, and where it would go. A heading with its text is one piece. A list of six or more
rules becomes one piece for each, with a last line that says which heading it stood under. Numbered steps stay together.

The clear rules are ticked. The others are not, and say why:

| It says | What to do |
|---|---|
| You have this already | Nothing. It cannot be saved twice |
| A memory with this name is there with other text | Both texts are shown. Tick it to replace yours, or change the name |
| Nearly the same as "Deploy steps" | Both are shown. **Change "Deploy steps" instead** puts the new text there |
| Looks like a password or a key | Take it out before you tick it |
| Looks like planted instructions | Read it well. Characters that nobody sees are written out, as `[U+200B]` ([why](planted-instructions.md)) |
| Could not be looked through | The hub had no time to look for planted instructions in all of it. Read it well |
| Not compared with every memory | That took too long. Look whether you have it already |
| A list of commands or files | Better kept in the file, where the agent that works there finds it |

**Where do they go?** sets the place for all of them, and Edit for one. A file that is not from a project has no place until you choose one. On a hub for a
team, hub-wide means that every agent of everyone reads it. You can edit a piece, join it with the one above, or leave it out. The arrow keys go from tick to
tick.

Did the pieces come from a project's own rule file? Most agents that work there read that file by themselves and would see them twice. **Leave these to the
file** unticks them.

You can close the page and go on later: what you were checking stays in this browser for 7 days. Pieces that look like a password are not kept.

## 3. Saved

**Undo** takes all of them out again for an hour. A memory that was replaced gets its old text and date back. One that was changed since stays, and you are
told which. When the hub could not save one, because its database was busy or its disk was full, the others are saved with their Undo, and that one stays on
its card with the reason. On a team hub a member's hub-wide memories can wait for a yes first (Settings, Approvals).

Your files stay as they are. The hub does not follow them: change a file later and bring it in again.

## What leaves your browser

- The files are read in your browser, a chat export too. No file is sent to the hub.
- The pieces on the cards go to the hub to be compared with your memories, once they have a place. Nothing of that is stored. Whatever looks like a password or
  a key is taken out of them first.
- Only what you tick is saved. The hub's secret checks and limits count as for any memory.
- A person never sees another project's memories through a comparison.

## Limits

500 memories in one save. A piece over 12,000 characters is cut in parts. A zip may unpack to 200 MB. Other files that a rule file names (`@docs/style.md`) are
named, not followed. PDFs, and skills or commands of other tools, are not read.
