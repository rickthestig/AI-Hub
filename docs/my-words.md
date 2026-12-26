# My words, and typing things once

Hub 1.305.0. Keep the texts you write often and put them in with `/`. What you typed and did not send comes back, and a task you did before can be used again.

## Put in words you keep

In a box where you write to an agent or a person, type `/` at the start of a line or after a space. A small list opens.

- Go on typing to narrow it: `/re` finds **Read the start page**. **Enter** or a tap puts the text in, the arrow keys move.
- **Escape** closes the list and leaves the `/` as you typed it.
- A path such as `/home/me`, a date such as `12/25` and a pasted text are left alone. When the word is a usual folder name, nothing is chosen for you, so Enter does what it always does.
- Your saved prompts are in the list too.

It works in Add to the board, a task's boxes, Talk, a quick task, a routine or saved prompt, a checkpoint, a handoff note, a memory, a quick note, notes on lines, Request changes, an
answer to an agent, Ask the hub and a task for a person.

## Keep a text

Type `/` in a box that has your text in it and choose **Keep what is in this box**. To keep a part, select it, type `/` and choose **Keep the text you had selected**; the selection comes
back. Give it a short name.

**Settings, General, My words** lists them all, to change, delete (with Undo) or add. Jump to finds it by "my words", "snippets" or "template".

Write `{{goal}}` where something differs each time. You are asked for it when you put the text in, and your last answer is filled in the next time, except what looks like a password or
key. See [Prompts with blanks](prompt-blanks.md).

A name has up to 60 characters, a text up to 8,000, and you can keep 300. Only you see them, on every device you sign in on. No agent, key or model reads them. Keep passwords and keys
somewhere else.

## What you typed comes back

When a page reloads, or a phone drops the tab, these keep what you typed: the reply to an agent, Edit in a task, Add (with its project and files), a new memory and changes to one, a
routine or saved prompt, a checkpoint and handoff note, a quick task, and Request changes. One line says **What you typed before is back**, with **Start fresh**.

It is kept in that browser, under your account, for 30 days, and is gone once sent. A text that looks like it holds a password or key is kept only while the page is open. Files you added
wait at the hub for a day; after that you add them again. On a computer you share, others who use the same browser profile could find what you left unsent: send it or press Start fresh.

In a routine or a memory that changed meanwhile, the line says so. A computer, app or project that is not in the list any more stays named as it was: choose again, and nothing goes to another one.

The [file editor](file-editor.md) has rules of its own.

## Use again

- **A finished or cancelled task** has **Use again**. It opens Add with the title, detail, project, priority and the files that are still here.
- **A quick task**, under **More**: **Use again** puts it back in the form, and **Keep as a saved prompt** opens the form for a routine or saved prompt with it filled in.
- **In Talk**, **Edit and send again** under a message puts its words in the box.

Nothing is sent or made before you press Add or Send.

## Where a new task goes

Add starts with the project you are in, else the project the Board is filtered by, else the one you used last. It says so beside the button: **In Thesis**.

A project opens on the tab you last used there in this browser. A link to it still opens Overview. A dot on the **Overview** tab says that something there needs a look: a failure that
keeps coming back, an error in the app, work not saved, or a task that needs you.

## Where the code is

`hubstore/my_words.py` (the table `my_words` and the rules), `hubweb/words_ops.py` (who may call what), `static/js/my-words.js` (the list), `static/js/drafts.js` (what comes back),
`static/js/use-again.js` (Use again, the project, the tab). Tests: `hub_tests/my_words_cases.py`, `portal_tests/type_once_test.js` and `type_once_live.js`, and `type_once_pass` in
`portal_tests/layout_check.py`.
