# Candidate evidence — final child repair

Task: IL-P4-GRAFANA-SIGNAL-BOUNDARY-RECOVERY
Candidate: 81be328b383463f3213473a8b3aa5d9938699764
Repair parent: feb2493afb8074efe27b028539b063de41411072
Original recovery base: 33bd981ac9b78d0a77d8c5930c383ede0db6b4e8
Authoritative accepted integration SHA: 3547bd206db17c725e1ce1e5de4d2e15c6646be5
The older accepted SHA e1b3c46c7553891b8b712502e11c2920feb7d3d0 is also an ancestor of the current accepted SHA.
Commit delta: tests/test_grafana_e2e_runner_cleanup.py only.
Portable process observer: bounded ps -o stat= -p PID; missing state is treated as process exit only when os.kill(PID, 0) confirms ESRCH. Missing ps, command errors/timeouts, permission failures, or inconsistent state fail explicitly. The completion test keeps the runner in the pre-wait DEBUG hook and asserts up-exit < timeout-completed < signal-injected < down-start; status 143; one teardown and all inventories.

Recorded rejected/unaccepted ancestry (each verified as ancestor; inherited through the assigned branch history):
- b2d14dcc559a1ce929a84d560cbfd7a57754ab3f
- 33bd981ac9b78d0a77d8c5930c383ede0db6b4e8
- 43fa0e6fcef303be740a5e6710b776cd6a72261d
- feb2493afb8074efe27b028539b063de41411072
- 5f2cdbc378907bbe42ce084a9b758514bc0a448d
- 94c3b54ef656453dfaaefc079d218155cb9ddfdd
- b2834c3f45dbdaf6fabc207a0822acb54c60efa9
- 43398c3e142c6fe52472b1d847de99c190f9a5d9
- 4711f1d21c5eb07b5b7d620d1077ca5edca2f98b
- 5a2774a39fed859807e8bff0a57c7e1b339cc309
- 80b44787330ade293236fbc28739b7cef6f5b8a9
- a43191ec243bbc77cb9de94e57f910987b17859e
- db96f21a054639f143e87b53ea185ce41ae5fed1
The following additional ancestor has prior tester/reviewer PASS but was recorded ready for integration and is not accepted-integrated: 00448f32140a33b6b6b2eabf175c683267311e26.
Not ancestors: f481396db5e791dd82dfa074a6481cd9896e307c, e3f2c88167699b3ea32f1fe11c40d1faa5a94138, 244edba5a55263bc9e0a82dfdfdc4795693afbf6.

All unaccepted history is inherited; no rejected commit was transplanted by this child delta. These ancestry facts do not approve prior commits. Any integration of the umbrella candidate requires fresh review of its complete diff from accepted product SHA 3547bd206db17c725e1ce1e5de4d2e15c6646be5 and the complete quality gate; squash integration only after approval.

Implementer local verification: focused completion test 1 passed; full cleanup suite 17/17; bash syntax, Ruff check/format and diff check exit 0. Exact-SHA tester/reviewer not yet run on this candidate.
