import { BCRYPT_ROUNDS, DUMMY_HASH, hashPassword, verifyPassword } from './password.js';

describe('password hashing (bcrypt)', () => {
  it('stores a salted bcrypt hash, never the plain password', async () => {
    const a = await hashPassword('s3cret-pass', 4);
    const b = await hashPassword('s3cret-pass', 4);
    expect(a).not.toContain('s3cret-pass');
    expect(a).toMatch(/^\$2[aby]\$04\$/);
    expect(a).not.toEqual(b); // random salt
  });

  it('verifies the right password and rejects a wrong one', async () => {
    const h = await hashPassword('correct horse', 4);
    await expect(verifyPassword('correct horse', h)).resolves.toBe(true);
    await expect(verifyPassword('correct hors', h)).resolves.toBe(false);
  });

  it('uses the production work factor by default', async () => {
    expect(DUMMY_HASH).toMatch(new RegExp(`^\\$2[aby]\\$${BCRYPT_ROUNDS}\\$`));
    await expect(verifyPassword('anything', DUMMY_HASH)).resolves.toBe(false);
  });
});
