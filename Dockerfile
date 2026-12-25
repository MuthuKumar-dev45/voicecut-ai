FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VOICECUT_HOSTED=1
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libgomp1 ca-certificates && rm -rf /var/lib/apt/lists/* && useradd --system --create-home voicecut
WORKDIR /app
COPY requirements.txt setup_models.py ./
RUN pip install --no-cache-dir -r requirements.txt gunicorn==23.0.0 && python setup_models.py
COPY --chmod=0644 server.py media.py studio.py index.html sample.wav ./
USER voicecut
EXPOSE 10000
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-10000} --workers 1 --threads 3 --timeout 180 --worker-tmp-dir /tmp server:app"]
