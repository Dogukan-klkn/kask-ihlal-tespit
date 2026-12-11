#!/bin/sh
# Start-up order: migrations (table owner) -> application login (least privilege, decision 52)
# -> first Admin (idempotent) -> API, which connects with DATABASE_URL only.
set -e
npx prisma migrate deploy
npx tsx prisma/create-app-user.ts
npx tsx prisma/seed.ts
exec node dist/main.js
