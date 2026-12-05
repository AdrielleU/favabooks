# Threat model (rule 1.6) — keep it to one page; review when the architecture changes

Reviewed: 2026-12-05

This is a public repository: these files describe the software, never a
particular deployment.

## What we protect

- The user's books: Beancount ledgers, imported bank and card files, receipts
  and documents in the books folder
- The login in front of the web UI, and the integrity of the published image
  (`ghcr.io`)

## Entry points

- Web UI and JSON API (Fava + favabooks pages, `src/fava/`), including document
  upload (`src/fava/json_api.py`) and bank-file import
- `docker-compose.yml` (UI on `127.0.0.1` only) and `docker-compose-login.yml`
  (Caddy basic auth in front, `docker/Caddyfile`)
- Python importers loaded from the books folder (`PYTHONPATH=/books/importers`):
  code that runs inside the app
- CI and release workflows in `.github/workflows/` (image built and pushed by
  `release.yml`)

## Trust boundaries

- browser → (optional) Caddy login → app container → books folder (bind mount)
- anyone who can write the books folder can run code through importers
- GitHub Actions → container registry → servers that pull the image

## Top threats and what stops them

| Threat                                            | Mitigation                                                                            | Rule        |
| ------------------------------------------------- | ------------------------------------------------------------------------------------- | ----------- |
| Someone on the network reads or changes the books | default compose binds `127.0.0.1`; login compose adds bcrypt basic auth               | 11.9, 15.8  |
| Password and books sent in clear over the network | tracked privately (R-FAV-01, acknowledged 2026-12-05)                                 | 14.1 (open) |
| Malicious file uploaded or imported               | runs as a non-root user (`USER fava`); upstream Fava parsers                          | 6.4         |
| Malicious importer code in the books folder       | only the books owner should write `importers/`                                        | 15.3        |
| Vulnerable dependency or base-image package       | `uv.lock`, `pip-audit`/Trivy in CI (`image-scan.yml`, fails on fixable HIGH/CRITICAL) | 7.1, 7.2    |
| Tampered image                                    | built in CI from tags; base images pinned by tag, not digest                          | 5.6 (open)  |

## Open risks

Tracked privately in the company risk register while unfixed; security
acknowledged them on 2026-12-05: R-FAV-01, R-FAV-02, R-FAV-03, R-FAV-04,
R-FAV-05. Details are not published until fixed (then they move to the
changelog).
