FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home studio
RUN mkdir -p /opt/studio-models && python -c "import urllib.request, hashlib, pathlib; p=pathlib.Path('/opt/studio-models/u2netp.onnx'); urllib.request.urlretrieve('https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx',p); assert hashlib.sha256(p.read_bytes()).hexdigest() == '309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8'; assert hashlib.md5(p.read_bytes()).hexdigest() == '8e83ca70e441ab06c318d82300c84806'"
COPY backend/ .
USER studio
EXPOSE 8000
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8000"]
