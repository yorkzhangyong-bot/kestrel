# 0014. The CI quality gate was masked

- **Date**: 2026-11-28
- **Status**: Accepted. Moved verbatim from `CLAUDE.md`'s learned notes on 2026-12-09; the record describes the code as it was on its date, so a later record or the code itself wins where they differ.

`qa.yml`'s `quality` job ran ruff, the pytest + coverage step and
pip-audit as `<check> 2>&1 | tee -a qa-quality.log` under the runner's default shell, `bash -e {0}`, which has no
`pipefail`: each step reported `tee`'s exit code, so a failing check still passed (PR #57's green run logged
`Found 16 errors.` from ruff, all F401/F841/E741 in 014's integration tests, cleaned in the same change). The job
now sets `defaults: run: shell: bash`, which GitHub runs as `bash --noprofile --norc -eo pipefail {0}`, and the
traceability step's spec-only branch gained the `exit "${PIPESTATUS[0]}"` its other branch already had. Do not set
`pipefail` workflow-wide: `classify` and the review verdict step test `printf ... | grep -q ...`, and `grep -q`
exiting early can SIGPIPE the writer and flip the condition under `pipefail`. Never pipe a new gate step into `tee`
without one of the two guards.
