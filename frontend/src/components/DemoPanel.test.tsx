// Decision 100: the button only for Admin, hidden when DEMO_MODE is off, in-app confirmation
// (never window.confirm) when pressed during a run, countdown and status texts.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { ApiError } from '../api/client';
import type { DemoStatus } from '../lib/demo';
import { DemoPanel } from './DemoPanel';

let role = 'ADMIN';
vi.mock('../auth/AuthContext', () => ({ useUser: () => ({ id: 'u', email: 'e', fullName: 'F', role }) }));

const stopped: DemoStatus = {
  running: false, runId: null, startedAt: null, endsAt: null, remainingSeconds: 0, runSeconds: 60, cameras: [],
  lastRunId: null, lastEndedAt: null,
};
const running: DemoStatus = { ...stopped, running: true, runId: 4, remainingSeconds: 60, cameras: ['CAM-01'] };
let status: DemoStatus | 'off' = stopped;
const posts: string[] = [];
vi.mock('../api/client', async (orig) => {
  const real = await orig<typeof import('../api/client')>();
  return {
    ...real,
    api: async (path: string, opts?: { method?: string }) => {
      if (path === '/demo/status') {
        if (status === 'off') throw new real.ApiError(404, 'Not Found');
        return status;
      }
      if (path === '/demo/start' && opts?.method === 'POST') {
        posts.push(path);
        status = { ...running, runId: (posts.length + 4) };
        return status;
      }
      throw new Error(path);
    },
  };
});

const renderPanel = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <DemoPanel />
    </QueryClientProvider>,
  );

beforeEach(() => {
  role = 'ADMIN';
  status = stopped;
  posts.length = 0;
});

describe('DemoPanel', () => {
  it('is not shown when the backend has no demo routes (DEMO_MODE off)', async () => {
    status = 'off';
    const { container } = renderPanel();
    await new Promise((r) => setTimeout(r, 50));
    expect(container.innerHTML).toBe('');
    expect(ApiError).toBeTruthy();
  });

  it('Admin starts a stopped demo at once and sees the countdown', async () => {
    renderPanel();
    expect(await screen.findByText('Durdu')).toBeTruthy();
    expect(screen.getByText('Demo durdu. Başlatmak için düğmeye basın.')).toBeTruthy();
    fireEvent.click(screen.getByText('Canlı demoyu başlat'));
    expect(await screen.findByText('Çalışıyor')).toBeTruthy();
    expect(screen.getByText('Kalan süre 1:00')).toBeTruthy();
    expect(posts).toEqual(['/demo/start']);
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('pressing during a run asks in an in-app dialog; cancel keeps the run, confirm restarts', async () => {
    status = running;
    const confirmSpy = vi.spyOn(window, 'confirm');
    const alertSpy = vi.spyOn(window, 'alert');
    renderPanel();
    fireEvent.click(await screen.findByText('Canlı demoyu başlat'));
    const dialog = screen.getByRole('dialog');
    expect(dialog.textContent).toContain(
      'Demo çalışıyor. Yeniden başlatılırsa mevcut turun ihlalleri sıfırlanır ve videolar baştan başlar. Devam edilsin mi?',
    );
    fireEvent.click(screen.getByText('Vazgeç'));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(posts).toEqual([]);
    fireEvent.click(screen.getByText('Canlı demoyu başlat'));
    fireEvent.click(screen.getByText('Yeniden başlat'));
    await waitFor(() => expect(posts).toEqual(['/demo/start']));
    expect(await screen.findByText('Tur 5', { exact: false })).toBeTruthy();
    expect(confirmSpy).not.toHaveBeenCalled();
    expect(alertSpy).not.toHaveBeenCalled();
  });

  it('after a run: the required text', async () => {
    status = { ...stopped, lastRunId: 3, lastEndedAt: '2026-12-22T10:01:00Z' };
    renderPanel();
    expect(await screen.findByText('Demo bitti, yeniden başlatmak için düğmeye basın.')).toBeTruthy();
  });

  it('Operator sees the status but no button', async () => {
    role = 'OPERATOR';
    status = running;
    renderPanel();
    expect(await screen.findByText('Çalışıyor')).toBeTruthy();
    expect(screen.queryByText('Canlı demoyu başlat')).toBeNull();
  });
});
