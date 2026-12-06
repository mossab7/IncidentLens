# Independent tester result — IL-P5-RELEASE-EVIDENCE-GIT-HYGIENE

Verdict: PASS for exact candidate dde616de295f4eec29c709d25742957a9a890819.

- Test worktree: /tmp/incidentlens-release-hygiene-tester-dde-20261206 (fresh detached worktree).
- Base SHA: 7ad316b907a04276f1c9c7833fe7501565ce36c4.
- Test window: 2026-12-06T00:42:31Z to 2026-12-06T00:45:36Z.
- Candidate remained at the exact SHA and the detached worktree was clean after verification.
- No product tests, Docker, Playwright, or aggregate gate were run. This candidate changes only README/docs and evidence files.

Checks:

- The complete 7ad-to-candidate diff contains 39 paths, all README.md or docs/.
- git diff --check 7ad316b907a04276f1c9c7833fe7501565ce36c4..HEAD exited 0.
- All 16 changed Markdown files have balanced fences and 46 local links resolve.
- The five .log.gz files decompress byte-for-byte to the five raw logs in preserved source candidate 01cf. Their SHA-256 values match the canonical preflight manifest.
- The copied tester report differs from the original 01cf file only by replacing four two-space Markdown line breaks with <br>; its wording is otherwise unchanged.
- The clean-clone RESULT.md accurately describes deterministic gzip delivery and byte-identical decompression.
- A bounded high-confidence scan over changed text and decompressed logs found no private-key, AWS key, GitHub token, OpenAI-like credential, or long credential-assignment patterns. No sensitive paths or unintended build/runtime directories were included. This is not an exhaustive secret audit.
- Commit ancestry is 7ad -> 92c486a83229324f90c7443f0e17a5d74624b57c -> dde616de295f4eec29c709d25742957a9a890819. Rejected docs candidates 1f87e0f and 37e68ee are not ancestors.
- The exact 7ad gate evidence records timeout --signal=TERM --kill-after=30s 1200s ./scripts/verify.sh, exit 0, and the interactive host-origin real-browser regression passing 1/1. This evidence was inspected, not rerun; executable paths are unchanged.

Two preliminary local checker runs exited 1 because their assertions over-specified the gate wording and expected every compressed filename to be spelled out individually in the summary. Inspection confirmed the recorded wording uses the accurate *.log.gz pattern; a corrected checker then passed. These were tester-harness assertion issues, not candidate failures or product repair attempts. Candidate and source worktrees remained unchanged.
