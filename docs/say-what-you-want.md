# Say what you want to make (hub 1.331.0)

The way in for somebody new: say in your own words what you want, correct a short plan, and get a project whose first work is on the board. You choose about how much
it may use before anything runs.

## Where it is

- **Home**, on a hub without projects: the first button.
- **New** on Home, first line. Jump to finds it too, for example with "idea" or "getting started".
- **New project** offers it above the form, and the [setup guide](setup-guide.md) at its top.

## How it goes

1. **Say it.** What it should be or do. What it is most like, who it is for and how you will know that it worked are optional. Choose who writes the plan: a model on your own
   computer, an agent on your plan, or **A simple plan, without AI**, which always works.
2. **Correct the plan.** A name, what it will be, and a few steps that each end with something you can look at. What the writer guessed stands on top. Change, move, add or take
   out steps. **Back to the plan** keeps your changes when you look at your answers again. **What the agent is told** opens the words an agent gets.
3. **Set how much it may use.** About $2, $5, $10 or an amount of your own, for all steps together. There is always a limit. At list prices: on a plan this is not
   money, but it keeps one idea from using up your week ([stop at a price](stop-at-a-price.md)).
4. **Make it and start**, or **Make it, start later**. Until then nothing has been made.

The last page says who takes the first step, or, when nobody can, why and where to put that right. The steps wait on the board until an agent can take them.

## What it makes

- A project with a `README.md` (what it is, and the plan) and an `AI_CONTEXT.md` (what you asked for in your words).
- One item on the [board](agent-board.md) with a task for each step. Each waits for the one before. The price limit is the item's, so it holds for all of them
  and their reviews by computers. How to start or use the thing goes in `HOW-TO.md`, since a step leaves the README to the hub's own [refresh](readme-refresh.md).

From there everything is as usual: a step that needs you says so, reviews and rules hold, and **Go on** gives it more when the limit is reached. To have somebody plan what
comes next, switch on a [project lead](project-lead.md): the last page leads there.

## Good to know

- The writer gets what you wrote here and nothing else. It has no tools and no files, and what it answers is only text for you to look at.
- Close it whenever you like: your answers and the plan are there when you open it again, for up to 20 days. What you change
  in the plan stays as long as the page is loaded. **Throw this idea away** is on the first page.
- **Make it** pressed twice makes one project. When it stops halfway, press it again: it finishes the project that is there.
- Only the hub's owners can use it, each with ideas of their own.
- Agents that can't keep a price limit don't take these steps: OpenCode outside Docker, cloud agents, and computers with a client older than aihub-1.97.0.

## Where the code is

`hubstore/first_plans.py` (its opening comment has the whole design), `hubstore/first_plans_store.py` (table `first_plans`), `hubweb/first_plan_ops.py`, `static/js/first-plan.js`.
The plan is a [text run](ask-the-hub.md), kind `first_plan`. Tests: `hub_tests/first_plan_cases.py`, `portal_tests/first_plan_test.js`.
