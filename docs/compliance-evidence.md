# Compliance evidence (SOC 2 and FedRAMP High)

**Settings, Security, Compliance evidence** (hub 1.118.0) makes a report, on demand, of what this hub's own settings and records show for
the SOC 2 Trust Services Criteria and the NIST SP 800-53 Rev. 5 controls of the FedRAMP High baseline. It is meant to hand to an auditor or a
security review as evidence, with the hub's own state read at the time it was made.

**It is not an audit opinion.** The report never says that the hub, or the organisation that runs it, meets SOC 2 or FedRAMP. Most controls
are partly the organisation's: policies, risk assessment, training, physical security, incident response plans, vendor reviews and the
independent assessment itself. Those entries are marked **Outside the hub** and say what the hub can add to them.

## Who can use it

Owners, security admins and auditors (on a multi-user hub). On a one-person hub, the hub account. People admins and people cannot. Making a
report is in the audit log; reading the reports kept is not. Making one changes no setting.

## What a report holds

Each entry has an area, a title, the SOC 2 criteria and NIST controls it speaks to, a status, the evidence (what the hub's settings and
records show, in sentences), what to do where something is off, and where in the hub to change it.

| Status | Means |
|---|---|
| Set up | The hub's part is in place. |
| Partly | Some of it is in place, or it is in place with known limits (the evidence says which). |
| Off | The hub can do it, and it is turned off or not set up. |
| Not built | The hub cannot do it yet (a known gap). |
| Outside the hub | The organisation's own policies, records or reviews carry it; the evidence says what the hub adds. |
| Not used | Does not apply to this hub (team sign-in on a one-person hub). |
| Could not read | Reading that entry failed this time; the rest of the report is still made. |

Pick **SOC 2**, **FedRAMP High** or both. A SOC 2 report leaves out entries with no SOC 2 criterion (the use notice, FIPS) and the NIST
columns; a FedRAMP report the other way round.

**Check the audit chain** walks the whole audit trail's hash chain first, and since hub 1.284.0 every signature, so the report says whether it is unbroken. On a long trail this
takes longer; leave it off for a quick report.

## The entries

| Area | Entry | SOC 2 | NIST SP 800-53 |
|---|---|---|---|
| Identity and access | Sign-in to the portal | CC6.1, CC6.2 | IA-2, IA-2(1), IA-2(2), AC-7 |
| Identity and access | Phishing-resistant sign-in | CC6.1 | IA-2(6), IA-2(8), IA-2(12) |
| Identity and access | Session limits | CC6.1 | AC-10, AC-11, AC-12, IA-11 |
| Identity and access | Use notice at sign-in | - | AC-8 |
| Identity and access | Team sign-in and provisioning | CC6.2 | IA-2, IA-8, AC-2, AC-2(1) |
| Identity and access | People and offboarding | CC6.2, CC6.3 | AC-2, AC-2(3), PS-4, PS-5 |
| Identity and access | Admin roles and emergency access | CC6.3 | AC-5, AC-6(1), AC-6(2), AC-2(2), AC-2(4) |
| Identity and access | Keys for computers and apps | CC6.1, CC6.6 | IA-5, IA-5(1), AC-2, AC-17 |
| Identity and access | Computer identity | CC6.1 | IA-3 |
| Access control | Project access and protected projects | CC6.1, CC6.3 | AC-3, AC-6, CM-5 |
| Access control | Agent guardrails and the stop switch | CC6.1, CC7.4 | AC-3, AC-6, SI-4 |
| Change management | Change approval and review | CC8.1 | CM-3, CM-5, CM-4 |
| Change management | Checks before going live | CC8.1 | SA-11, SI-7, CM-3(2) |
| Change management | Secret checks on what agents save | CC6.1, CC6.7 | IA-5(7), SC-28 |
| Logging and monitoring | Audit trail | CC7.2, CC4.1 | AU-2, AU-3, AU-12 |
| Logging and monitoring | Audit trail integrity | CC7.2 | AU-9, AU-10 |
| Logging and monitoring | Audit record retention | CC7.2 | AU-4, AU-11 |
| Logging and monitoring | Audit copies off the hub | CC7.2 | AU-4(1), AU-9(2), AU-6(4) |
| Logging and monitoring | Log review and time source | CC7.2, CC7.3 | AU-6, AU-8, SI-4 |
| Logging and monitoring | Agent flight recorder | CC7.2, CC4.1 | AU-3(1), AU-9(3), AU-10, AU-11(1) |
| Logging and monitoring | Detection rules and cases | CC7.2, CC7.3 | SI-4, SI-4(4), IR-4, IR-5 |
| Logging and monitoring | Security alerts | CC7.3 | SI-4(5), AU-5, IR-5 |
| Incident response | Incident response | CC7.4, CC7.5 | IR-4, IR-6, IR-8 |
| Data | Data retention and legal holds | C1.1, C1.2 | SI-12, AU-11 |
| Availability | Backups and restore tests | A1.2, A1.3 | CP-9, CP-9(1), CP-10 |
| Availability | Off-site backup copies | A1.2 | CP-6, CP-9(8) |
| Availability | Standby hub | A1.2 | CP-7, CP-10(2) |
| Availability | Contingency plan and tests | A1.3 | CP-2, CP-4 |
| Encryption | Encryption at rest | CC6.1, C1.1 | SC-28, SC-28(1) |
| Encryption | Encryption in transit | CC6.7 | SC-8, SC-8(1) |
| Encryption | FIPS-validated cryptography | - | SC-13, IA-7 |
| Encryption | Key management | CC6.1 | SC-12 |
| System protection | Boundary protection | CC6.6 | SC-7, SC-5 |
| System protection | Signed releases and software inventory | CC8.1, CC7.1 | SR-4, SR-11, SI-7, CM-8 |
| System protection | Updates and patching | CC7.1, CC8.1 | SI-2, CM-3 |
| System protection | Dependency and vulnerability tracking | CC7.1 | RA-5, SI-2, SR-3 |
| System protection | Configuration baseline and malware scanning | CC7.1 | CM-2, CM-6, SI-3 |
| Organisation | Outside services | CC9.2 | SA-9, SA-9(5) |
| Organisation | Policies, risk, people and training | CC1.1, CC2.1, CC3.1, CC5.3 | PL-2, RA-3, AT-2, PS-3 |
| Organisation | Physical and media protection | CC6.4, CC6.5 | PE-3, MP-6, MA-2 |
| Organisation | Independent assessment and monitoring | CC4.1 | CA-2, CA-5, CA-7 |

Session limits, the use notice, phishing-resistant sign-in and unused people follow what an owner sets in [Sign-in rules](signin-rules.md)
(hub 1.282.0); all of those are off as installed. One entry is a known gap on the ordinary image: **FIPS-validated
cryptography** (SC-13, IA-7). The ordinary image uses Python's and the system's standard cryptography, not a FIPS 140-validated module. On the FIPS
image (hub 1.281.0, [fips.md](fips.md)) the entry names the module the hub runs on and says **partly covered**, never more: the proxy, the server,
its disk and each computer are outside what the hub can see.

## What it never holds

No key, password, token, webhook address or header, bucket secret, database address or recovery key: only whether each is set. No file
contents, prompts or people's personal data beyond the name of the admin who made the report. Reading the settings it reports does not
create anything (for example, it never makes a push sender key or flushes the audit trail).

## Keeping and checking a report

The newest 50 reports are kept. Each has a SHA-256 digest over its canonical JSON: the report without its `digest` field, keys sorted,
separators `,` and `:` with no spaces, UTF-8. **Open** a kept report to see it again; the hub checks the digest and says if the saved copy
was changed after it was made.

Downloads:

- **JSON**: the report as kept, with its digest. To check it yourself:
  ```sh
  python3 -c "import json,hashlib,sys; b=json.load(open(sys.argv[1])); d=b.pop('digest'); print(hashlib.sha256(json.dumps(b,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()==d)" report.json
  ```
- **CSV**: one row per entry, for a spreadsheet (cells that start like a formula are prefixed with `'`).
- **Markdown**: the whole report, to read or attach.

The operations are `compliance_report` (framework, verify_audit), `compliance_reports_list` and `compliance_report_get` (id), portal only
(not over `/mcp` or a computer's key). Code: [`hubstore/compliance.py`](../hubstore/compliance.py),
[`static/js/compliance.js`](../static/js/compliance.js); tests: [`hub_tests/compliance_cases.py`](../hub_tests/compliance_cases.py).

## Using it with an assessment

- Make a report for the period's start and end, and keep the JSON with its digest in your evidence store.
- Pair each **Outside the hub** entry with your own document (incident response plan, contingency plan and test, training records,
  vendor reviews, the 3PAO's or CPA firm's report).
- For FedRAMP, the System Security Plan still describes the whole system boundary (the host, the reverse proxy, the computers and the AI
  services agents use); this report covers the hub's part.
- See also [`security-overview.md`](security-overview.md) for how each secret is kept and the known gaps.
