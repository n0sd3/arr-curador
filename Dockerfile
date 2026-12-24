FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY scripts ./scripts
ENV PYTHONUNBUFFERED=1 CURADOR_DADOS=/dados
USER 1000:1000
EXPOSE 8700
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8700/saude')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8700", "--no-access-log"]
