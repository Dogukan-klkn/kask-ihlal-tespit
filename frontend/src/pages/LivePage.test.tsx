// Live strip categories (decision 101): pending by default, a decision moves the card to its tab
// with its status label, the chosen tab survives a remount, and each user has their own.
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import type { ViolationSummary } from '../lib/format';
import { LivePage } from './LivePage';

let recent: ViolationSummary[] = [];
let user = { id: 'u1', email: 'op@x', fullName: 'Op', role: 'OPERATOR' };
vi.mock('../socket/RealtimeProvider', () => ({ useRealtime: () => ({ connected: true, recent }) }));
vi.mock('../auth/AuthContext', () => ({ useUser: () => user }));
vi.mock('../components/DemoPanel', () => ({ DemoPanel: () => null }));
vi.mock('../hooks/queries', () => ({
  useLiveCameras: () => ({ isPending: false, error: null, data: [{ id: 'CAM-01', name: 'Kavsak', location: null, streamUrl: null, status: 'ONLINE', lastSeenAt: null }] }),
}));

const v = (id: string, reviewStatus: string, extra: Partial<ViolationSummary> = {}): ViolationSummary => ({
  id, cameraId: 'CAM-01', occurredAt: '2026-12-22T10:00:00Z', plateText: null, plateStatus: 'UNREADABLE',
  riderCount: 1, violatorCount: 1, reviewStatus, thumbnailUrl: null, ...extra,
});

const page = () => render(<MemoryRouter><LivePage /></MemoryRouter>);
const cards = () => document.querySelectorAll('.strip-item').length;

beforeEach(() => {
  sessionStorage.clear();
  user = { id: 'u1', email: 'op@x', fullName: 'Op', role: 'OPERATOR' };
  recent = [
    v('p1', 'PENDING'),
    v('c1', 'CONFIRMED', { plateText: '34 AB 123', plateStatus: 'READ', confirmedPlate: '34 AB 123' }),
    v('u1v', 'PLATE_UNIDENTIFIED'),
    v('r1', 'REJECTED'),
    v('r2', 'REJECTED'),
  ];
});

describe('LivePage strip categories', () => {
  it('shows only pending violations by default, with counts on every tab', () => {
    page();
    expect(screen.getByRole('tab', { name: /Bekleyen/ }).getAttribute('aria-selected')).toBe('true');
    expect(screen.getByRole('tab', { name: /Reddedilen/ }).textContent).toContain('2');
    expect(cards()).toBe(1);
    expect(screen.getByText('Manuel inceleme gerekli')).toBeTruthy();
  });

  it('lists decided violations under their tab with the status label and the confirmed plate', () => {
    page();
    fireEvent.click(screen.getByRole('tab', { name: /Onaylanan/ }));
    expect(cards()).toBe(1);
    expect(screen.getByText('Onaylandı')).toBeTruthy();
    expect(screen.getByText('34 AB 123')).toBeTruthy();
    expect(screen.queryByText('Manuel inceleme gerekli')).toBeNull();
    fireEvent.click(screen.getByRole('tab', { name: /Plaka tespit edilemedi/ }));
    expect(cards()).toBe(1);
    fireEvent.click(screen.getByRole('tab', { name: /Reddedilen/ }));
    expect(cards()).toBe(2);
    expect(screen.getAllByText('Reddedildi')).toHaveLength(2);
  });

  it('says so when a tab is empty', () => {
    recent = [v('c1', 'CONFIRMED')];
    page();
    expect(cards()).toBe(0);
    expect(screen.getByText('"Bekleyen" durumunda ihlal yok.')).toBeTruthy();
  });

  it('keeps the chosen tab after leaving the page, per user', () => {
    const first = page();
    fireEvent.click(screen.getByRole('tab', { name: /Reddedilen/ }));
    first.unmount();
    const again = page();
    expect(screen.getByRole('tab', { name: /Reddedilen/ }).getAttribute('aria-selected')).toBe('true');
    again.unmount();
    user = { id: 'u2', email: 'ad@x', fullName: 'Ad', role: 'ADMIN' };
    page();
    expect(screen.getByRole('tab', { name: /Bekleyen/ }).getAttribute('aria-selected')).toBe('true');
  });
});
