# KariyerRadar eşleştirme API'si.
# Hem docker-compose (lokal) hem Hugging Face Spaces (Docker SDK) için kullanılır.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.cache/huggingface

# Hugging Face Spaces konteyneri 1000 kimlikli kullanıcıyla çalıştırır
RUN useradd --create-home --uid 1000 app
WORKDIR /app

# Önce sadece CPU'luk torch (CUDA'lı sürüm ~2 GB fazladan yer kaplar), sonra diğerleri
COPY requirements-api.txt .
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install -r requirements-api.txt

# Modeli imaja göm: konteyner her açıldığında internetten indirmesin
RUN python -c "from sentence_transformers import SentenceTransformer; \
SentenceTransformer('intfloat/multilingual-e5-small')"

# Sadece API'nin kullandığı kod ve beceri sözlüğü
COPY scraper/ scraper/
COPY matching/ matching/
COPY pipeline/seeds/skills.csv pipeline/seeds/skills.csv

RUN chown -R app:app /app
USER app

# Hugging Face Spaces 7860 portunu bekler
ENV PORT=7860
EXPOSE 7860
CMD ["sh", "-c", "uvicorn matching.api:app --host 0.0.0.0 --port ${PORT}"]
