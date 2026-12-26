"""The operations of Look at the plan first and of what an agent assumed (hub 1.264.0; hubstore/board_plans.py, hubstore/board_assumed.py, static/js/board-plan.js,
static/js/board-assumed.js, docs/agent-board.md).

ADMIN: the portal's, owners, as every change to the board is; auditors and security admins read a plan and the setting (hubstore/admins.py). Not for a key, a person's own
page, MCP or the admin API: a plan is the last look before agents get work. Reading is not audited; saving, starting, asking again, the setting and an answer are."""
from hubstore import board_assumed, board_plans
ADMIN={f.__name__:f for f in (board_plans.board_plan_get,board_plans.board_plan_save,board_plans.board_plan_start,board_plans.board_plan_again,board_plans.board_plan_settings,
 board_plans.board_plan_settings_set,board_assumed.board_assumed_answer)}
UNAUDITED=('board_plan_get','board_plan_settings')
