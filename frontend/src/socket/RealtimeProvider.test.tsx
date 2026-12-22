// 11.2: violation:new shows a toast without reloading; Auditors never open a socket.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen } from '@testing-library/react';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router';
import { ToastProvider } from '../components/Toasts';
import { RealtimeProvider } from './RealtimeProvider';

type Handler = (payload: unknown) => void;
const handlers = new Map<string, Handler>();
const ioMock = vi.fn(() => ({ on: (ev: string, h: Handler) => handlers.set(ev, h), close: vi.fn() }));
vi.mock('socket.io-client', () => ({ io: (...args: unknown[]) => (ioMock as (...a: unknown[]) => unknown)(...args) }));

let role = 'OPERATOR';
vi.mock('../auth/AuthContext', () => ({ useAuth: () => ({ user: { id: 'u', email: 'e', fullName: 'F', role } }) }));

function wrap(children: ReactNode) {
  return (
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <ToastProvider>
          <RealtimeProvider wsUrl="http://h:3000">{children}</RealtimeProvider>
        </ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  handlers.clear();
  ioMock.mockClear();
});

describe('RealtimeProvider', () => {
  it('shows a toast with the 11.2 text and the manual review badge', () => {
    role = 'OPERATOR';
    render(wrap(<div>page</div>));
    expect(ioMock).toHaveBeenCalledTimes(1);
    act(() =>
      handlers.get('violation:new')!({
        id: 'v1', cameraId: 'CAM-01', occurredAt: '2026-11-25T11:32:07Z', plateText: null, plateStatus: 'UNREADABLE',
        riderCount: 2, violatorCount: 1, reviewStatus: 'PENDING', thumbnailUrl: null,
      }),
    );
    expect(screen.getByText('CAM-01 · 2 kişi, 1 kasksız · Okunamadı')).toBeTruthy();
    expect(screen.getByText('Manuel inceleme gerekli')).toBeTruthy();
    expect(screen.getByText('page')).toBeTruthy(); // same page, no reload
  });

  it('shows a read plate as the OCR suggestion, still waiting for review (decisions 74, 81)', () => {
    role = 'ADMIN';
    render(wrap(null));
    act(() =>
      handlers.get('violation:new')!({
        id: 'v2', cameraId: 'CAM-02', occurredAt: '2026-11-25T11:32:07Z', plateText: '34ABC12', plateStatus: 'READ',
        riderCount: 1, violatorCount: 1, reviewStatus: 'PENDING', thumbnailUrl: null,
      }),
    );
    expect(screen.getByText('CAM-02 · 1 kişi, 1 kasksız · OCR önerisi: 34 ABC 12')).toBeTruthy();
    expect(screen.getByText('Manuel inceleme gerekli')).toBeTruthy();
  });

  it('does not connect for Auditors', () => {
    role = 'AUDITOR';
    render(wrap(null));
    expect(ioMock).not.toHaveBeenCalled();
  });
});

describe('RealtimeProvider demo events (decision 100)', () => {
  it('demo:status fills the status cache and demo:reset empties the live strip', async () => {
    role = 'OPERATOR';
    const qc = new QueryClient();
    const { useRealtime } = await import('./RealtimeProvider');
    function Strip() {
      return <p>strip:{useRealtime().recent.length}</p>;
    }
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <ToastProvider>
            <RealtimeProvider wsUrl="http://h:3000"><Strip /></RealtimeProvider>
          </ToastProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    act(() =>
      handlers.get('violation:new')!({
        id: 'v9', cameraId: 'CAM-01', occurredAt: '2026-12-22T10:00:00Z', plateText: null, plateStatus: 'UNREADABLE',
        riderCount: 1, violatorCount: 1, reviewStatus: 'PENDING', thumbnailUrl: null,
      }),
    );
    expect(screen.getByText('strip:1')).toBeTruthy();
    act(() => handlers.get('demo:status')!({ running: true, runId: 2, remainingSeconds: 60 }));
    expect(qc.getQueryData<{ runId: number }>(['demo', 'status'])?.runId).toBe(2);
    const spy = vi.spyOn(qc, 'invalidateQueries');
    act(() => handlers.get('demo:reset')!({ runIds: [1], violations: 3 }));
    expect(screen.getByText('strip:0')).toBeTruthy();
    expect(spy).toHaveBeenCalledWith({ queryKey: ['violations'] });
  });
});

describe('RealtimeProvider live strip updates (decision 101)', () => {
  it('violation:updated changes the card in place and a deletion removes it', async () => {
    role = 'OPERATOR';
    const qc = new QueryClient();
    const { useRealtime } = await import('./RealtimeProvider');
    function Strip() {
      return <p>{useRealtime().recent.map((v) => `${v.id}:${v.reviewStatus}:${v.confirmedPlate ?? '-'}`).join(',') || 'empty'}</p>;
    }
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <ToastProvider>
            <RealtimeProvider wsUrl="http://h:3000"><Strip /></RealtimeProvider>
          </ToastProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    const base = { cameraId: 'CAM-01', occurredAt: '2026-12-22T10:00:00Z', plateText: '34 AB 123', plateStatus: 'READ', riderCount: 1, violatorCount: 1, reviewStatus: 'PENDING', thumbnailUrl: null };
    act(() => handlers.get('violation:new')!({ id: 'a', ...base }));
    act(() => handlers.get('violation:new')!({ id: 'b', ...base }));
    act(() => handlers.get('violation:updated')!({ id: 'a', reviewStatus: 'CONFIRMED', plateText: '34 AB 123', confirmedPlate: '34 AB 123', deleted: false }));
    expect(screen.getByText('b:PENDING:-,a:CONFIRMED:34 AB 123')).toBeTruthy();
    act(() => handlers.get('violation:updated')!({ id: 'b', deleted: true }));
    expect(screen.getByText('a:CONFIRMED:34 AB 123')).toBeTruthy();
  });
});
