# Board: folders outside a task's own, no tools gate, Use tools (hub 1.98.0, client aihub-1.38.0)

Asked by Erek (Dec 9): "working outside of the set folder should be allowed but should need to req an allow from the user, also the initial
tool allow gate should be removed in favor of this second outside folder allow"; and "like the ask on computers checkbox, have a use tools
checkbox, with it checked by default so a user can choose to turn it off".

## Changed
- hubstore/board_folders.py (new): folder requests per task or item (table board_folders), NEED FOLDER lines in a worker's answer, the
  leader's "folders" on a task, approvals kind `folder`, board_folder_allow and board_folder_remove (admin), board_task_access (device:
  use_tools and allowed folders for a task its key claimed; read only for reviews and breakdowns). Paths: absolute only; root, system
  folders, home folders as a whole, key folders, the client's own folder, wildcards, `~`, `..` refused.
- hubstore/board_tools.py: the tools gate is gone. The leader's tools join the project's list at once (approved_by "The leader (added at
  once since hub 1.98.0)"). Use tools (board_tools_use per item or task; board setting use_tools, on by default) off: nothing added, the
  prompt says so. Lists that waited as needs_ok are granted when the hub starts. ask_tools is accepted and ignored.
- hubstore/board.py: settings use_tools; board_add, board_task_add and board_task_set take use_tools; work prompts carry the folders part;
  _collect turns NEED FOLDER answers into a wait (status todo, stage fix); _plan waits on folders instead of tools; removal clears both tables.
- Portal: Approvals shows Folder items (Allow, Decline, Open the task); the board pop-up has Folders outside its own (Allow, Decline,
  Remove, Allow a folder), Use tools or Don't use tools; Add to the board has a Use tools box (checked by default); Board settings has
  Use tools in place of the old ask setting. Setup guide wording.
- client/aihubclient/task_tools.py (aihub-1.38.0): asks board_task_access, leaves the project's tools out when Use tools is off, writes
  Read and Edit rules for allowed folders and additionalDirectories for write ones, after checking each folder again.
- Tests: hub_tests/board_tools_cases.py rewritten, hub_tests/board_folders_cases.py new, client/tests/test_task_tools.py.

## Untried for real
- A real Claude Code run writing into an allowed folder (Edit rules plus additionalDirectories in acceptEdits mode).
- A real worker answering with NEED FOLDER, a Windows computer, a maintainer deciding on a multi-user hub.
- Computers need `python3 aihub.py update` to get aihub-1.38.0; older clients run board work without the folders.
