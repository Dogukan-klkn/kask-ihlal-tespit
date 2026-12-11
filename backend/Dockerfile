# syntax=docker/dockerfile:1
# Backend image (PROJE.md 4, NFR-08). Build context: backend/.
FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
# Slow or flaky networks: long timeouts, retries, and a download cache that survives failed builds.
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund --fetch-timeout=600000 --fetch-retries=6 --fetch-retry-mintimeout=20000
COPY . .
# prisma generate does not connect; the config only needs a syntactically valid URL here.
RUN MIGRATION_DATABASE_URL=postgresql://build:build@localhost:5432/build npx prisma generate && npm run build

FROM node:24-alpine
WORKDIR /app
ENV NODE_ENV=production \
    NPM_CONFIG_UPDATE_NOTIFIER=false
# node_modules keeps the dev tools the start-up steps need (prisma CLI for migrations, tsx for
# the app-user and seed scripts); simpler than a separate tools image for a course project.
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/dist ./dist
COPY --from=build /app/src/generated ./src/generated
COPY package.json prisma.config.ts docker-entrypoint.sh ./
COPY prisma ./prisma
COPY src/config ./src/config
COPY src/auth/password.ts ./src/auth/password.ts
RUN chmod +x docker-entrypoint.sh && mkdir -p /data/evidence && chown -R node:node /data
USER node
EXPOSE 3000
ENTRYPOINT ["./docker-entrypoint.sh"]
