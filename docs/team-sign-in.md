# Team sign-in with SSO (hub 1.44.0)

On a hub for more than one person, the people you add can sign in themselves through your company's sign-in provider (any OpenID
Connect provider: Microsoft Entra ID, Google, Okta, Keycloak and others). Each person gets their own page on the hub (`/me`): only the
projects they are a member of, with the role they have there, their own computers and keys, the client to download (hub 1.335.0), their own Claude app connection, and the
approvals they may decide. Their groups at the provider can set their role on the hub and in single projects.

You, the owner, keep signing in with your passkey or password and authenticator code. Team sign-in never makes anyone the owner, never
opens your portal and never replaces your own sign-in, so a provider that is down or misconfigured cannot lock you out.

No provider? [Invite links](invite-links.md) let single people in with a passkey instead.

## Before you start

- The hub is multi-user: Settings, Teamwork, Hub mode, "More than one person". On a one-person hub there is no team sign-in, and the
  settings you made are kept for when you switch back. A one-person hub can still sign *you* in with your own provider: see
  [Your own provider on a one-person hub](#your-own-provider-on-a-one-person-hub-hub-1470).
- Portal sign-in is on (Connect devices, portal sign-in; first-run installs have it on already). With only a proxy login in front of the
  portal, everyone past the proxy is the owner, so the hub offers no team sign-in until portal sign-in is on.
- Open Settings, People, Team sign-in and copy the **Redirect address**. It is your hub's address followed by `/oauth/sso-callback`, for
  example `https://hub.example.com/ai/oauth/sso-callback`. Every provider needs it exactly.

## Register the hub at your provider

The hub signs people in with the authorization code flow, PKCE (S256) and a nonce, as a confidential web app with a client secret (or a
public client, auth "none", if your provider requires that). It needs the scopes `openid email profile` and, for role rules, a claim that
lists the person's groups (usually `groups`).

### Microsoft Entra ID

1. Entra admin center, App registrations, New registration. Supported accounts: this organizational directory only. Redirect URI: Web,
   the hub's redirect address.
2. Certificates & secrets, New client secret: copy its **Value** (not its ID).
3. Token configuration, Add groups claim: Security groups, and for the ID token choose Group ID.
4. In the hub: issuer `https://login.microsoftonline.com/<tenant id>/v2.0`, client ID = the Application (client) ID, the secret.
5. Rules use the groups' **object IDs** (Entra sends IDs, not names). A person in more than 200 groups gets no groups list from Entra
   (its "overage" marker): assign the groups to the app (Token configuration, "Groups assigned to the application") to keep it short.
6. Entra does not mark emails as verified. Add the optional claims **email** and **xms_edov** to the ID token (Token configuration, Add
   optional claim, ID): with `xms_edov` true the hub counts the email as verified (hub 1.46.0), so "Only these email domains", invites
   by email and provisioned people work. Without it, use groups and the default role; the issuer already admits only your tenant.

### Google (Google Workspace)

1. Google Cloud console, APIs & Services, Credentials, Create credentials, OAuth client ID, Web application. Authorized redirect URI:
   the hub's redirect address. The consent screen can be Internal (Workspace accounts only).
2. In the hub: issuer `https://accounts.google.com`, the client ID and secret.
3. Google sends no groups. Leave "Groups claim" empty, set "Email domains" to your Workspace domain, and either give everyone a default
   role (viewer is the safe choice) or turn "Create a person on their first sign-in" off and invite each person by email.

### Okta

1. Admin console, Applications, Create App Integration, OIDC, Web Application. Grant type: Authorization Code. Sign-in redirect URI: the
   hub's redirect address. Assign the people or groups who may use it.
2. Sign On tab, OpenID Connect ID Token: Groups claim type Filter, claim name `groups`, Matches regex `.*` (or a narrower filter).
3. In the hub: issuer `https://<your org>.okta.com` (or a custom authorization server such as `https://<your org>.okta.com/oauth2/default`,
   whose own groups claim you then add under Security, API), the client ID and secret.

### Keycloak

1. In your realm: Clients, Create client, OpenID Connect, client ID for example `ai-hub`. Client authentication on; Standard flow only
   (turn Direct access grants off). Valid redirect URIs: the hub's redirect address. Web origins: your hub's origin.
2. The client's Advanced tab: Proof Key for Code Exchange Code Challenge Method `S256`.
3. Client scopes, the client's dedicated scope, Add mapper, By configuration, Group Membership: name and token claim name `groups`,
   Full group path off, Add to ID token on, Add to userinfo on.
4. Credentials tab: copy the client secret.
5. In the hub: issuer `https://<keycloak host>/realms/<realm>` (older Keycloak versions: `/auth/realms/<realm>`). Group names from
   Keycloak work with or without their full path (`/team/devs` matches a rule for `devs`).

### Any other provider

It needs a discovery document at `<issuer>/.well-known/openid-configuration` naming exactly that issuer, https endpoints, the
authorization code flow, and ID tokens signed with RSA, RSA-PSS or EC keys it publishes (the hub never accepts unsigned tokens or shared
secret signatures). Press **Check** in the hub to see what it found.

## Ask for a stronger sign-in

*(hub 1.282.0)* The provider decides how a person proves who they are. The hub can ask it for more, and turn a sign-in away whose ID token does
not show it: Settings, People, Team sign-in and groups, **Ask for a passkey, security key or smart card at the provider**. Leave it empty and nothing changes.

- **acr** is the level the provider says the sign-in reached. The hub sends the values as `acr_values`, or others you name, and accepts a sign-in
  that carries one of them (Entra's authentication contexts, `acrs`, count too). **amr** lists how the person proved it. With both set, both must fit.
- **Okta**: acr `phr` (phishing resistant) or `phrh` (and held in hardware).
- **Microsoft Entra ID**: amr such as `fido` or `mfa`, once the optional claim `amr` is on the ID token; or ask for an authentication context in
  `acrs`. A Conditional Access policy with a phishing-resistant strength is the stronger place to ask for it.
- **Login.gov**: acr `http://idmanagement.gov/ns/assurance/aal/2?phishing_resistant=true`, or `...aal/2?hspd12=true` for PIV and CAC cards.
- **Keycloak**: the names of your levels under Authentication, Step-up, sent as acr.

Smart cards work this way only: the hub reads none itself. Sign in once with the fields empty and look at what your provider sends before you ask
for a value, because a value it never sends turns everyone away. The hub account's own passkey or password does not go through the provider.

## In the hub

Settings, People, Team sign-in, Add a provider: pick the kind under "Start from…" (it fills in the usual issuer and claim), then the
button's name, issuer, client id and secret. Then:

- **Groups to roles**: one rule a line, `group = role` for a hub-wide role, or `group = role @ project-id` for a role in one project. Roles are viewer,
  member and maintainer. A person's hub-wide role is the highest their groups give; in a project they get the lower of that and the
  project role.
  A rule `group = admin owner`, `admin security`, `admin people` or `admin auditor` also makes the group's people hub admins (see
  More than one admin below), for example `it-security = admin security`.
  A rule `group = group g_...` puts the provider group's people into a hub group (its id is in Settings, People, Groups), which then
  gives them its roles in its projects, for example `design = group g_0123456789ab` (hub 1.46.0).
- **Someone no rule matches**: the role they get, or Turn them away.
- **Set roles and rule-made memberships again at every sign-in**: each sign-in sets the role and the rule-made project memberships again from the groups, so taking someone out
  of a group takes the access away at their next sign-in. A membership you or a maintainer set by hand is never changed by the rules.
- **Create a person on their first sign-in**: off means only people you invite sign in. Invite someone you already added (with their keys and
  memberships) by email: their first sign-in with that verified email becomes theirs.
- **Only these email domains**: only verified emails at these domains may sign in.

Save, then press **Check** to fetch the provider's settings and keys now, then share the hub's address with your team. Their sign-in page offers
"Sign in with <name>"; you see each person, their provider and last sign-in under Settings, People.

## What people can do

- Their page: their projects (open and read files), their computers and apps, approve a computer's sign-in code as a key of theirs, make
  a key, connect their Claude app (it becomes a key of theirs, limited like any of their keys).
- When you choose it (Settings, Approvals, "Who decides what waits": maintainers), approve or decline deploys and removals in the
  projects they maintain, never their own.
- Their own alerts (hub 1.49.0): on their phone or computer, and, if you allow it, in their own Discord, Slack or Teams channel, about
  their own work only (handoffs they sent, their agents waiting, failed deploys in their projects, approvals they decide, their keys).
  You choose what they may use in Settings, Alerts and notifications, People's own alerts; nothing goes while your alerts are off.
- Making a key, admitting an app or a computer, deciding an approval and adding a place for their alerts need a sign-in from the last
  five minutes: the page sends them to the provider once more.
- Every sign-in, every refused sign-in, role and membership changes and everything they do is in the audit trail. The stop switch and a
  paused key turn their page away too.

## More than one admin (hub 1.45.0)

Settings, People, Admins: give a person a role. A **co-owner** does everything your hub account does in the portal, except that account's
own sign-in, turning portal sign-in on or off and the hub mode. A **security admin** looks after access, keys, guardrails and the stop
switch, approvals and deploy rules. A **people admin** adds people, their keys, project members and invites. An **auditor** reads and
changes nothing. Admins sign in with team sign-in like anyone else and land in the portal, which shows only their sections.

- Only owners (your hub account or a co-owner) change roles, and nobody changes their own. Removing the last co-owner who can sign in asks
  you to confirm; your hub account always stays an owner.
- Every role change, and an admin losing their way to sign in, is in the audit trail and alerts every destination you set up.
- A role you give by hand is never changed by the group rules. With sync on, a rule-made role goes when the group goes, except the
  last co-owner who can sign in, who is kept (with an alert).

**Break-glass**, Settings, People: seal a one-time code for the day every admin is locked out. It is shown once, whole or in two parts
for two people to keep apart. Keep it offline. While portal sign-in is on, the sign-in page offers "Use the break-glass code": the
right code signs that browser in as your hub account for one hour (enough to add a new passkey or password) and is then spent. Every
use and every wrong code is recorded and alerted, five wrong codes from one address lock the page for ten minutes, and a banner stays
in every admin's portal until an owner acknowledges it. Then seal a new code.

## Groups, offboarding and provisioning (hub 1.46.0)

Settings, People, Groups puts people into groups that you add to projects with a role. **Offboard** on a person takes away everything
they could still use (keys, apps, computers, sign-in, waiting handoffs, locks, an admin role) and keeps their work. Provisioning lets
Okta, Entra ID or another SCIM client create, update, turn off and group people for you. `docs/provisioning.md` has the steps.

## Your own provider on a one-person hub (hub 1.47.0)

Many homelabs already run a sign-in provider (Keycloak, Authentik, Authelia, or an account at Google or Microsoft). On a hub for one
person, you can link your own account there to the hub's account. That one account then signs you in to the portal, confirms it is you
before a sensitive change, and approves apps such as Claude, beside your passkey or password, which keep working. Nobody else at the
provider can get in: the hub checks the account's subject (`sub`) at the issuer and client you linked it with. Treat that account like a
passkey: protect it with your provider's own second factor.

1. Turn on portal sign-in first (Sign-in and passkeys, Portal sign-in). It needs a passkey or a password, which stay your way back in if
   the provider is down.
2. At your provider, register the hub as an app the same way as above (authorization code flow, PKCE S256, the redirect address shown on
   the page). No groups claim is needed. Keycloak: steps 1, 2 and 4 of the Keycloak list; skip the groups mapper.
3. In the hub: Settings, Security, Sign-in, **Your own sign-in provider** (or Sign-in and passkeys, "Sign in with your own provider").
   Add the provider: button name, issuer, client id, and the client secret (or tick "Public client" if the provider gave you none).
4. Press **Link my account** and sign in at the provider with your own account. You need a sign-in from the last few minutes; the page
   asks you to confirm it is you first if not. You come back to the page with the provider marked Linked.
5. Sign out and sign in again with the new button to check it.

Good to know:

- One account per provider. **Link again** replaces it; **Unlink** stops it (your passkey or password and browsers already signed in are
  unaffected). Changing the provider's issuer or client id, or removing it, unlinks it too.
- A provider you add here has no group rules and lets nobody else in. If you later make the hub multi-user, your own account goes back to
  its passkey or password, the link is kept for switching back, and team sign-in through that provider lets nobody in until you set its
  rules under Settings, People.

## Good to know

- To cut someone off at once, offboard them (or only disable them) in Settings, People: their page, keys and apps stop working
  immediately. Removing them from a group at the provider takes effect at their next sign-in, or at once with provisioning; computers
  and apps they connected keep working until you revoke them, disable or offboard the person.
- A browser session lasts at most 8 hours (2 hours idle). Signing out of the provider does not sign them out of the hub; Sign out on
  their page does.
- Removing a provider ends its sessions; its people, their keys and memberships stay.
