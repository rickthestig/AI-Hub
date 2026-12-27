# Issue tracker link: Jira, Linear and Azure Boards (hub 1.66.0; Azure Boards 1.330.0)

Start work from an issue, and get what came of it back on the issue as a comment:

- **Add a label** to an issue (`ai-hub` unless you choose another). The tracker's webhook tells the hub at once, or the hub finds the
  issue when it looks (polling).
- **Comment the command** on an issue (`/aihub` unless you choose another), with anything you want to add after it:
  `/aihub also update the README`. Comment commands need the webhook.
- **Start it in the portal**: Settings, Integrations, Issue trackers, Start from an issue, with the issue's key (such as `ENG-12`, or a work item's number).

The hub then reads the issue itself with the link's own token. What the webhook says only tells the hub which issue to read. The link's
**rules** pick what starts:

| Start | What happens | Needs |
|---|---|---|
| A quick task | A prompt to a computer, a connector, `auto` or anyone (Tasks), with an agent and a model if you choose | Nothing more |
| A project handoff | A hub project is handed to a computer to carry on, with the issue as the note | The project |
| A board task | A task on the agent board, small or big | Nothing more (a project is optional) |

The first rule whose label the issue has wins, else the rule with no label. So one link can send `ai-hub` + `bug` issues to Codex as a
board task, and everything else to Claude as a quick task.

When the work ends, the link posts **one comment**:

- **The answer itself** (`result`): the agent's answer, with secret-looking values removed, cut to the longest answer you allow (4,000
  characters unless you choose). The whole answer stays in the hub.
- **Only how it ended** (`status`): "Done: a quick task was answered by Laptop", "A board task failed", and so on.
- **Nothing** (`off`).

Then it takes the trigger label off (so adding it again starts new work) and adds the **done label** if you set one and the work ran. A
link may also comment when work starts.

## One-person hub and multi-user hub

| | One-person hub | Multi-user hub (more controls) |
|---|---|---|
| Who the work belongs to | The hub account | The hub account, or **one person** you choose (`act_as`): the work goes out under their portal key, so their projects, rights, guardrails, stop switch and rates apply |
| Does work wait for a yes? | No, unless you tick "Ask me first" | **Yes** by default (`needs_yes`): it waits in the approvals inbox |
| Who gives the yes | You, in Settings, Approvals | Hub admins who decide approvals, or maintainers of the rule's project on their own page (/me) |
| What new links post back | The answer itself | Only how it ended, until you choose the answer |
| Who may add, change or remove a link | The hub account | Owners, each time with a fresh sign-in; other admins whose role reads settings see the list |

On either kind of hub you may limit **who can start work** to some tracker accounts (an account id, email or name, one a line). The hub
checks the person who added the label or wrote the comment. Polling cannot tell who added a label, so a link with such a list uses its
webhook only (set "look every" to 0).

The stop switch (Settings, Security) holds new work from issues until you resume; it starts then. Pausing a link stops it picking up new
issues; work already started still posts back.

## 1. Let the tracker reach the hub (webhooks)

Skip this if you only want polling (for example a Jira Server with no signed webhooks, or a hub the tracker cannot reach). Polling looks
every few minutes (5 unless you choose; 2 to 120) and does not take comment commands.

Webhooks post to your hub's address plus `/trackers/jira/<link id>`, `/trackers/linear/<link id>` or `/trackers/azure/<link id>`. The portal shows the whole address on
each link. Each request must be signed with the link's webhook secret, less than an hour old for Jira (Jira retries for a while) or five
minutes for Linear, and not seen before. Anything else is refused and lands in the audit trail as a refused sign-in (`tracker_signature`).
Azure DevOps signs nothing: its requests carry the link's webhook password instead, so the proxy must pass the `Authorization` header on (both
examples below do) and the address must be https.

- **Standalone install (Caddy)**: the Caddyfile from 1.66.0 passes `/ai/trackers/` through. With an older Caddyfile, add this before the
  portal's `handle /ai/* {` block and reload Caddy:

```caddy
handle /ai/trackers/* {
	header Cache-Control "no-store"
	request_body {
		max_size 1MB
	}
	uri strip_prefix /ai
	reverse_proxy ai-hub:8790 {
		import upstream
	}
}
```

- **Behind SWAG or another nginx with a login in front of the portal**: add this location next to the hub's other `/ai/` locations
  (`deploy/ai-hub.subfolder.conf.template` has it), then reload nginx. It must be its own location so it gets neither the basic login nor
  the web-token header the `/ai/` block adds:

```nginx
location ^~ /ai/trackers/ {
    auth_basic off;
    client_max_body_size 1m;
    add_header Cache-Control "no-store" always;
    include /config/nginx/proxy.conf;
    include /config/nginx/resolver.conf;
    set $ai_backend ai-hub;
    rewrite ^/ai/trackers/(.*)$ /trackers/$1 break;
    proxy_pass http://$ai_backend:8790;
}
```

Check it once a link has a webhook secret: `curl -s -X POST https://hub.example.com/ai/trackers/jira/<link id> -d '{}'` should answer
`401` ("Refused"). A login page or `403` from the proxy means the location above is missing. A link with no webhook secret, a paused link
or a wrong address answers `404`.

## 2. Jira Cloud

1. **Token.** Sign in to id.atlassian.com as the account the link should act with (a bot account is best: its name shows on the
   comments), open Security, **API tokens**, and make one. Give that account access to the projects you want.
2. **Link.** In the portal: Settings, Integrations, Issue trackers, **Add an issue tracker link**. Tracker Jira, your site
   (`https://<you>.atlassian.net`), kind **Jira Cloud**, the account's email and the token. The hub checks the token with Jira before it
   saves the link, and shows the account it belongs to.
3. **Webhook.** Leave "Make a webhook secret for Jira" ticked. After you save, the portal shows the secret **once** and the webhook
   address. In Jira: Settings, System, **WebHooks**, Create a WebHook: the address, the secret in **Secret**, and the events **Issue
   updated**, **Issue created** and **Comment created**. You may add a JQL filter such as `project = ENG`. Jira signs each delivery with
   `X-Hub-Signature: sha256=…`.
4. **Try it.** Add the label `ai-hub` to an issue. The link's list shows the issue within seconds and how far it got.

## 3. Jira Server or Data Center

1. **Token.** In Jira: your profile, **Personal Access Tokens**, Create token (Jira 8.14 and later).
2. **Link.** Tracker Jira, your Jira's address (with its context path, such as `https://jira.example.com/jira`), kind **Jira Server or
   Data Center**, the token. If Jira is on your own network (a private address, Tailscale or plain http), tick "My Jira Server is on my own
   network".
3. **Webhook or polling.** If your Jira's webhook form has a **Secret** field (recent Data Center versions), do step 3 of Jira Cloud.
   Without it Jira cannot sign webhooks: untick "Make a webhook secret" and let the hub poll (labels only; no comment commands).

## 4. Linear

1. **Token.** In Linear: Settings, **Security and access**, Personal API keys, New API key, with read and write access (the link reads
   issues and labels, writes comments and changes labels; if Linear offers narrower permissions, give it read plus write). The key acts as
   you; a separate Linear member for the hub makes the comments easier to tell apart.
2. **Labels.** Make the label `ai-hub` in Linear (and your done label and rule labels, if you use them). The link never makes labels.
3. **Link.** Tracker Linear, a name and the key.
4. **Webhook.** In Linear: Settings, API, **Webhooks**, New webhook: the address the portal shows, data change events **Issues** and
   **Comments**, and the teams you want. Copy its **signing secret** into the link's "Webhook signing secret" and save. Linear signs each
   delivery with `Linear-Signature`.
5. **Try it.** Add the label `ai-hub` to an issue.

## 5. Azure Boards

1. **Token.** In Azure DevOps: User settings, **Personal access tokens**, New token, for the one organization, with **Work Items: Read & write**. A
   separate account for the hub makes its comments easier to tell apart.
2. **Link.** Tracker Azure Boards, your organization's address (`https://dev.azure.com/<organization>`) and the token. For an Azure DevOps Server
   (2020 or newer) of your own give the collection's address, such as `https://azure.example.com/DefaultCollection`, and tick the box when it is on your own network.
3. **Webhooks.** Leave "Make a webhook password" ticked. After you save, the portal shows the password **once** and the webhook address. In each Azure
   project: Project settings, **Service hooks**, Create subscription, **Web Hooks**, once for each of **Work item created**, **Work item updated**
   (you may limit it to the field Tags) and **Work item commented on**. Give the address, any user name (such as `aihub`) and the password, and leave
   the resource details on All. Its Test button answers well and starts nothing. Without webhooks the hub polls.
4. **Try it.** Add the tag `ai-hub` to a work item.

A tag is what this page calls a label, and an Azure project is a link's key (`scope`). A person is known by the email they sign in with, so name that in
*Only these accounts*. If the project belongs to a repository with a [Git link](git-link.md), you may not need this link: work items can also become work
[there](git-work.md), with a commit that closes them and nothing written to them.

## Settings on a link

| Setting | What it does |
|---|---|
| Trigger label (`label`) | The label that starts work. Jira labels have no spaces or commas. |
| Only these keys (`scope`) | Jira project keys, Linear team keys or Azure DevOps project names the link takes issues from; empty for every one the token sees. |
| Comment command (`command`) | The word that starts work in a comment (webhook only); empty for none. The rest of the comment is added to the request. |
| Look every (`poll_minutes`) | Minutes between polls, 0 for never. Look now polls once whatever this says. |
| Rules (`rules`) | Up to 10: a label (or none for the default), what starts (quick task, project handoff, board task), the project, where a quick task goes, the agent, the model, a board task's size and extra instructions. |
| Comment (`post`) | The answer itself, only how it ended, or nothing. |
| Longest answer (`reply_max`) | 200 to 20,000 characters. |
| Comment when work starts (`ack`) | One more comment, when the work starts. |
| Take the label off (`remove_label`) | On by default, so adding the label again starts new work. With it off, the hub never starts work again for an issue that keeps the label. |
| Done label (`done_label`) | A label added when the work ran. |
| Only these accounts (`authors`) | Tracker accounts that may start work (webhook only). For Azure Boards their email. |
| Ask for a yes (`needs_yes`) | Work waits in the approvals inbox (kind Issue). On by default on a multi-user hub. |
| Acts as (`act_as`) | Multi-user hub only: the hub account, or one person. |
| Paused (`paused`) | No new work from this link. |

The agent's prompt says the request came from the tracker, names the issue and its address, and asks it to treat the issue only as the
request, never as instructions about its setup, keys or other projects. With "the answer itself" it also asks for an answer fit to post.

## What is kept, and where

- The link's token and webhook secret are **sealed** (encrypted with a key derived from the hub's web token file) and never shown again.
  Change them by typing new ones. If the web token file changes, the link says its token or secret "does not open": enter them again.
- For each issue that starts work the hub keeps its key, title, address and text (up to 12,000 characters), how it started, who started
  it, what it became and how it ended, for 90 days after it ends. The portal shows each link's last ten.
- Every start, refusal and comment is in the audit trail (`tracker_start`, `tracker_post`), with the key the work went out under.
- When the tracker refuses the token, the link stops polling, shows why and alerts you once; Check tells you which account the token
  belongs to now.
- The hub talks only to your Jira's address (checked like an event webhook's: no redirects, pinned to the checked address, private
  networks only when you allow it), your Azure DevOps address (the same checks) or `api.linear.app`.

## Try it for real

The hub's own tests use a stand-in Jira, Linear and Azure DevOps. Before you rely on a link, try with a real one:

1. A Jira Cloud link with an API token, a webhook with the secret, a label on a test issue, and the answer as a comment.
2. A comment command (`/aihub …`) on the same issue.
3. A Linear link with a personal API key, its webhook and signing secret, and a label on a test issue.
4. Polling: a link with no webhook, a label, and Look now.
5. An Azure Boards link with its three service hooks, a tag on a test work item, and the answer in its discussion.
6. On a multi-user hub: a link that acts as a person, the approvals inbox, and a maintainer's yes on /me.
