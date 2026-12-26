# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 0.2.x | Yes |
| < 0.2 | No |

## Design boundaries relevant to security

`ai-task` is a local-first, single-user tool. By default it:

- makes **no network requests** (`offline: true`; the external HTTP adapter is opt-in via
  `config/default.yaml` + `evidence build --online`);
- runs **no shell commands** except a read-only `git rev-parse HEAD` when writing a manifest;
- invokes **no model APIs** and stores no credentials;
- evaluates acceptance `check` expressions that ship inside the repository's own
  `templates/*.yaml` (trusted local data) with empty builtins — they are **not** a sandbox for
  untrusted input. Do not load task templates from untrusted sources without reviewing the
  `acceptance[].check` strings first;
- writes only inside the run directory you pass to `start` / `--out` and the configured cache
  directory (`evidence/cache/` by default).

## Reporting a vulnerability

Please **do not** open a public issue for security problems. Instead, open a private
security advisory on the repository hosting service (GitHub → Security → Report a
vulnerability) with:

- a description of the issue and its impact,
- the affected version / commit,
- minimal reproduction steps (a command plus the observed output).

You can expect an acknowledgement within 7 days and a status update (fix plan or
disposition) within 30 days.

## Out of scope

- Attacks that require the user to load and trust a third-party template or skill file.
- Issues in the optional external HTTP adapter's upstream service.
- Prompt-injection style attacks against a model that consumes `output.md` outside this
  framework: `ai-task` guarantees traceable citations, not model-side resistance.