FROM node:20-bookworm

WORKDIR /app

RUN apt-get update \
  && apt-get install -y --no-install-recommends python3 python3-pip \
  && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN python3 -m pip install --break-system-packages --no-cache-dir -r requirements.txt \
  && python3 -m playwright install --with-deps chromium

COPY server/package*.json ./server/
WORKDIR /app/server
RUN npm ci --omit=dev

WORKDIR /app
COPY server ./server
COPY pipeline ./pipeline
COPY config ./config
COPY data ./data
COPY reports ./reports

RUN mkdir -p /app/logs /app/run

ENV PORT=4000
ENV PYTHONUNBUFFERED=1

EXPOSE 4000

CMD ["node", "server/index.js"]
