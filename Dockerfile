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
RUN pip install --no-cache-dir -r requirements.txt && playwright install --with-deps chromium \
    && useradd -m social && install -d -o social /data
COPY engine .
COPY --from=site /web/dist /app/web/dist
USER social
CMD ["python", "-m", "app"]
