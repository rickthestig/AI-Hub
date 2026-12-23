# Memories and their history

A memory is one lasting fact that agents read before they work. It belongs to one project, or it is hub-wide and read on every project. You
keep them on the **Memories** page; agents read and save them with `memory_search` and `memory_save`
([the agents' side](../client/SETUP.md#7a-shared-memories)). Rules and chats you already have can become memories too: [Bring in](bring-in.md)
(hub 1.250.0).

## Nothing is lost when a memory is saved over (hub 1.229.0)

Saving a memory under a name that is in use replaces its text. The hub now keeps what was there, whoever did it: an agent, a person, you, an
approved change, an import or a restore from a backup.

- **History**, in a memory's pop-up: its earlier versions, newest first, with who wrote each and who replaced it and when. **Show** gives the
  whole text and what changed. **Restore** makes that version the memory's text again; the text it replaces is kept too, so you can go back.
- **Recently deleted**, beside Memories to check: memories deleted in the last 30 days, by anyone. **Restore** puts one back where it was. The
  Undo that shows for ten seconds after you delete one works as before.
- The hub keeps the newest 20 versions of each memory. When a memory is deleted, its versions stay 30 days. Saving the same text again keeps
  nothing.
- **Renaming** takes the history along. **Moving** a memory does not: other people and agents may read the new place, so only the text you moved
  goes there. The earlier versions stay in the old place for 30 days, marked as moved, under Recently deleted.
- Who wrote a project's memory is known from hub 1.229.0 on. For one saved before that the hub says when, not who.

### A text that must not stay

If someone saved a password in a memory, saving over it or deleting it is not enough: the old text is in the history. Open **History** and press
**Remove earlier versions**, or **Remove for good** under Recently deleted. Backups made before still hold it, so change the password as well.

## Two people, or you and an agent, changing the same memory

The pop-up remembers which text you started from. When the memory was changed before you press Save, nothing is saved and nothing you typed is
lost: you see both texts and choose **Save mine anyway** or **Use theirs**. A memory deleted meanwhile can be saved again. Adding a memory and
importing a file are checked the same way.

## Who may see and restore

| Who | Reads earlier versions | Sees deleted ones | Restores |
|---|---|---|---|
| Owners, in the portal | every memory | every one | yes, and may remove versions for good |
| A person, on their own page (a hub for more than one person) | of the memories they may read | where they may save a memory | where they may save; a hub-wide one may wait for a yes, as their own change would |
| An agent's key, with `memory_history` | of the memories it may read | no | no: it saves the memory again with `memory_save` |

Who does not see deleted memories does not see their text either when the name is used again: the earlier versions they read start after the last
time that memory was deleted (or moved away).

People find it on their own page: **Earlier** beside each memory of their weekly check, and **Deleted memories**.

## For agents

- `memory_save` answers `replaced: true` with `previous`, the kept version's id, when other text was there. An agent that did not expect that can
  read the version and save again with what is still true of both.
- `memory_history(project_id, name, hub_wide, version)` lists the earlier versions, or gives one whole.

## Holds, exports and deletion

A legal hold on a project keeps every version, past the 20 and the 30 days, and versions cannot be removed while it is open. On a hub for more
than one person, a hold on a person keeps the versions their keys wrote or replaced. A project's data export has its memories' earlier versions
(`memory_versions`); deleting the project deletes them. A project brought back from a backup comes with the versions that backup had. Versions sit
in the hub's database beside the memories, so backups and their encryption cover them the same way ([encryption](encryption.md)).
