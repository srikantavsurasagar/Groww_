# Backend image for Fly.io. Build context is the repo root.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080 \
    HF_HOME=/app/.cache/huggingface

WORKDIR /app

# CPU-only torch keeps the image to a fraction of the CUDA build.
COPY backend/requirements.txt backend/requirements.txt
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install -r backend/requirements.txt

COPY config ./config
COPY backend ./backend

# Bake the embedding model into the image so the first request doesn't download it.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

# Build the corpus from the approved Groww pages. The corpus is git-ignored, so it
# must be generated here; a failed fetch fails the build instead of shipping an empty app.
RUN mkdir -p corpus \
    && python -m backend.app.cli.ingest load \
    && python -m backend.app.cli.ingest chunk \
    && python -m backend.app.cli.ingest embed \
    && python -m backend.app.cli.ingest index

RUN useradd --create-home app && chown -R app:app /app
USER app

EXPOSE 8080

# One worker only: sessions and rate limits are held in process memory.
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8080"]
