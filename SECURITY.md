# Security policy

AI Workspace Hub holds keys, projects and memories for the people who run it, so security reports are very welcome.

## Report a vulnerability privately

Report security problems through this repository's **Security** tab: open **Security**, choose **Report a vulnerability** and fill in the form. This is GitHub's private vulnerability reporting. Only you and the maintainer see the report, and the fix and the advisory are worked out there with you.

Please don't report a vulnerability in a public issue, discussion or pull request, or anywhere else in public, and don't share details until a release with the fix is out.

If **Report a vulnerability** doesn't appear on the Security tab, open an issue that says only that you have a security report and asks for a private way to send it. Leave every detail out of that issue.

## Supported versions

Security fixes go into the latest release only.

| Version | Supported |
| --- | --- |
| Latest release | Yes |
| Earlier releases | No |

Before you report, update to the latest release (see [UPDATING.md](UPDATING.md)) and check that the problem is still there. Computers get client fixes with `aihub.py update`, or **Update all computers** in the portal.

## What to include

- The hub version and the client version (`aihub-...`) you tested.
- How the hub runs: the Docker Compose setup in this repository, the standalone Compose file or without Docker, and what sits in front of it.
- What an attacker could do (read, change, delete or run what) and what they need first: nothing, a portal sign-in, a key, a key restricted to some projects, a person with a lower role, or one enrolled computer.
- Steps to reproduce, ideally the smallest request or script that shows the problem, and the files, routes or MCP tools involved.
- Logs or screenshots with keys, passwords, setup codes, tokens and personal data removed.
- Whether you'd like to be credited, and under what name.

## What happens next

One person maintains the hub, so handling is best effort and there are no fixed response times.

1. The report is acknowledged once it has been read.
2. The problem is checked and reproduced, with any questions asked in the report.
3. A confirmed problem is fixed, privately where that helps, and released as a new version.
4. A GitHub security advisory is published with the release, crediting you if you'd like, and a CVE is requested where one fits.
5. If a report isn't treated as a vulnerability, the report says why.

Please allow a reasonable time for a fix to be released before you discuss the problem in public.

## Testing

Test only against a hub you run yourself, with made-up data. Don't try to reach other people's hubs, data or accounts, and don't run tests that could disrupt anyone else's service.

## Not covered

- Problems in third-party dependencies with no hub-specific impact: report those to their own projects.
- Things a key or person can already do by design, such as the owner changing any project.
- Choices an owner made in their own setup, such as serving the hub without HTTPS.
- Denial of service by sheer volume, and social engineering.
