FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py connector_feedback.py connector_flex.py dialogue.py digest_mix.py discovery_sources.py flex_news.py radar_postgres.py serve.py social_flex_feedback.py storage_lock.py ./
COPY static ./static
COPY templates ./templates
EXPOSE 3000
CMD ["python", "-u", "serve.py"]
