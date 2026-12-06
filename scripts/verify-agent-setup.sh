#!/usr/bin/env bash
set -euo pipefail
for f in AGENTS.md docs/engineering/AGENT_PROTOCOL.md docs/engineering/SUPERVISOR.md docs/engineering/PROGRESS.md docs/engineering/LAUNCH.md docs/engineering/SMOKE_TEST.md docs/engineering/state/tasks.json docs/engineering/plans/README.md; do test -f "$f"; done
python3 -m json.tool < <(sed -n '/^```json$/,/^```$/p' docs/engineering/PROGRESS.md | sed '1d;$d') >/dev/null
python3 -m json.tool docs/engineering/state/tasks.json >/dev/null
echo "agent workflow documents: valid"
