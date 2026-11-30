FROM mcr.microsoft.com/playwright:v1.52.0-noble
WORKDIR /app/frontend
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN corepack enable && pnpm install --frozen-lockfile
COPY frontend ./
CMD ["sh", "-c", "until curl -fsS http://frontend:5173 >/dev/null && curl -fsS http://api:8000/readyz >/dev/null; do sleep 1; done; pnpm test:e2e"]
