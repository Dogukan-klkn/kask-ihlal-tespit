// Log Socket.IO violation events as JSON Lines (PLAN F9 latency runs): type, wall (epoch s), event_id.
// Usage (repo root): node infra/scripts/listen_violations.mjs <token file> <output.jsonl> [backend url]
// The token file holds an Admin or Operator JWT. No plate text is written.
import { appendFileSync, readFileSync } from 'node:fs';
import { createRequire } from 'node:module';

const [tokenFile, out, url = 'http://localhost:3000'] = process.argv.slice(2);
if (!tokenFile || !out) {
  console.error('usage: node infra/scripts/listen_violations.mjs <token file> <output.jsonl> [backend url]');
  process.exit(1);
}
const { io } = createRequire(new URL('../../frontend/package.json', import.meta.url))('socket.io-client');
const log = (type, fields = {}) =>
  appendFileSync(out, `${JSON.stringify({ type, wall: Date.now() / 1000, ...fields })}\n`);

const socket = io(url, { auth: { token: readFileSync(tokenFile, 'utf8').trim() }, transports: ['websocket'] });
socket.on('connect', () => { console.log('connected'); log('connected'); });
socket.on('disconnect', (reason) => { console.log('disconnected:', reason); log('disconnected', { reason }); });
socket.on('violation:new', (v) => log('notified', { event_id: v.id, camera: v.cameraId }));
socket.on('camera:status', (c) => log('camera', { camera: c.cameraId, status: c.status, fps: c.fps }));
