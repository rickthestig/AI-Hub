# Invite someone with a link

Hub 1.332.0. On a hub for more than one person you can let somebody in without a company sign-in: you make a link, they open it, make a passkey on their own device, and sign in with that from then on. It is off until you turn it on, and nothing changes for you or for the people who are here.

## Turn it on

You need a hub for more than one person (Settings, Teamwork, Hub mode) and the portal's own sign-in on (Sign-in and passkeys, Portal sign-in). Then open **Settings, People, People, Invite links** and press **Turn on invite links**. Only the hub's own account can do that, with a fresh sign-in.

## Invite somebody

1. Give their name, their role on this hub, and the projects they may use with a role in each. This is what they get; the link itself says nothing of it and cannot change it.
2. Choose how long the link works: an hour, a day, three days or a week.
3. Press **Make the link**. The link and a six-digit code show once. The hub keeps neither, and it sends nothing: you do.
4. Send the link, and tell them the code another way, such as a call.

You can switch the code off for somebody beside you. Whoever opens the link first is then that person. A link for a hub admin always has the code.

## What they see

The page says whom the invite is for and who made it, asks for the code, and lets their device make a passkey: a fingerprint, face or PIN, or their password manager. Then they are in, on their own page. Next time they open the hub and choose **Sign in with your own passkey**. They connect their Claude app and computers from their page, as people with [team sign-in](team-sign-in.md) do, and confirm with the passkey where a step needs a fresh sign-in.

Their page asks them to add a second passkey on another device. It is the only way back in without you.

## When something goes wrong

| What | What happens |
|---|---|
| The link went to the wrong person | They need the code too. Five wrong codes end the link, and "This is not me" ends it at once. Both send the alert about people, to whoever gets it. |
| You want it back | **Take back** ends the link for good. The person stays on the list without a way in. |
| They lost their passkey | **Lost passkey** beside their name. Their passkeys are forgotten and their browsers signed out before you get the new link. Make sure first that it is really them: there is no other way back in, on purpose. |
| A device was stolen | The same, and also revoke the keys of their computers and apps on their row under People. A lost passkey does not end those. |
| They leave | **Offboard**, as for anybody: passkeys, an open link, sessions and keys all end. |
| You turn invite links off | Open links end for good and everybody who came with a passkey is signed out. Their passkeys work again when you turn it back on; the keys of their computers and apps go on working. |

A link also ends when its person is turned off, when the co-owner who made it is turned off or stops being an owner, and when the hub goes back to one person or starts from a backup.

## Beside your sign-in provider

One way in per person. When somebody signs in with your provider, or your identity provider provisions them (SCIM), their passkeys here are forgotten and no link can be made for them, so that an account closed there stays closed here. Taking the provider away later does not bring the old passkey back.

The [sign-in rules](signin-rules.md) for how long a browser stays signed in, the use notice and people who are not used count for them as for team sign-in. A passkey needs the device's own check of the person every time, which is what rules that ask for a strong sign-in want; the rules about acr and amr values are the provider's and do not apply here.

## Who may do what

The hub's own account turns it on and off. Owners make links, each with a fresh sign-in, never for themselves. People admins and security admins take links back, people admins also forget a passkey; neither touches a hub admin's. Auditors look.

Every link made and taken back, every try and every sign-in is in the audit trail, never with the address or the code. Open links stand under [Open to the outside](open-to-the-outside.md).

## How it works

- `hubstore/invites.py`: the links. 256 random bits, kept as a hash, used once; the code is kept as a hash that needs the link to check. `hubstore/person_passkeys.py`: people's public keys, who may use them, and the questions asked of a browser (once, five minutes).
- `hubweb/invite_web.py`: `/oauth/invite` and `/oauth/person`. The invite stands after the `#` of the address, so proxies, logs and link previews never see it, and opening the page uses nothing up. `hubweb/person_keys.py` checks what the browser answers.
- A person's session is a team sign-in session with the provider `hub:passkey`, so roles, step-up, the stop switch and offboarding treat it as any other.
- Taking a passkey away also ends the key the person's page works with and the app approvals that wait, so a call already on its way finds nobody.
