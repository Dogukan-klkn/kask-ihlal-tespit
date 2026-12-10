import { CanActivate, ExecutionContext, HttpException, HttpStatus, Inject, Injectable } from '@nestjs/common';
import { AuditAction, AuditService } from '../audit/audit.service.js';
import { ENV, type Env } from '../config/env.js';

export interface RateDecision {
  allowed: boolean;
  /** True only for the first rejected attempt of a window (that one is audited). */
  firstRejection: boolean;
  retryAfterSeconds: number;
}

/**
 * Sliding-window counter per key (client IP). In memory: the backend runs as a single process
 * (PROJE.md 5.3); a restart clears the counters, which only makes the limit more lenient.
 */
export class SlidingWindowLimiter {
  private readonly hits = new Map<string, number[]>();
  private readonly rejected = new Map<string, number>(); // key -> window start of the audited rejection

  constructor(
    private readonly max: number,
    private readonly windowMs: number,
  ) {}

  hit(key: string, now = Date.now()): RateDecision {
    const since = now - this.windowMs;
    const recent = (this.hits.get(key) ?? []).filter((t) => t > since);
    if (recent.length >= this.max) {
      this.hits.set(key, recent);
      const windowStart = recent[0];
      const firstRejection = this.rejected.get(key) !== windowStart;
      this.rejected.set(key, windowStart);
      return { allowed: false, firstRejection, retryAfterSeconds: Math.max(1, Math.ceil((recent[0] + this.windowMs - now) / 1000)) };
    }
    recent.push(now);
    this.hits.set(key, recent);
    this.prune(since);
    return { allowed: true, firstRejection: false, retryAfterSeconds: 0 };
  }

  private prune(since: number): void {
    if (this.hits.size < 10_000) return; // keep memory bounded under many distinct IPs
    for (const [k, v] of this.hits) if (v[v.length - 1] <= since) this.hits.delete(k);
  }
}

/** /auth/login: LOGIN_RATE_LIMIT_MAX attempts per LOGIN_RATE_LIMIT_WINDOW_SECONDS and IP (decision 49). */
@Injectable()
export class LoginRateLimitGuard implements CanActivate {
  private readonly limiter: SlidingWindowLimiter;

  constructor(
    @Inject(ENV) env: Env,
    private readonly audit: AuditService,
  ) {
    this.limiter = new SlidingWindowLimiter(env.loginRateLimitMax, env.loginRateLimitWindowSeconds * 1000);
  }

  async canActivate(ctx: ExecutionContext): Promise<boolean> {
    const req = ctx.switchToHttp().getRequest();
    const ip: string = req.ip ?? 'unknown';
    const d = this.limiter.hit(ip);
    if (d.allowed) return true;
    if (d.firstRejection) {
      const email = typeof req.body?.email === 'string' ? req.body.email.trim().toLowerCase().slice(0, 254) : undefined;
      await this.audit.log({ action: AuditAction.LOGIN_RATE_LIMITED, actorType: 'USER', ip, details: email ? { email } : {} });
    }
    ctx.switchToHttp().getResponse().setHeader('Retry-After', String(d.retryAfterSeconds));
    throw new HttpException('too many login attempts, try again later', HttpStatus.TOO_MANY_REQUESTS);
  }
}
