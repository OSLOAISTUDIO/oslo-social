FROM node:24-slim AS site
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web .
RUN npm run build

FROM python:3.12-slim
WORKDIR /app/engine
ENV PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/opt/browsers BIND=0.0.0.0
COPY engine/requirements.txt .
# libatomic1: o Node que vem no Playwright precisa dela e a imagem slim não traz
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && pip install --no-cache-dir -r requirements.txt && playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m social && install -d -o social /data
COPY engine .
COPY --from=site /web/dist /app/web/dist
USER social
CMD ["python", "-m", "app"]
