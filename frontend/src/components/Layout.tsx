import { NavLink, Navigate, Outlet, useLocation } from 'react-router';
import { useAuth, useUser } from '../auth/AuthContext';
import { allowed, homeFor, navFor } from '../lib/access';
import { useRealtime } from '../socket/RealtimeProvider';

const ROLE_LABEL = { ADMIN: 'Admin', OPERATOR: 'Operatör', AUDITOR: 'Denetçi' } as const;

export function Layout() {
  const user = useUser();
  const { logout } = useAuth();
  const { connected } = useRealtime();
  const { pathname } = useLocation();
  // Route guard: a page outside the role's menu sends the user to their home page.
  if (!allowed(user.role, pathname)) return <Navigate to={homeFor(user.role)} replace />;
  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">Kask İhlali<br />Kanıt Yönetimi</div>
        <nav>
          {navFor(user.role).map((n) => (
            <NavLink key={n.path} to={n.path}>{n.label}</NavLink>
          ))}
        </nav>
        <div className="sidebar-foot">
          {user.role !== 'AUDITOR' && (
            <div className={`live-dot ${connected ? 'on' : ''}`}>{connected ? 'Canlı bağlantı' : 'Bağlantı yok'}</div>
          )}
          <div className="who">
            {user.fullName}
            <span className="muted"> · {ROLE_LABEL[user.role]}</span>
          </div>
          <button onClick={logout}>Çıkış</button>
        </div>
      </aside>
      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}

export function RequireAuth({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const { pathname } = useLocation();
  if (loading) return <div className="center muted">Yükleniyor…</div>;
  if (!user) return <Navigate to="/login" replace state={{ from: pathname }} />;
  return <>{children}</>;
}
