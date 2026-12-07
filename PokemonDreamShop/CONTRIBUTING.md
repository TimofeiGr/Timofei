# Development Rules

Use `main` for verified revisions, `feature/<short-name>` for work and
`fix/<short-name>` for corrections. Use small commits named
`feat: ...`, `fix: ...`, `test: ...` or `docs: ...`.

Each task records its FR/SC reference, acceptance conditions, checks and known
limitations in `docs/development.md`. Run the formatter, linter and unit tests
before merging. End-to-end tests run separately against a prepared test server.
Never commit database files, backups, personal photos, secrets or test output.

The repository starts on 2026-10-28 from an existing prototype. Its first commit
is a baseline, not evidence of earlier incremental development. Later commits
record the actual stage 4 and 5 changes made after that baseline.
