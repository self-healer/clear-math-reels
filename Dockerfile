# Clear Math reels: Python pipeline + Playwright/Chromium frames + ffmpeg (with flite for dry runs).
# The Playwright base image tag must match the playwright version in package.json.
FROM mcr.microsoft.com/playwright:v1.63.0-noble

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PIP_BREAK_SYSTEM_PACKAGES=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/hf \
    NODE_PATH=/opt/node/node_modules

RUN apt-get update && apt-get install -y --no-install-recommends \
        python3 python3-pip ffmpeg fonts-inter fonts-jetbrains-mono fontconfig git ca-certificates \
    && fc-cache -f && rm -rf /var/lib/apt/lists/*

# node dependency lives outside /app so a bind-mounted checkout does not hide it
WORKDIR /opt/node
COPY package.json ./
RUN npm install --omit=dev --no-audit --no-fund

WORKDIR /app
COPY requirements.txt ./
RUN pip3 install -r requirements.txt

# bake the word-timestamp model into the image (no download at run time).
# --build-arg WHISPER_PREFETCH=0 skips it (the renderer then falls back to proportional timing).
ARG WHISPER_PREFETCH=1
RUN mkdir -p /opt/hf && if [ "$WHISPER_PREFETCH" = "1" ]; then \
      python3 -c "from faster_whisper import WhisperModel; WhisperModel('base.en', device='cpu', compute_type='int8')"; \
    fi && chmod -R a+rwX /opt/hf

COPY . .
# sanity: ffmpeg has flite, fonts are present, tests pass
RUN ffmpeg -hide_banner -filters 2>/dev/null | grep -q flite \
    && fc-list | grep -q "Inter" \
    && python3 -m pytest -q tests

CMD ["python3", "-m", "src.pipeline", "--dry-run"]
