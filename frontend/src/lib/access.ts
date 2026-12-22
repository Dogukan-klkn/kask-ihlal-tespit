// Role-based navigation (PROJE.md 9.2, 11.1). The backend enforces the same rules; this only
// decides what is shown.

export type Role = 'ADMIN' | 'OPERATOR' | 'AUDITOR';

export interface NavItem {
  path: string;
  label: string;
  roles: Role[];
}

export const NAV: NavItem[] = [
  { path: '/live', label: 'Canlı Monitör', roles: ['ADMIN', 'OPERATOR'] },
  { path: '/violations', label: 'İhlaller', roles: ['ADMIN', 'OPERATOR'] },
  { path: '/search', label: 'Plaka Arama', roles: ['ADMIN', 'OPERATOR'] },
  { path: '/stats', label: 'İstatistikler', roles: ['ADMIN', 'OPERATOR', 'AUDITOR'] },
  { path: '/cameras', label: 'Kameralar', roles: ['ADMIN'] },
  { path: '/users', label: 'Kullanıcılar', roles: ['ADMIN'] },
  { path: '/audit', label: 'Audit Log', roles: ['ADMIN', 'AUDITOR'] },
];

export const can = {
  watchLive: (r: Role) => r === 'ADMIN' || r === 'OPERATOR',
  startDemo: (r: Role) => r === 'ADMIN', // decision 100
  review: (r: Role) => r === 'ADMIN' || r === 'OPERATOR', // decision 80
  remove: (r: Role) => r === 'ADMIN',
  verifyHash: (r: Role) => r === 'ADMIN' || r === 'AUDITOR',
};

export function navFor(role: Role): NavItem[] {
  return NAV.filter((n) => n.roles.includes(role));
}

/** First page after login: live monitor for those who may watch, statistics otherwise. */
export function homeFor(role: Role): string {
  return navFor(role)[0].path;
}

export function allowed(role: Role, path: string): boolean {
  const item = NAV.find((n) => path === n.path || path.startsWith(`${n.path}/`));
  return item ? item.roles.includes(role) : false;
}
