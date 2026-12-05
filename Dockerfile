# SponsorScout: one container with the website + API (used by Render).

# 1) Build the React website
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
# the website calls the API on the same address, under /api
ENV VITE_API_URL=/api
RUN npm run build

# 2) Python server
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt
COPY api/ api/
COPY pipeline/__init__.py pipeline/clean.py pipeline/
COPY serve.py .
COPY --from=web /web/dist web/dist

# Render gives the port in $PORT. --proxy-headers = see the visitor's real IP (for the AI rate limit).
CMD uvicorn serve:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips="*"
