FROM python:3.11-slim
WORKDIR /app
COPY demo/workload.py demo/scenarios.json demo_manifest.py ./
RUN mkdir -p /var/lib/incidentlens-demo && chown 10001:10001 /var/lib/incidentlens-demo
USER 10001:10001
EXPOSE 9100
CMD ["python", "workload.py"]
