# Stage 1: build the dashboard in live-data mode, served from the same origin as the API.
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
ENV VITE_USE_SAMPLE_DATA=false VITE_API_BASE_URL=
RUN npm run build

# Stage 2: API, detection/AI engine and the monitored demo services in one container.
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8000
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY ai_engine ./ai_engine
COPY monitoring ./monitoring
COPY sentora ./sentora
COPY --from=web /web/dist ./frontend/dist
RUN useradd -m sentora && chown -R sentora /app
USER sentora
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/api/v1/health')"
CMD ["python", "-m", "sentora"]
