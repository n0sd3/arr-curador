FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /r.txt
RUN pip install --no-cache-dir -r /r.txt python-multipart==0.0.20
WORKDIR /sim
COPY sim/ /sim/
CMD ["uvicorn","sim:app","--host","0.0.0.0","--port","8701"]
