# Open previews on other devices (hub 1.246.0, client aihub-1.94.0)

A task's preview ([acceptance.md](acceptance.md), Previews) runs on one computer and answers only there. This lets you look at it on your phone or any
other device for a while, through the hub and after signing in. It is **off** until you turn it on.

## Turn it on

1. In the hub: **Settings, Projects, Open previews on other devices**, tick the switch. The hub asks for a recent sign-in.
2. On each computer that runs previews, with client aihub-1.94.0 or newer: `python aihub.py deploys previews on`. The hub cannot do this for you.
   `status` shows it, `off` stops it. It is kept in `agent.json` as `"deploys": {"previews": true}`.
3. On a hub for more than one person, also tick each project whose members may open its previews, and choose the longest time.

What turning it on does: a preview you open is passed from its computer, through the hub, to your browser, until the time you chose is up. No port is
opened on the computer, on your router or on the hub, and no other page on that computer can be reached.

## Open one

- On a running preview in a task's pop-up, or on the page of a decision about its change, press **Open on this device**. Choose how long (1 hour unless you
  change it, at most 8) and press **Open on this device** again.
- On your phone: the same page shows a code. Point the camera at it, sign in, press Open. The code holds the page of the hub, not a way in.
- **Close everywhere** ends it at once, on every device you opened it on. It also closes when its time is up, when the preview is taken down, when a switch goes off, and when
  you lose access to the project or an owner pauses your sign-in. Changing a setting leaves every other open preview alone.
- The task's pop-up and the settings show who has a preview open, and owners can close anyone's. Each opening and closing is in the audit trail.

On a hub for more than one person, members see **Running previews** on their own page, for the projects they belong to.

The page is work nobody has reviewed. Do not type a password or anything private into it.

## What works, and what does not

Pages, scripts, styles, pictures, forms, calls to the app, redirects within it, files up to 25 MB, and event streams all work.
The app's own cookies work too: the hub keeps them in memory while the preview is open.

| It does not work | Why, and what to do |
|---|---|
| Live connections both ways (WebSocket) | The page says so. Open the preview on its own computer for that part |
| Files from other sites (a CDN, web fonts) | Blocked. The page offers **Allow them and reload**; those sites can then learn what the page shows |
| Apps with their own page addresses (a single-page router that expects to be at `/`), saved storage, background workers | In the hub's own page the app has no address of its own. Give previews one, below |
| New windows, saving files, frames within the page | Not allowed there |
| Requests over 10 MB | Too large to pass on |
| Pages, styles and scripts over 2 MB | Shown, but addresses in them that start with `/` are left as they are |

When the computer is off or asleep, when its app has stopped, or when its owner has not allowed it, the page says which one it is and goes on by itself later.
When the computer took a request and nothing more came, it says just that: its connection may have dropped, or the app may be very slow.

## An address of their own, for apps that need one

Without it, a preview is shown in a frame of the hub's page. With it, each opened preview gets its own name, such as
`p1a2b3c4.previews.example.net`, where cookies, storage and root addresses work as they do at home. It opens in a tab of its own, and the hub's page stays open to close it.
**Go to the page** there opens it again and leaves the time as it is, unless you choose another.

1. Take a name on **another domain** than the hub's. The hub refuses one on its own: a page there could change the hub's sign-in cookies.
2. Point that name and every name under it (`*.previews.example.net`) at your proxy, with a certificate that covers them. That needs a wildcard certificate.
3. Let the proxy send those names to the hub as they are, with no sign-in of its own and without the hub's token:

```nginx
server {
    listen 443 ssl;
    server_name .previews.example.net;
    ssl_certificate     /path/to/wildcard.pem;
    ssl_certificate_key /path/to/wildcard.key;
    client_max_body_size 12m;
    location / {
        proxy_pass http://ai-hub:8790;
        proxy_set_header Host $http_host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header Authorization $http_authorization;
        proxy_buffering off;
    }
}
```

4. Enter `previews.example.net` in **Settings, Projects, Open previews on other devices**, under *For apps that need their own address*.

Nothing of the hub answers under those names, however they are written, and an address there lets one person in, once. The hub takes the `Domain` out of the
cookies an app sends, so each preview keeps its own. A page's own script can still set a cookie for every name under that host: do not open a preview you
distrust beside one you signed in to.

## If nothing shows

- The page needs no new proxy block: its address starts with `/oauth/`, which every proxy setup of the hub already passes on.
- A proxy of your own that adds a `Content-Security-Policy` or `X-Frame-Options` to everything can keep the frame empty. Leave `/ai/oauth/` out of that.
- A page whose app shows nothing at `/` shows nothing here either.

## How it is kept apart

- **From the hub.** Every answer of a preview carries `Content-Security-Policy: sandbox` without `allow-same-origin`, and the frame says the same. A browser gives
  such a page an origin that equals no other, so it cannot read the hub's cookies, storage or answers. Its headers also let it call, load and send forms to
  its own address alone. The hub's session cookie is `SameSite=Strict`, and the hub refuses any change without its own page's `Origin` and header.
- **From your network.** The computer decides what a request reaches: `127.0.0.1` alone, and there only a port that Docker says this preview's container publishes.
  Redirects are not followed. An app in a preview can still reach what any container on that computer reaches, as before.
- **Addresses.** The address of an opened preview is made for one person's press, is never stored or shown, and stops with the opening. Someone who got hold of it
  while it is open could see that page and nothing else. Your sign-out does not close a preview: press Close everywhere.
- **Nothing stays.** Nothing is cached or indexed, no service worker can be set up, and no referring page is sent.
- **Limits.** 25 MB for one answer, 10 MB for one request, 40 seconds for an app to begin. The computer works on 8 requests at once for each preview (3 of them
  event streams), so one that hangs holds up no other.
- **The hub stays free.** Pages are read in small pieces between the hub's other work, one at a time. Answers a browser has not taken yet use at most 24 MB of the hub's
  memory for one opened preview and 64 MB for all; the computer waits with more. A page that takes nothing for 30 seconds loses that answer.
- **Uploads.** An upload takes its room before it is read: 4 at once and 20 MB for one opened preview, 40 MB for all. One that finds none within 10 seconds is told to try
  again. Forms and calls up to 64 KB never wait for another preview. A slow upload keeps no upload of the hub's own waiting.

The computer asks the hub for requests with one call that waits up to 25 seconds, and only while it runs a preview that may be opened. Waiting costs the hub an
idle connection. Each call says what arrived last and which program asks, so a request lost with a dropped connection is sent once more. Two programs that share one key do
nothing twice: only requests that change nothing go to the second one.

## Beside a plugin's screen (hub 1.312.0)

A plugin with the permission to show previews, such as [Point and fix](point-and-fix.md), can ask the hub to show a preview beside its screen. Everything above holds
there too: the same switches, the same locked frame, the same hours. It opens for one hour and closes when you leave the screen, unless you had it open already.
When you close or reload the whole browser tab, it ends with its hour or when you press Close under Open previews.
The hub asks before it starts or stops a preview, and it never tells the plugin the address. An app and a plugin that were written to work together could still
send each other messages, so give only plugins you trust the permission to show previews.

- **Picking.** The plugin learns what you click only while the bar above the app says that picking is on. A click then goes to the plugin and not to the app. It
  gets the kind of element, its text, a short piece of its markup, where it is on the page, its look, and the source file when a development build names one.
  What you typed into fields is left out. **Stop picking** or Esc ends it.
- **An address of their own.** Beside a screen, a preview always shows in the hub's own page, also when previews have an address of their own, because only there can
  the hub hear a click. An app that needs its own address may not work there: open it from its task, and use a picture for the plugin.

Admin calls: `preview_open_settings()`, `preview_open_set(on, longest, host)`, `preview_open_project_set(project_id, on)`, `board_preview_page(id)`,
`board_preview_open(id, hours, service, outside)`, `board_preview_enter(opening)`, `board_preview_close(opening)`, `board_preview_openings(task)`.
