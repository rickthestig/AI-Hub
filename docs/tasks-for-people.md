# Tasks for people

*Hub 1.259.0. Nothing to install on your computers.*

Some work needs a person: measure the shelf, sign the form, ask for a price. Write it down on the hub for yourself, for somebody on your hub, or for somebody without an
account. Agent work can wait until it is done.

## Give someone a task

On the Board, above the columns, press **Give someone a task**. On the calm Home it is also under **New**.

- **What** is one line. **More** has room for what they need to know.
- **Who** is you, a person on this hub, or **Somebody without an account**. For the last one you type a name.
- **By** is a day, and a time if you want one. **Tomorrow**, **Friday** and **In a week** fill it in. You can leave it empty.
- **Project** is only a label for you. A person who isn't in that project can't get a task from it, and the hub says so.
- **Work that waits for it** lists what is still in To do. More about that below.

Only owners give tasks to people and see all of them. An agent can't give one, and can't read one.

## See and tick them

Open tasks stand on the Board under **For people**, late ones first. Fold the list if you like: it stays folded. The board's filter holds for them too, so **Needs me** leaves
yours, and search finds them.

- The round button, or Space on a line, ticks it off. **Undo** is there for ten seconds, also when agent work waited for it.
- **Done lately**, under the list, holds the last ten. **Put back** opens one again: work that has not gone out yet waits again, and the message says how much is with an agent already.
- A press on a line, or Enter, opens it. There you change it, cancel it, or put a finished one back.

What is yours and due today or late is also on Home and in the number on the browser tab.

## On a person's own page

On a hub for more than one person, what you give somebody is on their own page under **Your tasks**, and they get an alert when their alerts are on. They see the task, the day, who gave
it, and how many agent tasks wait for it, but not which.

- **Done** asks what came of it. Whoever gave the task reads that. If an owner had ticked it meanwhile, the page says so and adds these words to it.
- **I can't do this** asks why, and the task comes back to you. It stands first in your list, with **Give it to someone else** and **I'll do it**.

When somebody leaves the hub or can't sign in any more, their open tasks come back to you the same way.

## Somebody without an account

The hub never writes to them. It shows you their name and reminds you to ask. When they are done, you tick it.

## Agent work that waits for a person

Pick the work when you give the task, or open a board task that is still in To do and press **Let it wait for a person**. An item can wait too: then nothing new of it goes out.

The card says "Waits for Maya". The work goes on when the person's task is done. If more than one person's task holds it, all of them must be done.

**What came of it reaches the agent.** What the person writes when they finish, such as "The shelf is 312 cm", is given to the agents that waited, as a quote and marked as a person's words, not as
instructions. The leader that breaks an item into tasks and whoever reviews the work read it too. The task's own line comes with it. Nothing else of a person's task ever goes to an agent.

The work also goes on when you press **Resume** on it, or cancel the person's task and choose to let it go. **I can't do this** does not let it go. Going on means it is back in line: your
budgets, approvals, pauses and routing rules hold as always.

You can pause such work as well. The card then says "Paused, and waits for Maya". Your pause stays when Maya is done. **Resume** ends your pause and the work still waits for Maya; press it once more to
go on without them.

If you put a task back that was ticked by mistake, or cancelled with its work let go, work that has not gone out yet waits again. Work that has gone out goes on, and the hub says so. Work you let go with
**Resume** stays let go.

## From a flow or a rule

Hub 1.276.0. A [flow](recipes.md#a-step-for-a-person) can have a step that a person does, and a [rule](event-rules.md#then) can give a person a task. Both make an ordinary task here, given by the hub account.

- The row says which flow waits for it. Done lets the flow go on, and what the person wrote goes to the agents of the next steps as a quote.
- "I can't do this", a day that has passed, or cancelling the task stops the flow, or lets it go on without them if the step says so. The task itself stays in the list; giving it to someone else then does not start the flow again. Mark the step
  done on the board for that.
- A rule can also start when a task for a person is done or late. It never passes on what the task says.

The words of a step or a rule stand in the flow or rule as well, where owners read them, and security admins and auditors read a rule's (of a flow they see only that a person has a step). Keep private things out of them.

## Reminders

With a day, and **Remind** on, the person gets an alert:

- the day before at 9:00, when you set the day more than two days ahead,
- on the day at 9:00, or an hour before its time,
- when it is late: after one day, three days and seven days.

Hours are in the time zone the task was given in. These alerts ring only for the person the task is for. Whoever gave it hears once when it is late, and when the person finishes it or can't do it. Other
owners hear nothing. After a night with the hub off, only the newest reminder is sent.

What is for the hub's own account rings on its phones and in the chat channels it added. What is for a co-owner rings where that co-owner added alerts. All of this is one line in the list of alerts: **A task for a person is due, late, done or came back**. It is on where board alerts
were on, and you can switch it off for each phone or channel.

The words go only to devices that the person added. A chat channel reads only that a task is due, and names the project only when its reader may see that project.

Their days also stand in the [seven days](week.md), as "A task is due" in your calendar feed, and as a number in the daily and weekly digest and the chat command `waiting` (1.262.0).

## Who can read them

| Who | What they see |
| --- | --- |
| Owners | All tasks for people |
| The person | Their own, on their own page |
| Other people, and admins who are not owners | Nothing |
| Agents and computers | That a piece of work waits for a person. When it goes on: its line and what the person wrote |

A security admin may export a project's or a person's data (Settings, Data). Their file leaves tasks for people out and says how many there are. An owner's file holds them.

Don't put passwords in a task. The hub warns you when something looks like one.

## Good to know

- Finished and cancelled tasks are kept for 400 days, then removed, unless a legal hold covers them.
- When a project is deleted, its tasks for people go with it. Work that waited for them stays paused until you press **Resume**.
- An owner's export of a person holds the tasks they had. When you delete a person's data, their name and what they wrote are taken out.
- At most 500 can be open at once, and 50 pieces of work can wait for one.
- There are no repeating ones, no subtasks and no mail. For a list with those, keep the app you use.
- If you go back to an older hub, waiting work stays paused and **Resume** lets it go.
