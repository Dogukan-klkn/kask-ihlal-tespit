// The last filter survives a trip to another page; "Filtreleri temizle" and sign-out reset it;
// a query string in the address wins; one user's filter never reaches another user.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { Link, MemoryRouter, Route, Routes, useLocation } from 'react-router';
import { AuthProvider, useAuth } from '../auth/AuthContext';
import { ViolationsPage } from './ViolationsPage';

const calls: Array<Record<string, unknown>> = [];
let nextUser = { id: 'u1', email: 'op@x', fullName: 'Op', role: 'OPERATOR' };
vi.mock('../api/client', () => ({
  tokenStore: {
    get: () => sessionStorage.getItem('kask.accessToken'),
    set: (t: string) => sessionStorage.setItem('kask.accessToken', t),
    clear: () => sessionStorage.removeItem('kask.accessToken'),
  },
  api: async (path: string, opts?: { query?: Record<string, unknown> }) => {
    if (path === '/auth/login') return { accessToken: 'tok', user: nextUser };
    if (path === '/cameras/live') return [{ id: 'CAM-01', name: 'Kavsak' }, { id: 'CAM-02', name: 'Cadde' }];
    if (path === '/violations') {
      calls.push(opts?.query ?? {});
      return { total: 0, page: Number(opts?.query?.page ?? 1), pageSize: 20, items: [] };
    }
    throw new Error(`unexpected ${path}`);
  },
}));

function Shell() {
  const { user, login, logout } = useAuth();
  const loc = useLocation();
  return (
    <>
      <span data-testid="search">{loc.search}</span>
      <Link to="/violations">menu-violations</Link>
      <Link to="/stats">menu-stats</Link>
      <Link to="/violations?cameraId=CAM-02">link-cam02</Link>
      <button onClick={logout}>logout</button>
      <button onClick={() => void login('e', 'p')}>login</button>
      {user ? (
        <Routes>
          <Route path="/violations" element={<ViolationsPage />} />
          <Route path="/stats" element={<p>stats-page</p>} />
        </Routes>
      ) : (
        <p>login-page</p>
      )}
    </>
  );
}

function renderApp(start = '/violations') {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[start]}>
        <AuthProvider>
          <Shell />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const search = () => screen.getByTestId('search').textContent;
const lastCall = () => calls[calls.length - 1];
const cameraSelect = () => screen.getAllByRole('combobox')[0] as HTMLSelectElement;

async function signIn(user = nextUser) {
  nextUser = user;
  fireEvent.click(screen.getByText('login'));
  await screen.findByText('İhlaller', { selector: 'h2' }).catch(() => undefined);
}

beforeEach(() => {
  sessionStorage.clear();
  calls.length = 0;
  nextUser = { id: 'u1', email: 'op@x', fullName: 'Op', role: 'OPERATOR' };
});

describe('ViolationsPage filter memory', () => {
  it('keeps the filter after another page and resets it with "Filtreleri temizle"', async () => {
    renderApp();
    await signIn();
    await screen.findByRole('option', { name: 'CAM-01 · Kavsak' });
    fireEvent.change(cameraSelect(), { target: { value: 'CAM-01' } });
    fireEvent.change(screen.getAllByRole('combobox')[3], { target: { value: 'asc' } });
    await waitFor(() => expect(lastCall()).toMatchObject({ cameraId: 'CAM-01', order: 'asc' }));

    fireEvent.click(screen.getByText('menu-stats'));
    await screen.findByText('stats-page');
    fireEvent.click(screen.getByText('menu-violations'));
    await waitFor(() => expect(search()).toBe('?cameraId=CAM-01&order=asc'));
    expect(cameraSelect().value).toBe('CAM-01');
    expect(lastCall()).toMatchObject({ cameraId: 'CAM-01', order: 'asc' });
    // no unfiltered request was made on the way back
    expect(calls.filter((c) => !c.cameraId).length).toBe(1); // only the very first load

    fireEvent.click(screen.getByText('Filtreleri temizle'));
    await waitFor(() => expect(search()).toBe(''));
    await waitFor(() => expect(lastCall().cameraId).toBeFalsy());
    expect(cameraSelect().value).toBe('');
    expect((screen.getByText('Filtreleri temizle') as HTMLButtonElement).disabled).toBe(true);

    fireEvent.click(screen.getByText('menu-stats'));
    await screen.findByText('stats-page');
    fireEvent.click(screen.getByText('menu-violations'));
    await screen.findByText('İhlaller', { selector: 'h2' });
    expect(search()).toBe('');
    expect(lastCall().cameraId).toBeFalsy();
  });

  it('keeps page and order too', async () => {
    renderApp('/violations?reviewStatus=PENDING&order=asc&page=3');
    await signIn();
    await waitFor(() => expect(lastCall()).toMatchObject({ reviewStatus: 'PENDING', order: 'asc', page: 3 }));
    fireEvent.click(screen.getByText('menu-stats'));
    fireEvent.click(screen.getByText('menu-violations'));
    await waitFor(() => expect(search()).toBe('?reviewStatus=PENDING&order=asc&page=3'));
  });

  it('a query string in the address wins over the saved filter', async () => {
    renderApp();
    await signIn();
    await screen.findByRole('option', { name: 'CAM-01 · Kavsak' });
    fireEvent.change(cameraSelect(), { target: { value: 'CAM-01' } });
    await waitFor(() => expect(search()).toBe('?cameraId=CAM-01'));
    fireEvent.click(screen.getByText('menu-stats'));
    await screen.findByText('stats-page');
    fireEvent.click(screen.getByText('link-cam02'));
    await waitFor(() => expect(search()).toBe('?cameraId=CAM-02'));
    await waitFor(() => expect(lastCall()).toMatchObject({ cameraId: 'CAM-02' }));
    expect(cameraSelect().value).toBe('CAM-02');
    // and it becomes the remembered filter
    fireEvent.click(screen.getByText('menu-stats'));
    await screen.findByText('stats-page');
    fireEvent.click(screen.getByText('menu-violations'));
    await waitFor(() => expect(search()).toBe('?cameraId=CAM-02'));
  });

  it('sign-out forgets the filter; another user never gets it', async () => {
    renderApp();
    await signIn();
    await screen.findByRole('option', { name: 'CAM-01 · Kavsak' });
    fireEvent.change(cameraSelect(), { target: { value: 'CAM-02' } });
    await waitFor(() => expect(search()).toBe('?cameraId=CAM-02'));
    fireEvent.click(screen.getByText('menu-stats'));
    await screen.findByText('stats-page');

    fireEvent.click(screen.getByText('logout'));
    await screen.findByText('login-page');
    await signIn({ id: 'u1', email: 'op@x', fullName: 'Op', role: 'OPERATOR' });
    fireEvent.click(screen.getByText('menu-violations'));
    await screen.findByText('İhlaller', { selector: 'h2' });
    await waitFor(() => expect(lastCall().cameraId).toBeFalsy());
    expect(search()).toBe('');
  });

  it('a different user signing in without sign-out does not see the filter', async () => {
    renderApp();
    await signIn();
    await screen.findByRole('option', { name: 'CAM-01 · Kavsak' });
    fireEvent.change(cameraSelect(), { target: { value: 'CAM-02' } });
    await waitFor(() => expect(search()).toBe('?cameraId=CAM-02'));
    fireEvent.click(screen.getByText('menu-stats'));
    await screen.findByText('stats-page');
    // the token expired / another person signs in on the same tab
    sessionStorage.setItem('kask.filters.violations.u1', 'cameraId=CAM-02');
    await signIn({ id: 'u2', email: 'ad@x', fullName: 'Ad', role: 'ADMIN' });
    fireEvent.click(screen.getByText('menu-violations'));
    await screen.findByText('İhlaller', { selector: 'h2' });
    await waitFor(() => expect(lastCall().cameraId).toBeFalsy());
    expect(search()).toBe('');
  });
});
