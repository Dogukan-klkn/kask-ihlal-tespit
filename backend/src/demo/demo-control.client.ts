// HTTP client of the demo control service (scripts/demo_control.mjs, decision 100). The backend
// never starts or stops host processes itself; it only asks this 127.0.0.1 service, with the
// shared secret, to restart the demo videos and switch edge detection.
import { Inject, Injectable } from '@nestjs/common';
import { ENV, type Env } from '../config/env.js';

export const SECRET_HEADER = 'X-Demo-Secret';
const TIMEOUT_MS = 15000;

export class DemoControlError extends Error {}

export interface ControlResult {
  cameras: string[];
}

@Injectable()
export class DemoControlClient {
  constructor(@Inject(ENV) private readonly env: Env) {}

  /** Videos from the beginning, detection on; resolves with the cameras the service runs. */
  start(): Promise<ControlResult> {
    return this.call('/run/start');
  }

  /** Detection off, videos stopped. */
  stop(): Promise<ControlResult> {
    return this.call('/run/stop');
  }

  private async call(path: string): Promise<ControlResult> {
    const demo = this.env.demo;
    if (!demo) throw new DemoControlError('DEMO_MODE is off');
    let res: Response;
    try {
      res = await fetch(`${demo.controlUrl}${path}`, {
        method: 'POST',
        headers: { [SECRET_HEADER]: demo.controlSecret, 'Content-Type': 'application/json' },
        body: '{}',
        signal: AbortSignal.timeout(TIMEOUT_MS),
      });
    } catch (e) {
      throw new DemoControlError(`demo control service not reachable: ${(e as Error).message}`);
    }
    const body = (await res.json().catch(() => ({}))) as { cameras?: unknown; error?: string };
    if (!res.ok) throw new DemoControlError(`demo control service: HTTP ${res.status} ${body.error ?? ''}`.trim());
    const cameras = Array.isArray(body.cameras) ? body.cameras.filter((c): c is string => typeof c === 'string') : [];
    if (!cameras.length) throw new DemoControlError('demo control service returned no cameras');
    return { cameras };
  }
}
