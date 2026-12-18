# Legenddary Studio production image
FROM node:22-bookworm-slim

WORKDIR /app
ENV CI=true

# Install dependencies (needed for the build). ffmpeg-static fetches a Linux x64 FFmpeg binary here.
COPY package.json package-lock.json ./
RUN npm ci --include=dev

COPY . .
RUN npm run build

ENV NODE_ENV=production
ENV PORT=3001
ENV DATA_DIR=/app/data
RUN mkdir -p /app/data

EXPOSE 3001
VOLUME ["/app/data"]

CMD ["node", "dist-server/server/index.js"]
