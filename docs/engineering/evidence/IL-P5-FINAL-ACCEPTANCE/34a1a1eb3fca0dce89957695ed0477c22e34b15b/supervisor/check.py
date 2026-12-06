import re
import subprocess
from pathlib import Path

product = Path('/tmp/incidentlens-status-postintegration-20261206')
state = Path('/tmp/incidentlens-p4-outage-recovery-20261205/docs/engineering/evidence')
expected_branch = '34a1a1eb3fca0dce89957695ed0477c22e34b15b'
code_sha = '7ad316b907a04276f1c9c7833fe7501565ce36c4'
branch = subprocess.check_output(['git', '-C', str(product), 'rev-parse', 'feat/phase2-planning'], text=True).strip()
assert branch == expected_branch, branch
changed = subprocess.check_output(['git', '-C', str(product), 'diff', '--name-only', code_sha + '..' + branch], text=True).splitlines()
assert changed and all(path == 'README.md' or path.startswith('docs/') for path in changed), changed
assert subprocess.run(['git', '-C', str(product), 'diff', '--quiet', code_sha + '..' + branch, '--', 'backend', 'frontend', 'scripts', 'compose.yaml', 'infra']).returncode == 0
status = (product / 'docs/engineering/PRODUCT_STATUS.md').read_text()
mandatory = [line for line in status.splitlines() if line.startswith('| R-') and '| Mandatory | ACCEPTED_INTEGRATED |' in line]
assert len(mandatory) == 16, len(mandatory)
full_gate = (product / f'docs/engineering/evidence/IL-P5-DEMO/{code_sha}/post-integration-attempt-2/RESULT.md').read_text()
assert code_sha in full_gate and 'timeout --signal=TERM --kill-after=30s 1200s ./scripts/verify.sh' in full_gate
assert re.search(r'exit code\s+`?0`?', full_gate), 'full-gate evidence must state exit code 0'
clean_clone_sha = '04800748a100f740b9f1237a12c7abeef0c8d286'
clean_clone = (product / f'docs/engineering/evidence/IL-P5-RELEASE-DOCS/{clean_clone_sha}/clean-clone-default/RESULT.md').read_text()
assert clean_clone_sha in clean_clone and '**Result: PASS' in clean_clone
release_candidate = 'dde616de295f4eec29c709d25742957a9a890819'
assert 'PASS' in (product / f'docs/engineering/evidence/IL-P5-RELEASE-EVIDENCE-GIT-HYGIENE/{release_candidate}/tester/RESULT.md').read_text()
assert 'APPROVED' in (product / f'docs/engineering/evidence/IL-P5-RELEASE-EVIDENCE-GIT-HYGIENE/{release_candidate}/reviewer/REPORT.md').read_text()
final_reports = state / 'IL-P5-RELEASE-DOCS-POST-INTEGRATION-RECONCILIATION' / expected_branch
assert 'PASS' in (final_reports / 'tester/RESULT.md').read_text()
assert 'APPROVED' in (final_reports / 'reviewer/REPORT.md').read_text()
assert 'not production-ready' in status.lower()
print(f'PASS: branch {branch}; {len(mandatory)}/16 mandatory requirements ACCEPTED_INTEGRATED; full scripts/verify.sh exit 0 is recorded for code SHA {code_sha}; clean-clone real-stack evidence {clean_clone_sha} is PASS; exact docs candidate {expected_branch} has independent tester PASS/reviewer APPROVED; {len(changed)} changed paths since code SHA are README/docs/evidence only.')
print('Limitations retained: external live model behavior and production operations are not verified; this does not establish production readiness.')
