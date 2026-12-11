# syntax=docker/dockerfile:1
# Frontend image (PROJE.md 4, NFR-08). Build context: frontend/.
FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
# Slow or flaky networks: long timeouts, retries, and a download cache that survives failed builds.
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund --fetch-timeout=600000 --fetch-retries=6 --fetch-retry-mintimeout=20000
COPY . .
# Vite bakes these in at build time (PROJE.md 18.5); the browser calls the backend directly.
ARG VITE_API_URL
ARG VITE_WS_URL
RUN test -n "$VITE_API_URL" && test -n "$VITE_WS_URL" || (echo "VITE_API_URL and VITE_WS_URL build args are required" && exit 1)
RUN npm run build

FROM nginx:1.29-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
