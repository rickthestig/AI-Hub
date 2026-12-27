# Put it online

Hub 1.333.0. A web page an agent made gets an address you can send to anyone. They open it on a phone or a computer, without an account.

It is **off**, and does nothing, until an owner gives it an address of its own and switches it on. That takes the hub's own sign-in (Settings, Account, Sign-in and passkeys), so that the hub knows it is you. After that, nothing goes online by itself either: an owner looks at
what would go, and presses. No agent, key or script can do it.

It is for web pages: an `.html` file with its styles, scripts, pictures, fonts and sound or video. An app that needs a program running behind it is not covered.

## Put a page there

1. Open the project, then its **Tools**, **Put it online** (or its **Settings** tab). Press **Put a page online**.
2. Choose the page to start with. The hub lists what goes along: the page and every file it names. Tick more, or take some off.
3. Give it a name. The first one has a few letters nobody guesses. A name people can guess gets visitors you did not send.
4. Choose when it goes away: when you take it down, or after 1, 7, 30, 90 or 365 days.
5. Press **Put it online**. The hub says once more what goes where, and asks you to sign in again if that was a while ago.

You get the address, like `https://garden-k7m2xq.pages.example.net/`. The hub sends it to nobody: that is up to you.

## What stays off, and what the hub asks about

| The hub finds | What happens |
|---|---|
| A private file (keys, `.env`, databases), a file whose name starts with a dot, or a kind of file a page cannot show | It never goes |
| A password or a key in a file | The file never goes |
| A field for a password, a card number or a code sent by text, a sign-in page, a page that passes itself off as a known company, or one that jumps to another site | The page does not go online |
| Something that looks like a password, the name of a computer, a person or another project of this hub, a picture that says where it was taken, a known brand's name, a form that sends to another site, a script nobody can read | The hub shows it and asks for your tick |

These checks read the files. They find the plain cases, not somebody who hides one on purpose, so look at the page yourself before you send it.

**Other sites.** A page may load only from its own address. If it asks for others, like fonts or a map, the hub lists them, and you tick those it may use. Each of
those sites sees who opens the page.

## While it is online

- **It is a copy.** The page stays as it was, whatever agents change in the project. The list says how many of its files are different now. **Update** shows what
  changed, looks through the files again and puts the new version at the same address.
- **What is public** stands in the project under Put it online, in **Settings, Security, Pages people outside can open**, and on
  [Open to the outside](open-to-the-outside.md): the address, which revision, since when, until when, and how often it was opened. The hub keeps no visitor's address.
- **Take down** is one press. The address shows nothing from then on, and the copy stays here so that an owner can put it back. **Remove** deletes the copy too.
- **Take every page down** in Settings, Security stops them all, and so does **Close every link and page**.
- Search engines are asked to leave the pages out. Most do.

On a hub for more than one person, owners put pages online, update and change them. Security admins can take them down and remove them. Auditors read the list. Each step is in
the audit trail.

**Limits:** 300 files and 25 MB for a page, 10 MB for a file, 30 pages, 2 GB sent for a page in a day. A page with more visitors than the hub can serve tells some of them to come
back later, and the hub itself goes on.

## Set up the address, once

A page runs scripts that an agent wrote. Under the hub's own domain they could get at your sign-in there, so the pages need **another domain**, not only another name under
the same one. One you have and do not use is fine. The hub refuses a name on its own domain, and on the domain for [previews](open-previews.md).

In these steps `example.net` stands for that domain.

1. **In the hub:** Settings, Security, **Pages people outside can open**, **Pages online**. Enter `example.net` and press **Save address**. From now on, nothing of the hub answers under
   that name. Do this before the next steps.
2. **DNS:** point `*.example.net` at the same place as your hub: a CNAME to the hub's name, or an A record with the same address. If your hub's name is proxied by Cloudflare, proxy this one too.
3. **Certificate:** you need one that covers `*.example.net`. In SWAG: add `*.example.net` to `EXTRA_DOMAINS`, keep `VALIDATION=dns`, and make sure the DNS token it uses may change that
   domain too. Then recreate the SWAG container.
4. **Proxy:** send those names to the hub as they are. Add no sign-in, no token of the hub's and no caching. In SWAG, save this as `config/nginx/site-confs/ai-hub-pages.conf` and restart SWAG:

```nginx
server {
    listen 443 ssl;
    listen [::]:443 ssl;
    server_name *.example.net;
    include /config/nginx/ssl.conf;
    location / {
        resolver 127.0.0.11 valid=30s;
        set $pages_upstream http://ai-hub:8790;
        proxy_pass $pages_upstream;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

5. **Try it:** in the same place in the hub, open the check page, `https://check.example.net/`. It says that the address works, and the hub shows when it was last opened.
6. Press **Switch pages online on**.

Outside SWAG, replace the `include` line with your own `ssl_certificate` and `ssl_certificate_key`, and `ai-hub:8790` with where your hub listens.

**With Cloudflare in front**, use names straight under the domain, as above. Its free certificate covers `*.example.net`, not `*.pages.example.net`. Do not add a rule that caches everything
for this domain, or a page you took down could still show for a while.

**A name for one part only**, like `pages.example.net`, works too when your certificate covers `*.pages.example.net`.

To take it all away: switch pages online off, remove the DNS record and the proxy's part, then the address in the hub. Nothing of the hub answers under an address that pages had before.

## How it is kept apart

- **From the hub.** Every request for a name under that domain goes to the pages alone, before the hub looks at anything else in it: no sign-in, no key, no call, no file of a project, and no part of the portal
  answers there. The page's part of the hub reads two tables, with copies of the files that were put online.
- **From your sign-in.** Another domain is another site to the browser. The hub's session cookie is not sent there, and a page there cannot read or change it. The hub's portal cannot be shown inside a page.
- **From each other.** Each page has a name of its own, so its storage is its own. A script can still set a cookie for every page under the same domain, and pages here are not built to keep anything private in one.
- **From other sites.** The page's rules (`Content-Security-Policy`) let it load, call and send forms to its own address and the sites you ticked. It gets no camera, microphone, location or payment. It can still
  lead a visitor on to another site by a link.
- **From the hub's work.** Only reading is answered. Requests have limits for each visitor, each page and all together, and a visitor who takes nothing is let go, so a flood does not hold up the portal or the agents.
- A name that is wrong, taken down, ended or switched off gives the same short answer, which says nothing about the hub.

Admin calls: `online_get(project_id)`, `online_look(project_id, start, revision, files, hosts, name, id)`, `online_put(...)`, `online_update(...)`, `online_set(id, name, expires_days, on)`,
`online_down(id)`, `online_remove(id)`, `online_hub_set(on, host)`. The ones that open something work only from a signed-in page.
