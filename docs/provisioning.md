# Groups, offboarding and provisioning (hub 1.46.0)

On a hub for more than one person you can put people into **groups** and give a group a role in a project, take everything away from
someone who leaves with **one press**, and let your company's identity provider (Okta, Microsoft Entra ID or any other SCIM 2.0 client)
**create, update, turn off and group people** for you. On a one-person hub none of this shows; what you set up is kept for switching back.

Who can do what: the hub's own account and co-owners do everything here. A people admin makes and changes groups and offboards people
(never an admin). Only owners set up provisioning and its tokens.

## Groups

Settings, People, Groups: make a group, add people, and add the group to projects with a role (viewer, member or maintainer).

- A person in a group gets the group's role in each of its projects. With their own membership too, the better of the two counts. As
  always nobody gets more in a project than their hub-wide role.
- A project's Members panel shows its groups, and a person who is there through a group says so ("Only through the group Designers").
  Take them out of the group, or take the group off the project, to change that.
- Team sign-in can fill a group: in a provider's rules, `group = group g_...` (the hub group's id, shown in the Groups panel) adds whoever
  signs in with that provider group. With sync on, they are taken out again when the provider group is gone. People you add by hand are
  never taken out by a rule.
- Groups made by provisioning are marked "identity provider": the provider keeps their names and members, and you choose which projects
  they reach.

## Offboarding

Settings, People, the person, **Offboard**. The hub first lists what will go; press **Offboard** again to do it. In one step it:

- disables the person,
- revokes every key they hold: their computers, the Claude and other apps they connected, and their team sign-in (every browser of theirs
  is signed out),
- drops sign-in invites and app approvals waiting for them, and turns down a computer sign-in approved for them that has not finished,
- withdraws handoffs and quick tasks still waiting that they sent or that were sent to them,
- ends their file locks and open intents, and takes away any hub admin role.

Their projects and everything they saved stay, and so do their memberships and groups. Enabling them again (Settings, People) gives back
the same access once they have new keys. Nobody offboards themselves, and the last owner who can still sign in can't be offboarded: make
someone else a co-owner first. Every offboarding is in the audit trail and raises an alert ("A person was offboarded…").

## Provisioning with SCIM

### 1. Let the provider reach the hub

The provider calls your hub at its address followed by `/scim/v2`, for example `https://hub.example.com/ai/scim/v2` (Settings, People,
Provisioning shows yours). It must reach that address from the internet with its own `Authorization` header.

- **Standalone install (Caddy)**: nothing to do; the Caddyfile passes `/ai/scim/` through.
- **Behind SWAG or another nginx with a login in front of the portal**: add this location next to the hub's other `/ai/` locations
  (`deploy/ai-hub.subfolder.conf.template` has it), then reload nginx:

```nginx
location ^~ /ai/scim/ {
    auth_basic off;
    client_max_body_size 2m;
    add_header Cache-Control "no-store" always;
    include /config/nginx/proxy.conf;
    include /config/nginx/resolver.conf;
    set $ai_backend ai-hub;
    rewrite ^/ai/scim/(.*)$ /scim/$1 break;
    proxy_pass http://$ai_backend:8790;
    proxy_set_header Authorization $http_authorization;
}
```

The hub itself checks the provider's token on every call; the proxy login is turned off only for this path.

### 2. Settings in the hub

Settings, People, Provisioning (owners):

- **Role for new people**: their hub-wide role (member unless you change it). The provider never sets roles; groups and project
  memberships do the rest.
- **Invite them to sign in with**: one of your team sign-in providers. Each new person is invited there by their email, so their first
  sign-in becomes them instead of making a second person. Pick the same company account the provider provisions from. Until you choose, the
  hub's only team sign-in provider counts (hub 1.329.0); with **No invite** a first sign-in makes a second person, whom turning them off at
  the provider does not reach.
- **When the provider turns someone off**: **Offboard** (everything above; the default) or **Only disable** (their keys stay, but nothing
  of theirs works while they are disabled, and turning them on again brings it all back).
- **Make a token**: give it the provider's name. The token is shown once; paste it into the provider. Revoke it here to stop the provider
  at once. A hub holds up to 10.

Alerts: every destination hears when someone is offboarded, created, turned off or brought back, unless it picks its own events; then
tick "A person was offboarded…" for it.

### 3a. Okta

1. Use the app integration you made for team sign-in if Okta offers SCIM on it (OIDC apps made in the Okta Integration Wizard), or make a
   SAML or SWA app for provisioning. General tab, App Settings, Edit: **Provisioning: SCIM**, Save.
2. Provisioning tab, Integration, Edit:
   - SCIM connector base URL: the hub's `/scim/v2` address.
   - Unique identifier field for users: `userName`.
   - Supported provisioning actions: Push New Users, Push Profile Updates, Push Groups.
   - Authentication Mode: HTTP Header, and paste the hub's token.
   - Test Connector Configuration, then Save.
3. Provisioning, To App, Edit: Create Users, Update User Attributes and Deactivate Users. Save.
4. Assign people or groups to the app. To bring groups across, use the Push Groups tab. Then choose which projects each one reaches in the
   hub's Groups panel.

Okta turns people off with `active: false` (the setting above decides what happens) and never deletes them.

### 3b. Microsoft Entra ID

1. Entra admin center, Enterprise applications, New application, Create your own application, "Integrate any other application you
   don't find in the gallery".
2. Provisioning, Get started (or New configuration): Provisioning Mode **Automatic**. Tenant URL: the hub's `/scim/v2` address. Secret
   token: the hub's token. Test Connection, Save.
3. Mappings: the defaults work (userPrincipalName to `userName`, mail to `emails[type eq "work"].value`, givenName and surname to the
   name, the soft-delete switch to `active`). Groups: displayName and members.
4. Settings, Scope: "Sync only assigned users and groups". Assign them under Users and groups, then **Start provisioning**.
5. For team sign-in with Entra, add the optional claims **email** and **xms_edov** to the ID token (App registrations, your hub app,
   Token configuration, Add optional claim, ID). Entra marks no email as verified, and `xms_edov` is how it says the tenant owns the
   email's domain; with it the hub can match the first sign-in to the person Entra provisioned.

Entra turns people off with `active` set to `False` first, and deletes them about 30 days later. A delete always offboards the person and
unlinks them from the provider; they stay on the hub, disabled, with their work.

### Any other SCIM client

The hub speaks SCIM 2.0 (RFC 7643 and 7644): `/Users` and `/Groups` with GET, POST, PUT, PATCH and DELETE, `eq` filters joined by `and`
(users: id, userName, externalId, emails; groups: id, displayName, externalId, members), paging with startIndex and count (up to 200),
`excludedAttributes=members` on groups, and `/ServiceProviderConfig`, `/ResourceTypes` and `/Schemas`. Authentication is a bearer
token. No bulk, sorting, ETags or password changes.

## Good to know

- The provider sets names, emails, active and group members. It never sets roles or project access: those stay the hub's.
- A person the provider creates whose email already has a team sign-in on the hub is linked to that person, not made twice.
- Someone you disabled by hand stays disabled even when the provider says they are active.
- The provider sees only the people and groups it created. It can't add people the hub made by hand to its groups.
- The last owner who can sign in is never turned off: the provider gets an error (409) and the person stays.
- Every call is in the audit trail with the token's name ("Provisioning: Okta") and the provider's address. A refused token is recorded
  too.
