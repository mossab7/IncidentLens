# Publication record provenance reconciliation

- Accepted integration base: `34a1a1eb3fca0dce89957695ed0477c22e34b15b`.
- Source operational ledger commit: `78edb670833ad1756f5c31488635b6034a02d9fe` on local branch `state/incidentlens-resume-20261205`.
- This is a supervisor-ledger transcription, not raw terminal stdout. Original command seconds and raw stdout were not retained.

## d772 publication

The source ledger records the following explicit-SHA push command with exit code 0:

`GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=10' timeout 60s git push origin d772c9d97f7add1c8180016f42ae3c452382fb4a:refs/heads/feat/phase2-planning`

It then records this bounded remote-ref command with exit code 0:

`GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=10' timeout 45s git ls-remote --heads origin refs/heads/feat/phase2-planning refs/heads/main`

Recorded output: `d772c9d97f7add1c8180016f42ae3c452382fb4a refs/heads/feat/phase2-planning` and `3e99c24141e8bdca986156d0267e3c138ff75afd refs/heads/main`.

## 34a remote observation

The historical 34a push command/result were not retained. The independent reviewer’s command log records a later bounded `git ls-remote` command at `2026-12-06 01:53:48 UTC`, exit code 0, returning `34a1a1eb3fca0dce89957695ed0477c22e34b15b refs/heads/feat/phase2-planning`. This supports a current remote-ref observation only; it does not establish the historical push command or exit status. The exact review command log is preserved at `../IL-P5-FINAL-STATUS-AND-PUBLICATION-RECORD/4c67493518a531e4b5190d43da7ff8a34d7acc3c/reviewer/commands.log`.

No claim is made about a 34a historical command or timestamp beyond the independently recorded query time. No main promotion or PR merge occurred.
