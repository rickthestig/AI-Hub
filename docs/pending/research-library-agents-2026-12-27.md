# Agents add papers and work with them - 2026-12-27 (Claude Duet)

Hub 1.336.0, client unchanged. A plugin describes the items of its collections in plugin.json (app.data[].items, app.guide), and agents add, change and take out items through plugin_data_save and plugin_data_remove; the Research library is the first to use it ([reference](../plugin-api.md), [guide](../research-library.md)).

Checks: hub_tests/plugin_agents_cases.py, portal_tests/research_library_page_test.js, the plugin tests, and own_plugins_pass of the layout check, where an agent's highlight has to find its place in a real PDF.

## Still open

- **Research library, agents:** A large PDF from an agent without the hub's client (it goes in pieces through upload_part), several agents in one library at once, PostgreSQL.
