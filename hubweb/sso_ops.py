"""Team sign-in's operations (hub 1.44.0; storage: hubstore/sso.py, pages: hubweb/sso_web.py, protocol: hubweb/oidc.py).

ADMIN: the owner's settings in Settings, People, Team sign-in (static/js/sso.js); on a one-person hub, the owner's own provider under Sign-in and
passkeys (static/login-setup.js, hub 1.47.0: sso_owner_link_begin and sso_owner_unlink, the hub account's alone).
PERSON: what a person signed in with team sign-in does on their own page (/me, static/js/me.js). The hub, never the caller, fills device_id
with the portal key of the session that is calling (the Guard, server.py), so every call is theirs: their keys, their apps, their approvals.
PERSON_STEPUP: the calls that admit a new client or decide for others, which need a sign-in from the last few minutes (sso_web's step-up).
Kept apart from hubweb/operations.py, which imports this, so this module imports nothing that imports operations."""
import urllib.parse
import store
from hubweb import answer_ops, ask_ops, bring_ops, health_ops, local_undo_ops, note_ops, people_ops, plugin_ops, preview_ops, session_ops, suggest_ops, talk_ops, true_ops, unsaved_ops, update_ops, wake_ops, words_ops
from hubweb import look_ops   # 1.273.0
from hubweb import invite_ops   # 1.332.0
from hubweb import oidc, oauth_store as o, portal_login
from hubweb.device_signin import device_code_approve, device_code_lookup

CALLBACK='/oauth/sso-callback'   # under the issuer: the redirect address each provider must list
def _callback(): return o.ISSUER+CALLBACK

# ---- the owner (portal) ---------------------------------------------------------------------------------------------------------------
def sso_settings():
 """Admin (portal): team sign-in's providers, people and invites (hubstore/sso.sso_providers), the redirect address to register at each
 provider, and whether portal sign-in is on (team sign-in needs it: with only the proxy's login in front, everyone past it is you)."""
 return dict(store.sso_providers(),callback=_callback(),portal_login=portal_login.required())
def sso_provider_check(id: str):
 """Admin (portal): fetch a provider's discovery document and keys now (even while it is turned off) and say what was found: the endpoints,
 how many signing keys, and whether it lists the groups claim. Nothing is saved."""
 cfg=store.sso_provider_config(id,include_off=True)
 if not cfg: raise ValueError('No such provider')
 try: return dict(oidc.check(cfg),callback=_callback())
 except oidc.OIDCError as e: return dict(ok=False,error=str(e),callback=_callback())
def sso_owner_link_begin(id: str):
 """Admin (portal), fresh sign-in, one-person hubs (hub 1.47.0): link your own account at this provider to the hub's own account. Returns the
 address to open: it sends you to the provider, and the account you sign in with there signs in to this portal, confirms it is you and approves
 apps from then on, beside your passkey or password. Needs portal sign-in on (Sign-in and passkeys, Portal sign-in)."""
 store.sso_owner_check(id)
 if not portal_login.required(): raise ValueError('Turn on portal sign-in first (Sign-in and passkeys, Portal sign-in): your provider signs you in to it')
 return dict(url=o.ISSUER+'/oauth/sso-start?p='+urllib.parse.quote(id,safe='')+'&link=1')
ADMIN={f.__name__:f for f in (sso_settings,store.sso_provider_set,store.sso_provider_remove,store.sso_invite,store.sso_identity_remove,sso_provider_check,
                              sso_owner_link_begin,store.sso_owner_unlink)}
UNAUDITED=('sso_settings',)

# ---- a person on their own page ----------------------------------------------------------------------------------------------------------
def me_info(device_id: str):
 """Who you are on this hub, your projects, how to connect your Claude app, and whether you decide approvals. branding: whether the owner set
 their own logo or icon (1.50.0), which the page shows from oauth/assets/."""
 mine=store.approvals_mine(device_id); b=store.hub_branding()
 return dict(store.sso_me(device_id),hub=store.hub_name(),app=dict(mcp=o.RESOURCE,window_left=portal_login.window_left()),
             approvals=dict(allowed=mine['allowed'],why=mine.get('why',''),count=mine.get('count',0)),
             branding=dict(logo=b['logo'],icon=b['icon'],show_name=b['show_name'],version=b['version']))
def me_keys(device_id: str):
 """Your keys (computers) and connected apps, each with its last use (when and from which address) and, when the owner set a longest life
 (Settings, Security, Key hygiene), when to replace it."""
 keys=store.sso_my_keys(device_id); view=store.key_hygiene_view([k['id'] for k in keys])
 return dict(keys=[dict(k,**view.get(k['id'],{})) for k in keys])
def me_key_create(device_id: str,label: str):
 """Fresh sign-in: a new key of yours for a computer, named `label`. Its secret is shown once."""
 user=store.sso_me(device_id)['user']
 store.account_key_room_for(user)   # 1.107.0: the most keys a person may add themselves (Settings, General, Your account)
 out=store.tokens_create(label,user)
 return dict(id=out['id'],label=out['label'],token=out['token'])
def me_key_revoke(device_id: str,id: str):
 """Revoke one of your own keys or apps."""
 store.sso_my_key(device_id,id)
 if o.is_connector(id):
  with store.connect() as c: o.revoke(c,id)
  return {'revoked':True}
 return store.tokens_revoke(id)
def me_key_rotate(device_id: str,id: str,mode: str='now'):
 """Fresh sign-in: replace one of your computers' keys. now: a new key with the same name and settings, its secret shown once (put it in
 that computer's AI Hub config); the old key works until ten minutes after the new one is first used, or for 7 days. ask: the computer replaces its own key
 at its next check-in (AI Hub client 1.22.0 or later)."""
 user=store.sso_my_key(device_id,id)
 return store.key_rotate_person(user,id,mode)
def me_keys_revoke_all(device_id: str,confirm: bool=False):
 """Revoke every key of your computers and every app you connected, at once (a lost laptop, a leaked key). Without confirm nothing changes and
 the answer lists what would go. You stay signed in here."""
 return store.keys_revoke_own(store.sso_me(device_id)['user'],confirm)
def me_app_window_open(device_id: str):
 """Fresh sign-in: let a new app (your Claude) register with the hub for ten minutes. Then add the hub's address as a connector in the app and
 choose your sign-in provider on the page it opens: the app becomes a key of yours."""
 store.sso_me(device_id)
 portal_login.connector_window_open()
 return dict(window_left=portal_login.window_left(),mcp=o.RESOURCE)
def me_device_lookup(device_id: str,user_code: str):
 """The computer showing this sign-in code (from its own screen), before you approve it: its name, id and platform (never other people's
 keys on it or its address)."""
 store.sso_me(device_id)
 d=device_code_lookup(user_code)
 return {k:d[k] for k in ('name','computer','platform','expires_in')}
def me_device_approve(device_id: str,user_code: str,name: str='',mode: str='write'):
 """Fresh sign-in: approve the computer showing this code as a key of yours. mode: read-only or write."""
 if mode not in ('read-only','write'): raise ValueError('Permission must be read-only or write')
 user=store.sso_me(device_id)['user']
 store.account_key_room_for(user)   # 1.107.0
 return device_code_approve(user_code,name,mode,user)
def me_approvals(device_id: str):
 """What waits for a yes in the projects you maintain, when the owner lets maintainers decide (Settings, Approvals)."""
 return store.approvals_mine(device_id)
def me_approval_decide(device_id: str,id: str,decision: str,revision: int=0):
 """Fresh sign-in: approve or decline one item of me_approvals. A deploy needs the revision you reviewed."""
 return store.approval_decide_mine(device_id,id,decision,revision)
def me_clash_get(device_id: str,id: str):
 """One clash you may settle (me_approvals, kind clash; hub 1.96.0, the clash screen): both sides of each clashing part and your picks."""
 return store.clash_get_mine(device_id,id)
def me_clash_pick(device_id: str,id: str,path: str,keep: str,region: int | None=None,text: str=''):
 """Pick what to keep in one file of a clash you may settle (as clash_pick). Landing it is me_approval_decide."""
 return store.clash_pick_mine(device_id,id,path,keep,region,text)
def me_review_diff(device_id: str,id: str):
 """What approving one waiting skill version or hub-wide memory change of me_approvals would change (a hub maintainer's own page)."""
 return store.review_diff_mine(device_id,id)
def me_review_guide(device_id: str,id: str):
 """One change of me_approvals in the order to read it (hub 1.243.0), with why each file stands where it does and the files you marked as read."""
 return store.review_guide_mine(device_id,id)
def me_review_file(device_id: str,id: str,path: str):
 """The whole diff of one file of a change of me_approvals."""
 return store.review_file_mine(device_id,id,path)
def me_review_mark(device_id: str,id: str,files: list,read: bool=True):
 """Mark files of a change of me_approvals as read, or not read ([{path, sig}] from me_review_guide). Yours alone, on all your devices."""
 return store.review_mark_mine(device_id,id,files,read)
# ---- a person's own alerts (hub 1.49.0, hubstore/notify_people.py; their page's Alerts panel, static/js/me-alerts.js) ----
def me_alerts(device_id: str):
 """Your own alerts: whether you may have them on this hub, the events you may choose, and your phones, computers and channels."""
 return store.notify_mine(device_id)
def me_alert_push_add(device_id: str,subscription: dict,name: str='',events: list | None=None):
 """Fresh sign-in: get your own alerts on this phone or computer (its browser's push subscription)."""
 return store.notify_mine_push_add(device_id,subscription,name,events)
def me_alert_webhook_add(device_id: str,kind: str,url: str,name: str='',events: list | None=None):
 """Fresh sign-in: get your own alerts in your Discord, Slack or Teams channel (kind), when the hub's owner allows chat channels."""
 return store.notify_mine_webhook_add(device_id,kind,url,name,events)
def me_alert_desktop_add(device_id: str,install: str,name: str='',events: list | None=None):
 """Fresh sign-in: get your own alerts in the AI Hub desktop app this page is open in (hub 1.111.0). The answer holds the app's alert token once."""
 return store.notify_mine_desktop_add(device_id,install,name,events)
def me_alert_set(device_id: str,id: str,name: str | None=None,events: list | None=None,enabled: bool | None=None,quiet: str | None=None):
 """Rename one of your alert destinations, choose its events, pause it and turn it back on, or set its quiet hours (HH:MM-HH:MM)."""
 return store.notify_mine_set(device_id,id,name,events,enabled,quiet)
def me_alert_remove(device_id: str,id: str):
 """Remove one of your alert destinations."""
 return store.notify_mine_remove(device_id,id)
def me_alert_test(device_id: str,id: str):
 """Send a test alert to one of your alert destinations."""
 return store.notify_mine_test(device_id,id)
# ---- a person's own usage (hub 1.54.0, hubstore/usage_cost.py; their page's Usage panel, static/js/me-usage.js) ----
def me_usage(device_id: str,month: str='',days: int=0,project: str=''):
 """Your own tokens and cost in a month (YYYY-MM, default this month) by agent, project and model, your budget and your storage, when the
 hub's owner shows people their own usage. days (hub 1.240.0; 1 to 90): your last days instead, for a widget,
 in one project alone when project (its id) is given."""
 return store.me_usage_of(store.sso_me(device_id)['user'],month,days,project)
# ---- a person's own chat accounts (hub 1.59.0, hubstore/chat_actions.py; their page's Chat accounts panel, static/js/me-chat.js) ----
def me_chat_links(device_id: str):
 """Your own Slack and Teams accounts linked to you here, whether you may link one (the owner's choice) and what you may do from chat."""
 return store.me_chat_links(device_id)
def me_chat_link_code(device_id: str,app: str=''):
 """Fresh sign-in: a one-time code that links your own Slack or Teams account (app; empty for either) to you here. Type "link <code>" in
 chat within ten minutes."""
 return store.me_chat_link_code(device_id,app)
def me_chat_link_remove(device_id: str,id: str):
 """Unlink one of your own chat accounts."""
 return store.me_chat_link_remove(device_id,id)
# ---- a person's own computers' next conversations (hub 1.70.0, hubstore/conversations.py; their page's panel, static/js/me-conversations.js) ----
def me_conversations(device_id: str):
 """Which conversation each agent carries on next on your own computers, per project, with whether the next handoff there carries it on."""
 return store.me_conversations_of(device_id)
def me_conversation_fresh(device_id: str,computer: str,project_id: str,agent: str=''):
 """Start fresh on one of your own computers: the next handoff picked up there for this project starts a new conversation (agent: that
 agent's only; empty: every agent's). Only your own keys on that computer get the request."""
 return store.me_conversation_fresh_of(device_id,computer,project_id,agent)
# ---- a person's own usage alerts (hub 1.71.0, hubstore/usage_alerts.py; their page's Usage panel, static/js/me-usage.js) ----
def me_usage_alerts(device_id: str):
 """Your own usage alerts (about your own usage alone) and the latest alerts about you, when the hub's owner shows people their own usage."""
 return store.me_usage_alerts_of(device_id)
def me_usage_alert_set(device_id: str,kind: str,scope: str='person',target: str='',settings: dict | None=None,enabled: bool=True,id: str=''):
 """Make one of your own usage alerts, or change one (id): kind left, amount, quiet or busy (settings as on the Status page); scope person
 (all your own usage) or key (target: one of your own keys). It goes to your own alert destinations (the usage event)."""
 return store.me_usage_alert_set_of(device_id,kind,scope,target,settings,enabled,id)
def me_usage_alert_remove(device_id: str,id: str):
 """Remove one of your own usage alerts."""
 return store.me_usage_alert_remove_of(device_id,id)
# ---- an alert's Allow link on a person's own page (hub 1.72.0, hubstore/allow_links.py; static/js/me-allow.js) ----
def me_approval_link(device_id: str,token: str):
 """What an alert's Allow link names (your page's #allow/<token>), when it is yours to decide: a removal waiting in a project you maintain,
 not your own ask, while the hub's owner lets maintainers decide. Otherwise state not_yours and why. Opening it changes nothing."""
 return store.approval_link_mine(device_id,token)
def me_approval_link_decide(device_id: str,token: str,decision: str):
 """Fresh sign-in: allow (decision approve) or dismiss (decline) the removal an alert's Allow link names, as in your approvals list. The
 link works once."""
 return store.approval_link_decide_mine(device_id,token,decision)
# ---- a person's own agents' flight record (hub 1.127.0, hubstore/flight_recorder.py; their page's Your agents' record, static/js/me-flight.js) ----
def me_flight(device_id: str,before_id: int | None=None,limit: int=50):
 """What your own agents did on the hub (their calls, saves, board work and reported states), newest first. Page back with before_id."""
 return store.flight_mine(store.sso_me(device_id)['user'],before_id,limit)
# ---- a person's own signed saves (hub 1.128.0, hubstore/provenance.py; their page's Your signed saves, static/js/me-provenance.js) ----------------
def me_provenance(device_id: str,before: float | None=None,limit: int=50):
 """Your own saves' signed provenance records (any of your keys), newest first: the project and revision, the agent and computer, and whether
 the hub signed it and the agent's computer co-signed it. Page back with before (the oldest time shown)."""
 return store.provenance_mine(store.sso_me(device_id)['user'],before,limit)
# ---- a person's own weekly memory check (hub 1.80.0, hubstore/memory_check.py; their page's Memories to check, static/js/me-memories.js) ----
def me_memory_check(device_id: str):
 """Your own weekly memory check, when the hub's owner gives people theirs: when it runs, whether you get it, the memories you may change that
 may be stale, unused or doubled up, and your latest summaries. It never deletes anything."""
 return store.me_memory_check_of(device_id)
def me_memory_check_set(device_id: str,on: bool):
 """Turn your own weekly memory check off, or back on."""
 return store.me_memory_check_set_of(device_id,on)
def me_memory_keep(device_id: str,project_id: str,name: str,hub_wide: bool=False):
 """Mark a memory you may change still true: it leaves your check until it is saved again or the stale period passes."""
 return store.me_memory_keep_of(device_id,project_id,name,hub_wide)
# ---- what a memory said before (hub 1.229.0, hubstore/memory_history.py; the same panels on their page) ------------------------------------------
def me_memory_history(device_id: str,project_id: str,name: str,hub_wide: bool=False,version: str=''):
 """The earlier versions of a memory you may read, or one of them whole; may_restore says whether you may bring one back."""
 return store.me_memory_history_of(device_id,project_id,name,hub_wide,version)
def me_memory_deleted(device_id: str):
 """The memories deleted in the last 30 days where you may save one: your projects', and the hub-wide ones when you may change those."""
 return store.me_memory_deleted_of(device_id)
def me_memory_restore(device_id: str,project_id: str,name: str,id: str,hub_wide: bool=False):
 """Bring back an earlier version of a memory you may change, or a deleted one. It is saved as you; the text it replaces is kept."""
 return store.me_memory_restore_of(device_id,project_id,name,id,hub_wide)
# ---- a person's own widgets (hub 1.92.0, hubstore/widgets.py; their page's widget section, static/js/widgets.js) --------------------------------
def me_widgets_get(device_id: str):
 """Your own page's widgets: its layout (yours, your group's, everyone's or the built-in one), the built-in widgets, the widgets you may place
 (yours and the shared ones, each with whether you may read what it shows) and what you may build on here."""
 return store.me_widgets_get_of(device_id)
def me_widget_save(device_id: str,spec: dict,id: str='',page: str='',beside: str=''):
 """Build a widget (no id) or change one of yours: live data from what the hub's owners offer on people's pages, links or a note. page me puts
 a new one at the top of your page, or (hub 1.240.0) with beside, a widget's id, right after that one."""
 return store.me_widget_save_of(device_id,spec,id,page,beside)
def me_widget_delete(device_id: str,id: str,undo: bool=False):
 """Delete one of your widgets. undo (hub 1.214.0): keep it for an hour and answer with `undo`, the value me_undo_restore takes."""
 return store.me_widget_delete_of(device_id,id,undo)
def me_undo_restore(device_id: str,id: str):
 """Bring back a widget you just deleted on your page, where it was (hub 1.214.0, hubstore/undo.py). id is the undo value the delete answered with."""
 return store.me_undo_restore_of(device_id,id)
def me_widget_layout_set(device_id: str,page: str,layout: dict):
 """Arrange your own page (page me): which widgets show, in which order and how wide. A locked widget stays on."""
 return store.me_widget_layout_set_of(device_id,page,layout)
def me_widget_layout_reset(device_id: str,page: str):
 """Forget your own arrangement of the page: it shows the one the hub's owners set, or the built-in one."""
 return store.me_widget_layout_reset_of(device_id,page)
def me_widget_page_save(device_id: str,name: str='',icon: str='',id: str='',ready: str='',project: str='',like: str=''):
 """Hub 1.244.0: make a page of widgets of your own (no id), or name one again. ready: start from a ready-made page (me_widgets_get ready_pages;
 project for the one about a project). like: copy a page you see."""
 return store.me_widget_page_save_of(device_id,name,icon,id,ready,project,like)
def me_widget_page_tabs(device_id: str,order: list | None=None,off: list | None=None):
 """The order of your pages' tabs, and the shared pages you took off them."""
 return store.me_widget_page_tabs_of(device_id,order,off)
def me_widget_page_remove(device_id: str,id: str,undo: bool=False):
 """Remove a page you made. undo: keep it for an hour and answer with `undo`, the value me_undo_restore takes."""
 return store.me_widget_page_remove_of(device_id,id,undo)
# ---- a person's own account (hub 1.107.0, hubstore/accounts.py; their page's Your account panel, static/js/me-account.js) ------------------------
def me_account_get(device_id: str):
 """Your account: your computers' keys and the apps you connected (each with its last use; never a secret), and whether your look and view
 choices follow you to your other devices. rules: how many keys you may add yourself, as the hub's owners set it."""
 return store.me_account_get_of(device_id)
def me_account_set(device_id: str,sync: bool):
 """Turn syncing your look and view choices between your devices on or off."""
 return store.me_account_set_of(device_id,sync)
def me_key_rename(device_id: str,id: str,label: str):
 """Rename one of your own keys or apps (its secret and settings stay)."""
 return store.me_key_rename_of(device_id,id,label)
def me_prefs_get(device_id: str,since: int=0):
 """Your synced look and view choices: what changed after the counter `since` (a removed one as null), or all of them for 0."""
 return store.me_prefs_get_of(device_id,since)
def me_prefs_set(device_id: str,changes: dict,base: int=0,device: str=''):
 """Copy changed look and view choices to your account ({name: value}, null removes one), then answer as me_prefs_get from base."""
 return store.me_prefs_set_of(device_id,changes,base,device)
def me_prefs_clear(device_id: str):
 """Forget every synced choice of yours and stop syncing (turn it back on with me_account_set sync=true). Each device keeps what it shows."""
 return store.me_prefs_clear_of(device_id)
# ---- event rules in the projects you maintain (hub 1.233.0, hubstore/event_rules.py; their page's rules panel, static/js/me-event-rules.js) ---------
def me_event_rules(device_id: str,project_id: str=''):
 """The projects you maintain, and the event rules of one of them (project_id, else the first): each as a sentence with its settings, its last
 runs, and the choices for a new one."""
 return store.me_event_rules_of(device_id,project_id)
def me_event_rule_save(device_id: str,project_id: str,when: str,then: str,id: str='',paths: list | None=None,watch: str='',days: int | None=None,title: str='',text: str='',
 routine: str='',priority: int | None=None,cooldown: int | None=None,max_day: int | None=None,enabled: bool=True,flow: str=''):
 """Add an event rule to a project you maintain, or change one (id). As event_rule_save in the portal; you may run or watch only the project's
 own routines, and the hub's owners may keep rules that start work to themselves."""
 return store.me_event_rule_save_of(device_id,project_id,when,then,id,paths,watch,days,title,text,routine,priority,cooldown,max_day,enabled,flow)
def me_event_rule_switch(device_id: str,project_id: str,id: str,on: bool):
 """Turn an event rule of a project you maintain on or off."""
 return store.me_event_rule_switch_of(device_id,project_id,id,on)
def me_event_rule_delete(device_id: str,project_id: str,id: str,undo: bool=False):
 """Delete an event rule of a project you maintain. undo: keep it for an hour and answer with `undo`, the value me_undo_restore takes."""
 return store.me_event_rule_delete_of(device_id,project_id,id,undo)
def me_event_rule_try(device_id: str,project_id: str,id: str):
 """What an event rule of a project you maintain would do with the latest event of its kind. Starts, sends and records nothing."""
 return store.me_event_rule_try_of(device_id,project_id,id)
def me_event_rule_history(device_id: str,project_id: str,id: str='',back: int | None=None,when: str='',then: str='',paths: list | None=None,watch: str='',days: int | None=None,title: str='',
 text: str='',routine: str='',priority: int | None=None,cooldown: int | None=None,max_day: int | None=None,flow: str=''):
 """When an event rule of a project you maintain would have run over the last days, saved or still being written, as event_rule_history says it (hub 1.242.0)."""
 return store.me_event_rule_history_of(device_id,project_id,id,back,when=when,then=then,paths=paths,watch=watch,days=days,title=title,text=text,routine=routine,priority=priority,cooldown=cooldown,max_day=max_day,flow=flow)
def me_event_rule_decisions(device_id: str,project_id: str,id: str,limit: int=50):
 """What an event rule of a project you maintain decided lately: ran, held back and why, or did not match (hub 1.242.0)."""
 return store.me_event_rule_decisions_of(device_id,project_id,id,limit)
# ---- work from GitHub in the projects you are in (hub 1.245.0, hubstore/git_work.py; static/js/me-git-work.js) ---------------------------------------
def me_git_work(device_id: str,project_id: str=''):
 """Your projects that are linked to GitHub, GitLab or Azure DevOps, and what one of them (project_id, else the first) takes from there as work. Members see it, its
 maintainers change it (edit)."""
 return store.me_git_work_of(device_id,project_id)
def me_git_work_set(device_id: str,project_id: str,settings: dict):
 """Choose what becomes work in a project you maintain. As git_work_set in the portal."""
 return store.me_git_work_set_of(device_id,project_id,settings)
def me_git_work_try(device_id: str,project_id: str,settings: dict | None=None):
 """What would become work now in a project you maintain, with these choices. Adds and changes nothing."""
 return store.me_git_work_try_of(device_id,project_id,settings)
def me_git_work_list(device_id: str,project_id: str,what: str='issues'):
 """The open issues or pull requests of a project you maintain, to pick from."""
 return store.me_git_work_list_of(device_id,project_id,what)
def me_git_work_take(device_id: str,project_id: str,what: str,number: int):
 """Put one issue of a project you maintain on the board, or ask for a review of a pull request."""
 return store.me_git_work_take_of(device_id,project_id,what,number)
def me_git_work_item_set(device_id: str,project_id: str,id: str,action: str):
 """Start an item that waits for a yes in a project you maintain, or leave it."""
 return store.me_git_work_item_set_of(device_id,project_id,id,action)
def me_git_work_look(device_id: str,project_id: str):
 """Ask the linked repository's service now for a project you maintain."""
 return store.me_git_work_look_of(device_id,project_id)
PERSON={f.__name__:f for f in (me_info,me_keys,me_key_create,me_key_revoke,me_app_window_open,me_device_lookup,me_device_approve,me_approvals,me_approval_decide,
                               me_alerts,me_alert_push_add,me_alert_webhook_add,me_alert_desktop_add,me_alert_set,me_alert_remove,me_alert_test,me_key_rotate,me_keys_revoke_all,me_review_diff,me_usage,
                               me_chat_links,me_chat_link_code,me_chat_link_remove,me_conversations,me_conversation_fresh,
                               me_usage_alerts,me_usage_alert_set,me_usage_alert_remove,me_approval_link,me_approval_link_decide,
                               me_memory_check,me_memory_check_set,me_memory_keep,me_memory_history,me_memory_deleted,me_memory_restore,
                               me_widgets_get,me_widget_save,me_widget_delete,me_undo_restore,me_widget_layout_set,me_widget_layout_reset,me_widget_page_save,me_widget_page_tabs,me_widget_page_remove,me_clash_get,me_clash_pick,
                               me_account_get,me_account_set,me_key_rename,me_prefs_get,me_prefs_set,me_prefs_clear,me_flight,me_provenance,
                               me_event_rules,me_event_rule_save,me_event_rule_switch,me_event_rule_delete,me_event_rule_try,me_event_rule_history,me_event_rule_decisions,
                               me_git_work,me_git_work_set,me_git_work_try,me_git_work_list,me_git_work_take,me_git_work_item_set,me_git_work_look,
                               me_review_guide,me_review_file,me_review_mark)}
PERSON_STEPUP=frozenset({'me_key_create','me_app_window_open','me_device_approve','me_approval_decide','me_alert_push_add','me_alert_webhook_add','me_alert_desktop_add','me_key_rotate','me_chat_link_code','me_approval_link_decide'})   # 1.59.0: a chat account that acts as you; 1.49.0: a new place your alerts go; 1.51.0: a new key's secret
PERSON_READS={'me_memory_history','me_memory_deleted','me_clash_get','me_info','me_keys','me_approvals','me_device_lookup','me_alerts','me_review_diff','me_usage','me_chat_links','me_conversations','me_usage_alerts','me_approval_link','me_memory_check',
 'me_widgets_get','me_widget_layout_set','me_widget_layout_reset','me_widget_page_tabs','me_account_get','me_account_set','me_prefs_get','me_prefs_set','me_flight','me_provenance','me_event_rules','me_event_rule_try','me_event_rule_history','me_event_rule_decisions','me_git_work','me_git_work_try','me_git_work_list','me_review_guide','me_review_file','me_review_mark'}   # access.READ_OPS: a read-only rule never stops these
PERSON.update(session_ops.PERSON); PERSON_READS|=session_ops.PERSON_READS   # 1.337.0: those that began at their own computers (hubweb/session_ops.py)
PERSON.update(talk_ops.PERSON); PERSON_READS|=talk_ops.PERSON_READS   # 1.241.0: their own conversations with agents on their own computers (hubweb/talk_ops.py)
PERSON.update(preview_ops.PERSON); PERSON_READS|=preview_ops.PERSON_READS   # 1.246.0: running previews of their projects (hubweb/preview_ops.py)
PERSON.update(health_ops.PERSON); PERSON_READS|=health_ops.PERSON_READS   # 1.248.0: what is wrong with their own computers and keys (hubweb/health_ops.py)
PERSON.update(bring_ops.PERSON); PERSON_READS|=bring_ops.PERSON_READS   # 1.250.0: their rules and chats as memories of their projects (hubweb/bring_ops.py)
PERSON.update(ask_ops.PERSON); PERSON_READS|=ask_ops.PERSON_READS; PERSON_STEPUP|=ask_ops.PERSON_STEPUP   # 1.251.0: what the agents on their own computers ask them (hubweb/ask_ops.py)
PERSON.update(answer_ops.PERSON); PERSON_READS|=answer_ops.PERSON_READS   # 1.252.0: what the hub holds about a question of theirs, within what they may read (hubweb/answer_ops.py)
PERSON.update(suggest_ops.PERSON); PERSON_READS|=suggest_ops.PERSON_READS; PERSON_STEPUP|={'me_suggestions_set'}   # 1.253.0: suggestions from their finished sessions (hubweb/suggest_ops.py)
PERSON.update(wake_ops.PERSON); PERSON_READS|=wake_ops.PERSON_READS   # 1.258.0: waking their own computers (hubweb/wake_ops.py)
PERSON.update(true_ops.PERSON); PERSON_READS|=true_ops.PERSON_READS   # 1.262.0: whether their own computers are always on (hubweb/true_ops.py)
PERSON.update(update_ops.PERSON); PERSON_READS|=update_ops.PERSON_READS   # 1.265.0: whether they update by themselves (hubweb/update_ops.py)
PERSON.update(people_ops.PERSON); PERSON_READS|=people_ops.PERSON_READS   # 1.259.0: the tasks they were given (hubweb/people_ops.py)
PERSON.update(local_undo_ops.PERSON); PERSON_READS|=local_undo_ops.PERSON_READS   # 1.266.0: the moments their own computers keep (hubweb/local_undo_ops.py)
PERSON.update(look_ops.PERSON); PERSON_READS|=look_ops.PERSON_READS   # 1.273.0: how much may wait for a person in the projects they maintain (hubweb/look_ops.py)
PERSON.update(unsaved_ops.PERSON); PERSON_READS|=unsaved_ops.PERSON_READS   # 1.277.0: what is not saved on their own computers (hubweb/unsaved_ops.py)
PERSON.update(note_ops.PERSON); PERSON_READS|=note_ops.PERSON_READS   # 1.292.0: their own quick notes (hubweb/note_ops.py)
PERSON.update(words_ops.PERSON); PERSON_READS|=words_ops.PERSON_READS   # 1.305.0: the texts they keep (hubweb/words_ops.py)
PERSON.update(invite_ops.PERSON); PERSON_READS|=invite_ops.PERSON_READS; PERSON_STEPUP|=invite_ops.PERSON_STEPUP   # 1.332.0: the passkeys they sign in with (hubweb/invite_ops.py)
PERSON.update(plugin_ops.PERSON); PERSON_READS|=plugin_ops.PERSON_READS   # 1.310.0: the screens of plugins opened to them (hubweb/plugin_ops.py)
