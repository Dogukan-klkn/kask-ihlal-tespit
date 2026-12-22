// Live demo (decision 100): status from GET /demo/status and the demo:status socket event.

export interface DemoStatus {
  running: boolean;
  runId: number | null;
  startedAt: string | null;
  endsAt: string | null;
  remainingSeconds: number;
  runSeconds: number;
  cameras: string[];
  lastRunId: number | null;
  lastEndedAt: string | null;
}

/** The status with the local time it arrived: the countdown runs on this clock, not the server's. */
export interface DemoView extends DemoStatus {
  receivedAt: number;
}

export const withReceipt = (s: DemoStatus, now = Date.now()): DemoView => ({ ...s, receivedAt: now });

/** Whole seconds left, never below 0. */
export function secondsLeft(v: DemoView, now = Date.now()): number {
  if (!v.running) return 0;
  return Math.max(0, Math.ceil(v.remainingSeconds - (now - v.receivedAt) / 1000));
}

export function formatCountdown(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

export const RESTART_CONFIRM =
  'Demo çalışıyor. Yeniden başlatılırsa mevcut turun ihlalleri sıfırlanır ve videolar baştan başlar. Devam edilsin mi?';

/** The line under the status badge. */
export function demoMessage(v: DemoView, canStart: boolean, now = Date.now()): string {
  if (v.running) return secondsLeft(v, now) > 0 ? `Kalan süre ${formatCountdown(secondsLeft(v, now))}` : 'Demo durduruluyor…';
  if (v.lastRunId !== null) return canStart ? 'Demo bitti, yeniden başlatmak için düğmeye basın.' : 'Demo bitti.';
  return canStart ? 'Demo durdu. Başlatmak için düğmeye basın.' : 'Demo durdu.';
}
