# Security configuration

IncidentLens defaults to `SECURITY_MODE=development` for local development and the demo
Compose stack. That mode accepts only the configured `DEV_WORKSPACE_TOKENS` map for user
API requests. Development credentials must not be used in production.

For production, set `SECURITY_MODE=production`, leave `DEV_WORKSPACE_TOKENS` empty, and
provide separate `WORKSPACE_TOKENS` and `WEBHOOK_WORKSPACE_TOKENS` maps. Each map is a
comma-separated list of `credential:workspace-slug` entries. Each credential must be exactly
64 lowercase hexadecimal characters with at least 12 distinct characters. Repeated blocks,
long uniform runs, and monotonic hex sequences are rejected. Workspace slugs use lowercase
letters, digits, and single hyphens. The user and Alertmanager maps cannot share credentials.

Generate independent credentials with `python -c 'import secrets; print(secrets.token_hex(32))'`
and place each generated value in the appropriate map:

```dotenv
SECURITY_MODE=production
DEV_WORKSPACE_TOKENS=
WORKSPACE_TOKENS=<first-generated-value>:acme
WEBHOOK_WORKSPACE_TOKENS=<second-generated-value>:acme
```

Keep generated credentials in the deployment secret store.
Do not put real credentials in source control. Production API startup fails closed when the
mode, development map, or production credential maps are invalid. Settings representations
mask credential values.
