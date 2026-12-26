FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
# Dünya Türkiye saatiyle yaşar; Railway kapsayıcıları varsayılan olarak UTC.
ENV TZ=Europe/Istanbul PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY . /app
CMD ["python3", "/app/start.py"]
