FROM python:3.12-slim-bookworm AS backend
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
COPY requirements-audit.txt .
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r backend/requirements.txt -r requirements-audit.txt \
    && groupadd --gid 10001 finsight && useradd --uid 10001 --gid finsight --create-home finsight
COPY backend/app/ backend/app/
COPY scripts/ scripts/
COPY models/ models/
COPY sql/ sql/
COPY data/ data/
RUN mkdir -p data/synthetic /storage /keys && chown 10001:10001 data/synthetic /storage
USER 10001:10001
CMD ["python","-m","scripts.container_runtime","api"]

FROM node:22-bookworm-slim AS webbuild
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ .
RUN npm run build

FROM nginxinc/nginx-unprivileged:stable-alpine AS frontend
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=webbuild /web/dist/ /usr/share/nginx/html/
EXPOSE 8080
