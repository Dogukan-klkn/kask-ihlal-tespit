import { demoMessage, formatCountdown, secondsLeft, withReceipt, type DemoStatus } from './demo';

const base: DemoStatus = {
  running: true, runId: 3, startedAt: '2026-12-22T10:00:00Z', endsAt: '2026-12-22T10:01:00Z', remainingSeconds: 60,
  runSeconds: 60, cameras: ['CAM-01'], lastRunId: 2, lastEndedAt: '2026-12-22T09:58:00Z',
};

describe('demo status', () => {
  it('counts down on the local clock from the moment the status arrived', () => {
    const v = withReceipt(base, 1_000_000);
    expect(secondsLeft(v, 1_000_000)).toBe(60);
    expect(secondsLeft(v, 1_000_000 + 59_100)).toBe(1);
    expect(secondsLeft(v, 1_000_000 + 75_000)).toBe(0);
    expect(secondsLeft({ ...v, running: false }, 1_000_000)).toBe(0);
  });

  it('formats the countdown', () => {
    expect(formatCountdown(60)).toBe('1:00');
    expect(formatCountdown(9)).toBe('0:09');
  });

  it('shows the required texts', () => {
    const t = 1_000_000;
    expect(demoMessage(withReceipt(base, t), true, t)).toBe('Kalan süre 1:00');
    expect(demoMessage(withReceipt(base, t), true, t + 61_000)).toBe('Demo durduruluyor…');
    const ended = withReceipt({ ...base, running: false, runId: null, remainingSeconds: 0 }, t);
    expect(demoMessage(ended, true, t)).toBe('Demo bitti, yeniden başlatmak için düğmeye basın.');
    expect(demoMessage(ended, false, t)).toBe('Demo bitti.');
    const never = { ...ended, lastRunId: null };
    expect(demoMessage(never, true, t)).toBe('Demo durdu. Başlatmak için düğmeye basın.');
  });
});
