# Verification log artifacts

Raw command transcripts and outputs are retained byte-for-byte in `commands.tsv.gz`, `cleanup.log.gz`, and matching `.log.gz` files; recover them with gzip decompression. Docker Compose output and transcript lines contain trailing whitespace, so raw logs are compressed to keep `git diff --check` clean. `metadata.txt`, `tester-report.md`, `reviewer.md`, and this note are retained as text.
