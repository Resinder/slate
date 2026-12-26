# Slate Studio in a container, see docs/docker.md. The engines are not in it: Slate Studio installs them into /slate, or uses those of another computer.
FROM python:3.13-slim
# libgomp1, libvulkan1: for llama.cpp and whisper.cpp, which Slate Studio gets itself; curl: for the health check and to ask the API from inside
RUN apt-get update && apt-get install -y --no-install-recommends curl libgomp1 libvulkan1 && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 1000 --create-home slate && install -d -o slate -g slate /slate
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt
COPY LICENSE README.md ./
COPY backend backend
COPY frontend frontend
COPY docs/help.md docs/
# which version this is: docker build --build-arg COMMIT=$(git rev-parse HEAD)
ARG COMMIT=""
RUN echo "$COMMIT" > backend/version.txt
# /slate: everything that Slate Studio keeps and installs. PYTHONDONTWRITEBYTECODE: /app belongs to root
ENV SLATE_HOME=/slate SLATE_IMAGE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER slate
VOLUME /slate
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=15s --start-period=60s CMD curl -fsS -o /dev/null "http://127.0.0.1:${SLATE_PORT:-7860}/health"
CMD ["python","-I","-s","-X","utf8","backend/server.py"]
