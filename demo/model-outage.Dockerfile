FROM python:3.11-slim
WORKDIR /app
COPY demo/model_outage.py ./model_outage.py
USER 10001:10001
EXPOSE 8080
CMD ["python", "model_outage.py"]
