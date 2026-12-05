FROM mcr.microsoft.com/playwright:v1.52.0-noble
WORKDIR /app/frontend
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN corepack enable && pnpm install --frozen-lockfile
COPY frontend ./
COPY demo/scenarios.json /app/demo/scenarios.json
CMD ["sh", "-c", "until curl -fsS http://frontend:5173 >/dev/null && curl -fsS http://api:8000/readyz >/dev/null; do sleep 1; done; if [ -n \"${E2E_SPEC_FILE:-}\" ]; then if [ \"${RUN_GRAFANA_E2E:-0}\" = \"1\" ]; then pnpm exec playwright test \"$E2E_SPEC_FILE\" --workers=1; else pnpm exec playwright test \"$E2E_SPEC_FILE\" --workers=1 --grep-invert @grafana; fi; else if [ \"${RUN_GRAFANA_E2E:-0}\" = \"1\" ]; then pnpm exec playwright test --workers=1 --grep-invert @demo; else pnpm exec playwright test --workers=1 --grep-invert '@grafana|@demo'; fi; fi"]
