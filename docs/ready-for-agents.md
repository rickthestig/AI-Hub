# Is this project ready for agents? (hub 1.254.0)

An agent that opens a project for the first time has to find out what it is, how to run it, how to test it and where the work stands. Some projects make
that easy, others make every agent start from nothing. A project's **Overview** has one folded line for it: **Ready for agents?** and beside it, for example,
"2 things would help". Open it to see which.

## Read the list

Each line says what is missing, why it helps, and what the hub looked for ("No file named like a test in 143 files"). It has one button:

- **Add it**, where the hub can do it itself at no cost: the [start page](start-pages.md).
- **Open the setting**, where it is a choice of yours.
- **Make a task** opens the board's own Add box, filled in with a title, what to do and what done means. Read it and change what you like. Nothing is made
  until you press **Add**. Then the line says "Task: Write first tests. To do". When a later save has the file, the line moves to *In place* by itself.
- **Not needed here** takes the line away for this project, with Undo. *Left out by you*, at the end, brings it back. When nothing else is missing, the
  folded line says how many you left out.

When a task is done and the thing is still missing, the line says so and you can make another. A task that was cancelled or deleted frees the line.

## What it looks at

| Line | In place when |
|---|---|
| Start page | the project has its state page with the part the hub keeps. One that somebody changed by hand counts too |
| How to run and test it | a README, AGENTS.md, CLAUDE.md, CONTRIBUTING or the start page names a command that runs or tests it, such as `npm test`, `flask run` or `make check`. In a block of code or in backticks a short one counts too. "We will add pytest later" does not, nor does a command that only installs something |
| Tests | a file is a test by its name or its folder. Tests inside the code count for Rust |
| A way to check a change | the project has tests chosen for board work and that work runs in Docker, a [scheduled test](scheduled-tests.md) is on, or a [check before going live](live-checks.md) runs on a computer |
| Rules for agents (nice to have) | there is an AGENTS.md, CLAUDE.md, GEMINI.md, `.github/copilot-instructions.md` or `.cursor/rules`. Asked only when the project says how to run it |
| No folders made by tools | nothing such as `.venv`, `__pycache__`, or `target` beside a `Cargo.toml` is saved with the project |
| Versions of its packages | a lock file stands beside or above each package.json, Cargo.toml, go.mod and pyproject.toml that names packages |
| Files of a length that can be read | the state page is within its target, and no code or text file is over 400 KB. Data, files made by a tool and change logs are left out |
| Somebody can take work | the board would hand a small task of this project to an agent now, or as soon as one has finished its work. The board itself is asked, so its list, any agent of yours, routing rules, caps, a pause and the stop switch all count. It changes by the minute, so it is looked at when you open the list, and never counted |

A thesis or coursework is not asked for tests, a lock file or rules. The hub takes a project for code when it has a file such as package.json or
pyproject.toml, or when at least a quarter of its texts and programs are programs.

## What it does not say

- Found means that the name or the command is there. The hub runs nothing for this and asks no model, so it does not say that the tests pass or that
  the work is good. When a scheduled test ran, its last result stands above the list.
- There is no score and no level. A number invites filling in boxes.
- No save is held because something is missing, nothing starts by itself, and nobody is told.
- For homes, reviews and notes that wait, see Project health in the board's Work Log. That is another question.

## Who sees it

- Owners see it and do everything on it. Security admins and auditors read it for the projects they are a member of, since it names files.
- An agent's key can read the list of a project it may read (`project_ready`), without the texts for tasks and without who could take work. It is not
  given to agents unasked, and a key marks nothing here.
- File names and commands are the project's own. They are shown as text, and in a task they stand as names.

## For builders

`hubstore/project_ready.py` (the nine checks, the texts, the marks), `hubweb/ready_ops.py`, `static/js/project-ready.js`. Operations: `project_ready`,
`project_ready_task`, `project_ready_set`. Who could take work comes from `board_would` in `hubstore/board.py`, which writes nothing. Table: `ready_marks`, one row for a line that somebody left out or that has a task. It goes with the project and
is in its export. What the files say is worked out once for each revision and kept in memory.
