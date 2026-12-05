# Accepted security findings (rule 7.5)

Every finding we choose not to fix right now. Mirror each ID in `.trivyignore`
(or the audit tool's ignore list) with a comment pointing here. Re-decide on or
before the expiry date. `image-scan.yml` runs Trivy with `--ignore-unfixed`, so
the unfixed rows below do not fail CI; there is no `.trivyignore` yet.

| ID                                               | Package / where                      | Severity    | Why accepted                                                                                                             | Owner         | Expires    |
| ------------------------------------------------ | ------------------------------------ | ----------- | ------------------------------------------------------------------------------------------------------------------------ | ------------- | ---------- |
| CVE-2026-6653                                    | libxml2 in the Debian base image     | CRITICAL    | no Debian fix yet; take it with the first rebuild after the fix ships (weekly rebuild, 6.7)                              | project owner | 2027-03-05 |
| ~87 Debian CVEs (IDs in the image-scan report)   | OS packages in the Debian base image | HIGH        | no Debian fix yet; same as above                                                                                         | project owner | 2027-03-05 |
| soupsieve 2.10 advisory (ID in the audit report) | `uv.lock`, only for Python < 3.11.5  | unconfirmed | not installed in the image (it uses Python 3.15, which gets soupsieve 4.1.3)                                             | project owner | 2027-03-05 |
| 3 old Fava CVEs (IDs in the image-scan report)   | Fava package, matched by version     | MEDIUM      | false positives: the advisories are for old upstream Fava releases, and Trivy matches them to this fork's version number | project owner | 2027-03-05 |
