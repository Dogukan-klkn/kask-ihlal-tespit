import { lazy, Suspense } from 'react';
import { Navigate, Route, Routes } from 'react-router';
import { useUser } from './auth/AuthContext';
import { Layout, RequireAuth } from './components/Layout';
import { homeFor } from './lib/access';
import { AuditLogPage } from './pages/AuditLogPage';
import { CamerasPage } from './pages/CamerasPage';
import { LivePage } from './pages/LivePage';
import { LoginPage } from './pages/LoginPage';
import { PlateSearchPage } from './pages/PlateSearchPage';
import { UsersPage } from './pages/UsersPage';
import { ViolationDetailPage } from './pages/ViolationDetailPage';
import { ViolationsPage } from './pages/ViolationsPage';

// Charts (Recharts) are the largest dependency; load them only on the statistics page.
const StatsPage = lazy(() => import('./pages/StatsPage').then((m) => ({ default: m.StatsPage })));

function Home() {
  return <Navigate to={homeFor(useUser().role)} replace />;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        <Route index element={<Home />} />
        <Route path="live" element={<LivePage />} />
        <Route path="violations" element={<ViolationsPage />} />
        <Route path="violations/:id" element={<ViolationDetailPage />} />
        <Route path="search" element={<PlateSearchPage />} />
        <Route path="stats" element={<Suspense fallback={<div className="muted">Yükleniyor…</div>}><StatsPage /></Suspense>} />
        <Route path="cameras" element={<CamerasPage />} />
        <Route path="users" element={<UsersPage />} />
        <Route path="audit" element={<AuditLogPage />} />
        <Route path="*" element={<Home />} />
      </Route>
    </Routes>
  );
}
