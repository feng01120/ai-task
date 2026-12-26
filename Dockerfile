# ai-task container image: offline, standard-library only.
# Build:  docker build -t ai-task:0.2.0 .
# Run:    docker run --rm ai-task:0.2.0 template list
#         docker run --rm -v "$PWD/runs:/app/runs" ai-task:0.2.0 demo --force
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

COPY src/ ./src/
COPY scripts/ ./scripts/
COPY schemas/ ./schemas/
COPY templates/ ./templates/
COPY skills/ ./skills/
COPY config/ ./config/
COPY fixtures/ ./fixtures/
COPY eval/ ./eval/
COPY runs/ ./runs/
COPY requirements.lock README.md LICENSE ./

ENTRYPOINT ["python", "-m", "ai_task"]
CMD ["--help"]