import { allowed, can, homeFor, navFor } from './access';

describe('role-based menu (9.2, 11.1)', () => {
  it('Auditor sees only statistics and the audit log', () => {
    expect(navFor('AUDITOR').map((n) => n.path)).toEqual(['/stats', '/audit']);
    expect(homeFor('AUDITOR')).toBe('/stats');
    expect(allowed('AUDITOR', '/violations/abc')).toBe(false);
  });

  it('Operator has no management pages and no audit log', () => {
    expect(navFor('OPERATOR').map((n) => n.path)).toEqual(['/live', '/violations', '/search', '/stats']);
    expect(allowed('OPERATOR', '/violations/123')).toBe(true);
    expect(allowed('OPERATOR', '/users')).toBe(false);
  });

  it('Admin sees every page', () => {
    expect(navFor('ADMIN')).toHaveLength(7);
    expect(homeFor('ADMIN')).toBe('/live');
  });

  it('unknown paths are not allowed', () => {
    expect(allowed('ADMIN', '/nowhere')).toBe(false);
  });
});

describe('actions', () => {
  it('Admin and Operator review violations; Auditor only reads (decision 80)', () => {
    expect(can.review('ADMIN')).toBe(true);
    expect(can.review('OPERATOR')).toBe(true);
    expect(can.review('AUDITOR')).toBe(false);
    expect(can.remove('OPERATOR')).toBe(false);
  });
});
