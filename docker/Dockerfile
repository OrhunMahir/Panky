# The pipeline and the demo. Build from the root of the repo: docker compose -f docker/compose.yml build
FROM python:3.13-slim

# What OpenCV needs, which the OCR uses
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir uv

WORKDIR /app
COPY . .
RUN uv sync --frozen --no-dev --group demo
# Load the OCR models once, so that the container needs no network later
RUN .venv/bin/python -c "from rapidocr import RapidOCR; RapidOCR()"

ENV PATH="/app/.venv/bin:$PATH" PYTHONUTF8=1
