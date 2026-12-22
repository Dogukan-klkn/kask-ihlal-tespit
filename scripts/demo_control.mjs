// Demo control service (decision 100): the only process that starts and stops the demo videos.
// Started by scripts\demo_start.ps1 with DEMO_MODE; listens on 127.0.0.1 only; every request needs
// the shared secret (header X-Demo-Secret, env DEMO_CONTROL_SECRET). The backend calls it when an
// Admin presses "Canlı demoyu başlat"; the edges are switched through their own 127.0.0.1 control
// port (edge/app/control.py). No dependencies beyond Node.
//
//   node scripts/demo_control.mjs <config.json>
//   config: { port, rtsp, logs, autorun, cameras: [{ id, stream, video, edgePort, loop }] }
//   loop false: the video plays once per run and the stream ends (CAM-02, decision 102); default true.
//
//   POST /run/start  videos from the beginning, then detection on   -> { cameras }
//   POST /run/stop   detection off, then videos stopped             -> { cameras }
//   GET  /status                                                    -> { cameras, streams }
import { spawn } from 'node:child_process';
import { timingSafeEqual } from 'node:crypto';
import { createWriteStream, readFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { join } from 'node:path';

const cfg = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const SECRET = process.env.DEMO_CONTROL_SECRET ?? '';
if (!SECRET) {
  console.error('DEMO_CONTROL_SECRET is not set');
  process.exit(2);
}
const STREAM_WARMUP_MS = 1500; // ffmpeg needs a moment until MediaMTX serves the path
const EDGE_RETRY_MS = 20000; // an edge still loading its model answers a little later

const log = (msg) => console.log(`${new Date().toISOString()} ${msg}`);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const streams = new Map(); // camera id -> ffmpeg child process

function startStream(cam) {
  const out = createWriteStream(join(cfg.logs, `stream-${cam.stream}.log`), { flags: 'a' });
  const loop = cam.loop === false ? [] : ['-stream_loop', '-1'];
  const child = spawn('ffmpeg', ['-nostdin', '-loglevel', 'error', '-re', ...loop, '-i', cam.video,
    '-c', 'copy', '-rtsp_transport', 'tcp', '-f', 'rtsp', `${cfg.rtsp}/${cam.stream}`], { windowsHide: true });
  child.stdout.pipe(out);
  child.stderr.pipe(out);
  child.on('exit', (code) => {
    if (streams.get(cam.id) === child) streams.delete(cam.id);
    log(`${cam.id}: video stream ended (${code})`);
  });
  streams.set(cam.id, child);
  log(`${cam.id}: video stream started from the beginning${loop.length ? '' : ' (plays once)'}`);
}

async function stopStream(cam) {
  const child = streams.get(cam.id);
  if (!child) return;
  streams.delete(cam.id);
  const exited = new Promise((r) => child.once('exit', r));
  child.kill();
  await Promise.race([exited, sleep(5000)]);
}

async function edge(cam, enabled) {
  const end = Date.now() + EDGE_RETRY_MS;
  let last;
  while (Date.now() < end) {
    try {
      const res = await fetch(`http://127.0.0.1:${cam.edgePort}/control/detection`, {
        method: 'POST', headers: { 'X-Demo-Secret': SECRET, 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled }), signal: AbortSignal.timeout(3000),
      });
      if (res.ok) return;
      last = `HTTP ${res.status}`;
      if (res.status < 500) break;
    } catch (e) {
      last = e.message;
    }
    await sleep(1000);
  }
  throw new Error(`${cam.id}: edge control failed (${last})`);
}

async function runStart() {
  for (const cam of cfg.cameras) await stopStream(cam);
  for (const cam of cfg.cameras) startStream(cam);
  await sleep(STREAM_WARMUP_MS);
  await Promise.all(cfg.cameras.map((cam) => edge(cam, true)));
  log('run started');
}

async function runStop() {
  const errors = [];
  await Promise.all(cfg.cameras.map((cam) => edge(cam, false).catch((e) => errors.push(e.message))));
  for (const cam of cfg.cameras) await stopStream(cam);
  log('run stopped');
  if (errors.length) throw new Error(errors.join('; '));
}

let chain = Promise.resolve();
const serial = (fn) => {
  const next = chain.then(fn, fn);
  chain = next.catch(() => undefined);
  return next;
};

function allowed(req) {
  const given = Buffer.from(String(req.headers['x-demo-secret'] ?? ''));
  const want = Buffer.from(SECRET);
  return given.length === want.length && timingSafeEqual(given, want);
}

const server = createServer(async (req, res) => {
  const reply = (code, body) => {
    res.writeHead(code, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify(body));
  };
  req.resume();
  if (!allowed(req)) return reply(403, { error: 'forbidden' });
  const cameras = cfg.cameras.map((c) => c.id);
  try {
    if (req.method === 'POST' && req.url === '/run/start') {
      await serial(runStart);
      return reply(200, { cameras });
    }
    if (req.method === 'POST' && req.url === '/run/stop') {
      await serial(runStop);
      return reply(200, { cameras });
    }
    if (req.method === 'GET' && req.url === '/status') return reply(200, { cameras, streams: [...streams.keys()] });
    return reply(404, { error: 'not found' });
  } catch (e) {
    log(`error: ${e.message}`);
    return reply(502, { error: e.message });
  }
});

server.listen(cfg.port, '127.0.0.1', () => {
  log(`demo control on http://127.0.0.1:${cfg.port} for ${cfg.cameras.map((c) => c.id).join(', ')}${cfg.autorun ? ' (autorun)' : ''}`);
  // -AutoRun: videos at once, as before the button existed (the edges start with detection on).
  if (cfg.autorun) for (const cam of cfg.cameras) startStream(cam);
});

const shutdown = () => {
  for (const child of streams.values()) child.kill();
  process.exit(0);
};
process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
