# KariyerRadar eşleştirme API'si.
# docker-compose ile lokalde; istenirse Docker destekleyen herhangi bir bulut servisinde çalışır.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.cache/huggingface

# root olmayan kullanıcıyla çalıştır (güvenlik)
RUN useradd --create-home --uid 1000 app
WORKDIR /app

COPY requirements-api.txt .
RUN pip install -r requirements-api.txt

# Sadece API'nin kullandığı kod ve beceri sözlüğü
COPY scraper/ scraper/
COPY matching/ matching/
COPY pipeline/seeds/skills.csv pipeline/seeds/skills.csv

# Modeli (ONNX) imaja göm: konteyner her açıldığında internetten indirmesin
RUN python -c "from matching.embedder import E5Embedder; E5Embedder().embed_query('test')"

RUN chown -R app:app /app
USER app

# Port ortam değişkeniyle değiştirilebilir (bulut servisleri genelde PORT verir)
ENV PORT=7860
EXPOSE 7860
CMD ["sh", "-c", "uvicorn matching.api:app --host 0.0.0.0 --port ${PORT}"]
