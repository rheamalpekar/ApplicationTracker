FROM node:22-slim AS frontend
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
COPY --from=frontend /web/dist ./frontend/dist
RUN useradd -m app && chown -R app:app /app
USER app
EXPOSE 8000
CMD ["sh","-c","uvicorn src.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
