FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY config/ ./config/
COPY src/ ./src/

ENV PYTHONPATH=/app/src
ENV PORT=8080

CMD ["sh", "-c", "functions-framework --target=collect --source=src/main.py --port=${PORT}"]