# Security configuration

IncidentLens defaults to `SECURITY_MODE=development` for local development and the demo
Compose stack. That mode accepts only the configured `DEV_WORKSPACE_TOKENS` map for user
API requests. Development credentials must not be used in production.

For production, set `SECURITY_MODE=production`, leave both development token maps empty, and
provide separate `WORKSPACE_TOKENS`, `WORKSPACE_ROLE_TOKENS`, and
`WEBHOOK_WORKSPACE_TOKENS` maps. `WORKSPACE_TOKENS` is the compatible legacy owner map and
contains comma-separated `credential:workspace-slug` entries. `WORKSPACE_ROLE_TOKENS` contains
comma-separated `credential:workspace-slug:role` entries, where role is `viewer`, `responder`, or
`owner`. User and Alertmanager credentials must be disjoint, and one user credential cannot occur
in both user maps. Unknown roles, malformed entries, and duplicate or conflicting mappings fail
closed. Every credential must be exactly
64 lowercase hexadecimal characters with at least 12 distinct characters. Repeated blocks,
long uniform runs, and monotonic hex sequences are rejected. Workspace slugs use lowercase
letters, digits, and single hyphens. The user and Alertmanager maps cannot share credentials.

Generate independent credentials with `python -c 'import secrets; print(secrets.token_hex(32))'`
and place each generated value in the appropriate map:

```dotenv
SECURITY_MODE=production
DEV_WORKSPACE_TOKENS=
DEV_WORKSPACE_ROLE_TOKENS=
WORKSPACE_TOKENS=<owner-generated-value>:acme
WORKSPACE_ROLE_TOKENS=<viewer-generated-value>:acme:viewer,<responder-generated-value>:acme:responder
WEBHOOK_WORKSPACE_TOKENS=<webhook-generated-value>:acme
```

Keep generated credentials in the deployment secret store.
Do not put real credentials in source control. Production API startup fails closed when the
mode, either development map, or production credential maps are invalid. Legacy credentials
without a role suffix retain owner permissions. Roles are bound to the authenticated token and
workspace; client headers, query parameters, and request bodies cannot change either value.
Alertmanager credentials remain separate and are not accepted by the user API.
Authenticated requests denied by role still consume the workspace's general request quota; permitted
expensive operations consume the general and expensive quotas together.

| Role | Allowed operations |
| --- | --- |
| viewer | Read workspace incidents, investigations, evidence, knowledge, chat history, and allowlisted Grafana dashboards. |
| responder | Viewer access plus create/resolve incidents, start investigations, and create chat turns. |
| owner | Responder access plus ingest or replace workspace knowledge/runbooks. |

This token-based policy identifies the credential's effective role. The browser accepts a
deployment-provided bearer credential, validates it with `/api/v1/session`, keeps it in memory, and
clears it on reload, disconnect, or an API 401. Credential issuance and delivery remain an external
deployment handoff; IncidentLens does not implement a gateway, password accounts, invitations, SSO,
token rotation, or self-service role management. Keep role credentials in the deployment secret
store and issue distinct credentials per workspace and role.
