FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py .
ENV APP_MODULE=app_v2
# Un seul worker : l'état en mémoire (dernière mesure) est local au processus.
CMD ["sh", "-c", "uvicorn ${APP_MODULE}:app --host 0.0.0.0 --port 8000"]
