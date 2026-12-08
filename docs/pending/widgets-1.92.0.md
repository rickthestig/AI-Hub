# Widget section and builder - 2026-12-08 (Claude Duet)

Hub 1.92.0 (client unchanged, aihub-1.36.0). Erek asked on Dec 3 for "a customizable user widget section and builder as well as letting
users remove the default widgets". Details: docs/widgets.md.

- Projects and Status in the portal, and a person's own page on a hub for more than one person, start with a section of panels. Customize
  under it reorders the section, makes a panel small or wide, takes a built-in panel off or puts it back, adds a widget and resets the page.
  The changes are saved at once and only for that person.
- The built-in panels place themselves in the section: Right now, Approvals and Agents now on Projects; Checks on Status; Your usage and
  Waiting for your yes on a person's page. A panel taken off Projects or Status stops refreshing until it is put back. A built-in panel added later joins the end
  of every layout, so a removed one never comes back by itself.
- The builder makes live data (14 sources the hub already offers, with filters, shown as a number, list, bars, table or text, read again
  every 30 seconds to every hour or never), links (https only) or a note (through the secret checks). The browser reads a widget with the
  viewer's own rights, so it never shows more than they could read. Nobody builds on a source they may not read.
- One person: the hub's own account arranges its pages and builds. Several: everyone arranges their own pages; admins build on what their
  role reads; people build on what the owners offer on their own page. Owners also choose whether people build, what they build on, the
  layout people start with (everyone or a group), locks and shared widgets, under For everyone in Customize.
- New tables widget_defs, widget_layouts and widget_settings. A person's widgets go with their data export and delete.
- Not tried in a real browser or with a real second person yet. Widgets from outside the hub were not added.
