FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MPLBACKEND=Agg \
    STOCKFISH_PATH=/usr/games/stockfish \
    OUTPUT_FOLDER=/tmp/pvm_jobs

RUN apt-get update \
    && apt-get install -y --no-install-recommends stockfish \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements-cloudflare.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY PVM_web.py /app/PVM_web.py
COPY templates /app/templates

EXPOSE 8080

CMD ["uvicorn", "PVM_web:app", "--host", "0.0.0.0", "--port", "8080"]
