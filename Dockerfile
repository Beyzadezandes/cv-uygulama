# Kariyerizi · yayın imajı (Render / Railway / herhangi bir Docker sunucusu)
#
# 1. aşama: React arayüzünü derler.
FROM node:22-alpine AS ui
WORKDIR /ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY ui/ ./
RUN npm run build

# 2. aşama: FastAPI uygulaması + derlenmiş arayüz.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    SEED_DEMO_DATA=false \
    DATABASE_PATH=/data/jobmatch.db \
    PORT=8000
# PDF'lerde Türkçe karakterler için DejaVu yazı tipi.
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt pyproject.toml ./
RUN pip install --no-cache-dir -r requirements.txt
COPY jobmatch ./jobmatch
COPY --from=ui /ui/dist ./ui/dist
# Kalıcı veri (SQLite, PDF'ler, outbox, yedekler, şifreleme anahtarı) /data diskinde tutulur.
# Uygulama root olmayan kullanıcıyla çalışır: bir açık bulunsa bile sistem dosyalarına yazamaz.
RUN useradd --system --uid 10001 --home /app kariyerizin \
    && mkdir -p /data \
    && chown -R kariyerizin:kariyerizin /data /app
USER kariyerizin
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/healthz' % os.environ.get('PORT','8000'), timeout=4)" || exit 1
# --proxy-headers: platformun HTTPS vekilinden gelen şema/adres bilgisi güvenle okunur
# (çerez ve Origin denetimi https adresiyle çalışır).
CMD ["sh", "-c", "uvicorn jobmatch.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
