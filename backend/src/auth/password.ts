import bcrypt from 'bcryptjs';

// bcrypt work factor (NFR-04). A security constant, not a tunable decision threshold.
export const BCRYPT_ROUNDS = 12;
export const MIN_PASSWORD_LENGTH = 8;

export function hashPassword(plain: string, rounds = BCRYPT_ROUNDS): Promise<string> {
  return bcrypt.hash(plain, rounds);
}

export function verifyPassword(plain: string, hash: string): Promise<boolean> {
  return bcrypt.compare(plain, hash);
}

// Compared against when the e-mail is unknown, so a failed login takes the same time either way.
export const DUMMY_HASH = bcrypt.hashSync('timing-equaliser', BCRYPT_ROUNDS);
