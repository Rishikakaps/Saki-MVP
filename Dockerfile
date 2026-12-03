FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server ./server
COPY web ./web
RUN useradd --uid 10001 -m saki
USER saki
EXPOSE 8000
CMD ["uvicorn","server.main:app","--host","0.0.0.0","--port","8000"]
