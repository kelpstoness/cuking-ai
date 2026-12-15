FROM python:3.12-slim

ARG CHATBOT_UID=1000

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CHATBOT_DATA_DIR=/data \
    CHATBOT_KNOWLEDGE_SOURCE=backend

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --uid "$CHATBOT_UID" --no-create-home --shell /usr/sbin/nologin chatbot \
    && mkdir -p /data \
    && chown chatbot /data

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY app.py config.py rag.py intent.py knowledge_sync.py ./
COPY intent_model/ ./intent_model/

USER chatbot

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=3).close()"]

CMD ["python", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
