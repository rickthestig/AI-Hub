# Tools and permissions

*Hub 1.279.0 and client aihub-1.99.0. Off until you use it: the hub changes nothing on a computer without your yes there.*

Each agent on each computer has its own settings for tool servers (MCP) and for what it may do without asking. Set by hand, they drift apart. Here you say it once: which
servers your agents may use, and which commands and tools they may use without asking, after asking, or never. Each computer shows what would change, and writes it into
Claude Code, Codex, Gemini CLI and OpenCode after your yes.

## Start

1. **See how your computers differ.** On each one, in a terminal: `aihub.py tools report on`. Then open Settings, Infrastructure, **Tools and permissions**: a table shows which server is on which
   computer, "Only on laptop" where that is so, and each agent's rules.
2. **Fill the list.** Press **Use this one everywhere** beside a server, or **Add a tool server**. Add rules such as `git push`: never. Then **Save the list**. Many changes, one version.
3. **Say yes on each computer:** `aihub.py tools apply`. It shows every line that goes in or out of every file, and the command each server runs, and asks.

The page says which computers have the list and which wait for you.

## The list

- **A tool server** is a program that starts on the computer (its command, as you would type it) or an https address. Choose for which agents and which computers. `~/` in a command is your own folder on each computer.
- **Keys go in by name only,** like `GITHUB_TOKEN`. The hub refuses a command or an address that looks like it holds one. Each computer has the value: `tools apply` asks for it, or `aihub.py secrets set GITHUB_TOKEN --project tools:github`.
  - A program gets its key when it starts, from `aihub.py tools run`. That starts the one command you said yes to, with the keys named there, and no other. The value is in no agent's file.
  - For an https address the agent sends the key as `Authorization: Bearer`, from the variable of that name. `tools apply` shows which variable goes to which address before you say yes: look at both. Set the variable where you start the agent.
- **A rule** is for how a command begins (`git push` also holds for `git push origin main`), or for a tool of a server, or for all of its tools.
- Every save is a version, with who made it. **Earlier versions** has the last 50, and **Use this one again**.

## What each agent can keep

| | Commands | Tools of a server |
|---|---|---|
| Claude Code | allow, ask, never | allow, ask, never |
| Codex | allow, ask, never, in a version that reads rule files | never, for a server of the list. The rest it decides by its own settings |
| Gemini CLI | allow, ask, never, in a version that reads policy files | the same; never also in an older version, for a server of the list |
| OpenCode | allow, ask, never | allow, ask, never |

Where an agent cannot keep a rule, `aihub.py tools` and the page say so. For a "never" they say **NOT KEPT**: do not count on it there.

A rule looks at how a command begins. It is a guard against mistakes. An agent that writes the same thing another way (`sh -c "git push"`, a script) is not stopped by it. Allowing `bash`, `python3` or `sudo` by itself allows
everything, and the page warns you.

## On a computer

```
aihub.py tools                        what would change here
aihub.py tools apply                  write it, after a question
aihub.py tools undo                   the files as they were before the last apply
aihub.py tools apply --tighten-only on|off
aihub.py tools check                  did a server change its tools
aihub.py tools report on|off
aihub.py tools off
```

- **Only a person says yes.** `apply` needs a terminal and turns an agent away. The hub cannot make a computer apply, and has no way to ask it to.
- **`--tighten-only on`** lets one thing come by itself: less. A server that leaves the list goes, a rule gets stricter. A new server, another command and a looser rule never come by themselves, nor does a server or an "allow" that you took out by hand, nor any of them for an agent you installed later.
- **Your own entries stay.** An entry of yours with the same name is shown and left alone. `allow` and `ask` from the list do not beat a rule you wrote yourself in OpenCode and Gemini (one for everything, `"*"`, they do); `never` does everywhere, and where an entry of yours undoes it, that is said.
- **Your files stay yours.** Only the entries that change are touched: comments, spacing and line ends stay. A file that cannot be read is left as it is. If an agent writes its file while you read, the change is worked out again, and if it would be another one, nothing is written.
- **Undo** puts each file back to the byte. Where a file changed since, only what came from the list goes out. Ten steps back; those that came by themselves are dropped first.
- Never touched: files in a project, the hub's own server `ai-workspace`, and Docker workers, which have [a setup of their own](opencode-config.md).

## When a server changes its tools

A tool server says anew what its tools are each time it starts, and agents do what those words say. `aihub.py tools check` starts each server of the list that you said yes to here, asks for its tools and stops it. The first look is what you allowed. Later:
"The tools of github changed since you allowed them", with the names that are new, gone or worded anew, there and on the page. It blocks nothing. `aihub.py tools check --ok` accepts them as they are; `--weekly on` looks once a week.

## What the hub hears

With `report on`: for each agent the names of its servers and how they start, and its rules. Left out on the computer, before anything is sent: every value of a key or a header, and every word that looks like a secret or stands where a password is given, shown as "(left out)". Without it, once you applied the
list: which version holds there, what an agent cannot keep, and whether a server changed its tools. `aihub.py tools off`: nothing any more.

## Who

Owners write the list, for the computers of the hub's own account. On a hub for several people, other people's computers get none of it, and their settings are not shown. No key and no agent can read the page or change the list.

## If something is wrong

- **"Needs a newer AI Hub client":** `aihub.py update` there.
- **"you have one of your own by that name":** take your entry out there and apply again, or leave it: then that computer keeps yours.
- **OpenCode, "is one word there":** its `permission` says `"allow"` for everything. Write it as `{"*": "allow"}`, then rules can go beside it.
- **A server that needs a key does not start:** `aihub.py secrets list` shows what the computer has. The name must be allowed for `tools:<server>`.

*Code: `hubstore/tool_list.py` (tables `tool_lists`, `tool_reports`), `hubweb/tool_ops.py`, `static/js/tool-list.js`, `client/aihubclient/tool_list.py`, `tool_files.py` and `tool_check.py`. For scripts: `tool_list`, `tool_list_set`, `tool_list_back` (portal, owners).*
