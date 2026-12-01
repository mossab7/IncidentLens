# Log artifact notes

`verify-full.log.gz` and `grafana-e2e.log.gz` preserve the raw command output byte-for-byte after gzip decompression. They are compressed because Docker Compose output includes trailing whitespace, which would fail the repository's `git diff --check` policy for plain-text artifacts. Other command outputs are stored as plain `.log` files.
