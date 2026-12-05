FROM python:3.11-slim
WORKDIR /app
COPY demo/scenarios.json /app/scenarios.json
COPY demo_manifest.py /app/demo_manifest.py
COPY scripts/demo_cli.py /app/demo_cli.py
USER 10001:10001
ENTRYPOINT ["python", "/app/demo_cli.py"]
