# Engineering decisions

## ED-001: Markdown roles are the portable configuration

Codex CLI 0.172.0 supports native generic subagents but no verified project-local custom-agent
TOML schema. The supervisor embeds the relevant role file in every delegation request.
