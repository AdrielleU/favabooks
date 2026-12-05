# Data classification and flow (rules 4.1–4.7)

Reviewed: 2026-12-05

This is a public repository: it holds code and starter templates only, never a
user's books.

| Data                                                | Class                                        | Comes from              | Stored in                                       | Who can access (15.3)                             | Retention (21.4)  |
| --------------------------------------------------- | -------------------------------------------- | ----------------------- | ----------------------------------------------- | ------------------------------------------------- | ----------------- |
| Ledgers (`.beancount`), chart of accounts, settings | confidential                                 | the user, the app       | books folder on the host (bind mount `./books`) | the books owner and anyone they give the login to | the user's choice |
| Bank / card / payout imports (CSV, OFX, …)          | confidential (account details, transactions) | user upload or `inbox/` | books folder                                    | as above                                          | the user's choice |
| Receipts and documents                              | confidential, may hold PII                   | user upload             | books folder `documents/`                       | as above                                          | the user's choice |
| Login user and bcrypt hash                          | confidential (secret)                        | `.env`                  | host `.env`, Caddy container env                | host admin                                        | until changed     |
| Starter templates (`ledger-*/`), code               | public                                       | repo                    | git, image                                      | public                                            | in git            |

## Encryption per data store (rules 14.1–14.12)

| Store                                | At rest                                                 | In transit                                                                                                   | In backup                                                  | Keys held by |
| ------------------------------------ | ------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------- | ------------ |
| Books folder on the host             | host disk encryption: deployment's choice (unconfirmed) | —                                                                                                            | not provided by the app; deployment's backup (unconfirmed) | host admin   |
| Browser ↔ app                        | —                                                       | default compose: loopback only; login compose: plain HTTP on `:80`, TLS must be added in front (unconfirmed) | —                                                          | —            |
| `.env` (login hash)                  | host disk (unconfirmed)                                 | —                                                                                                            | unconfirmed                                                | host admin   |
| Container registry image (code only) | registry-managed                                        | TLS                                                                                                          | registry                                                   | GitHub       |

## Third-party services that receive data (rules 20.2, 20.3)

| Service                                                | Data it receives                                     | Agreement (SOC 2 report / BAA / DPA)                    |
| ------------------------------------------------------ | ---------------------------------------------------- | ------------------------------------------------------- |
| None by default                                        | the app makes no outbound calls with the user's data | —                                                       |
| GitHub (repo, Actions, container registry)             | code only                                            | GitHub terms                                            |
| AI assistant the user chooses (optional, `ledger-ai/`) | whatever books files the user lets it read           | the user's own agreement with that vendor (unconfirmed) |

Classes: public · internal · confidential · PHI/PII.

## Rules for this project

- Test data is synthetic: `tests/` and the `ledger-*` starters hold only made-up
  records.
- Real books never enter git or images: keep them outside the repo
  (`.gitignore`, `.dockerignore`).
