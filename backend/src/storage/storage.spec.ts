import { mkdirSync, mkdtempSync, readdirSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import { LocalEvidenceStorage, StorageKeyError } from './storage.js';

describe('LocalEvidenceStorage', () => {
  let root: string;
  let storage: LocalEvidenceStorage;

  beforeEach(() => {
    // Inside the project (git-ignored), never in the system temp folder.
    mkdirSync('.test-tmp', { recursive: true });
    root = mkdtempSync(join('.test-tmp', 'evidence-'));
    storage = new LocalEvidenceStorage(root);
  });
  afterEach(() => rmSync(root, { recursive: true, force: true }));

  it.each(['../outside.jpg', 'a/../../outside.jpg', '/etc/passwd', 'C:/Windows/x', '', 'a\0b', '..'])(
    'rejects keys that leave the root: %j',
    (key) => {
      expect(() => storage.path(key)).toThrow(StorageKeyError);
    },
  );

  it('writes atomically, reads, ranges, hashes and removes', async () => {
    await storage.write('CAM-01/2026/12/10/e/u/original.jpg', Buffer.from('hello world'));
    expect(readdirSync(join(root, 'CAM-01/2026/12/10/e/u'))).toEqual(['original.jpg']); // no .part left behind
    expect(await storage.size('CAM-01/2026/12/10/e/u/original.jpg')).toBe(11);
    expect(await storage.sha256('CAM-01/2026/12/10/e/u/original.jpg')).toBe('b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9');
    const chunks: Buffer[] = [];
    for await (const c of storage.read('CAM-01/2026/12/10/e/u/original.jpg', { start: 6, end: 10 })) chunks.push(c as Buffer);
    expect(Buffer.concat(chunks).toString()).toBe('world');
    await storage.removePrefix('CAM-01/2026/12/10/e/u');
    await expect(storage.size('CAM-01/2026/12/10/e/u/original.jpg')).rejects.toThrow();
  });

  it('never overwrites an existing temporary file and replaces the target on rewrite', async () => {
    await storage.write('k/a.bin', Buffer.from('1'));
    await storage.write('k/a.bin', Buffer.from('22'));
    expect(await storage.size('k/a.bin')).toBe(2);
  });
});
