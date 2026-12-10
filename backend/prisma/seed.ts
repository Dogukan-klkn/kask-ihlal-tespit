// Creates the first Admin from SEED_ADMIN_* (PROJE.md 18.4, decision 47).
// Idempotent: an existing user with that e-mail is left untouched.
import { PrismaPg } from '@prisma/adapter-pg';
import { PrismaClient } from '../src/generated/prisma/client.js';
import { hashPassword, MIN_PASSWORD_LENGTH } from '../src/auth/password.js';
import { loadDotEnv } from '../src/config/env.js';

loadDotEnv();
const { DATABASE_URL, SEED_ADMIN_EMAIL, SEED_ADMIN_PASSWORD, SEED_ADMIN_NAME } = process.env;
const missing = Object.entries({ DATABASE_URL, SEED_ADMIN_EMAIL, SEED_ADMIN_PASSWORD })
  .filter(([, v]) => !v)
  .map(([k]) => k);
if (missing.length) {
  console.error(`seed: missing environment variable(s): ${missing.join(', ')} (see backend/.env.example)`);
  process.exit(1);
}
if (SEED_ADMIN_PASSWORD!.length < MIN_PASSWORD_LENGTH) {
  console.error(`seed: SEED_ADMIN_PASSWORD must be at least ${MIN_PASSWORD_LENGTH} characters`);
  process.exit(1);
}

const prisma = new PrismaClient({ adapter: new PrismaPg({ connectionString: DATABASE_URL! }) });
const email = SEED_ADMIN_EMAIL!.trim().toLowerCase();
try {
  const existing = await prisma.user.findUnique({ where: { email } });
  if (existing) {
    console.log(`seed: user ${email} already exists, nothing to do`);
  } else {
    const user = await prisma.user.create({
      data: { email, fullName: SEED_ADMIN_NAME?.trim() || 'Admin', role: 'ADMIN', passwordHash: await hashPassword(SEED_ADMIN_PASSWORD!) },
    });
    await prisma.auditLog.create({
      data: { action: 'USER_CREATED', actorType: 'SYSTEM', entityType: 'user', entityId: user.id, details: { email, role: 'ADMIN', source: 'seed' } },
    });
    console.log(`seed: created Admin ${email}`);
  }
} finally {
  await prisma.$disconnect();
}
