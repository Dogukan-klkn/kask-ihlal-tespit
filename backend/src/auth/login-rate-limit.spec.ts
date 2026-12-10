import { SlidingWindowLimiter } from './login-rate-limit.js';

describe('SlidingWindowLimiter', () => {
  it('allows max attempts per window, then rejects with Retry-After', () => {
    const l = new SlidingWindowLimiter(3, 60_000);
    const t0 = 1_000_000;
    expect([0, 1, 2].map((i) => l.hit('ip', t0 + i * 1000).allowed)).toEqual([true, true, true]);
    const r = l.hit('ip', t0 + 10_000);
    expect(r).toEqual({ allowed: false, firstRejection: true, retryAfterSeconds: 50 });
    // Further rejections in the same window are not "first" (only one audit entry per window).
    expect(l.hit('ip', t0 + 20_000).firstRejection).toBe(false);
  });

  it('keys are independent (one IP does not lock out another)', () => {
    const l = new SlidingWindowLimiter(1, 60_000);
    expect(l.hit('a', 0).allowed).toBe(true);
    expect(l.hit('a', 1).allowed).toBe(false);
    expect(l.hit('b', 2).allowed).toBe(true);
  });

  it('frees attempts as they leave the window; rejected attempts do not extend the lockout', () => {
    const l = new SlidingWindowLimiter(2, 60_000);
    l.hit('ip', 0);
    l.hit('ip', 30_000);
    expect(l.hit('ip', 59_000).allowed).toBe(false);
    expect(l.hit('ip', 60_001).allowed).toBe(true); // the attempt at t=0 expired
    expect(l.hit('ip', 60_002).allowed).toBe(false);
    // A new window of rejections is audited again.
    expect(l.hit('ip', 60_003).firstRejection).toBe(false);
    expect(l.hit('ip', 90_001).allowed).toBe(true);
    expect(l.hit('ip', 90_002)).toMatchObject({ allowed: false, firstRejection: true });
  });
});
