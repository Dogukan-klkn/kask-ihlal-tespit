import { describe, expect, it } from 'vitest';
import type { ViolationSummary } from './format';
import { applyUpdate, countByCategory, isStripCategory, stripCategory } from './liveStrip';

const v = (id: string, reviewStatus = 'PENDING'): ViolationSummary => ({
  id, cameraId: 'CAM-01', occurredAt: '2026-12-22T10:00:00Z', plateText: '34 AB 123', plateStatus: 'READ',
  riderCount: 1, violatorCount: 1, reviewStatus, thumbnailUrl: null,
});

describe('liveStrip', () => {
  it('maps review statuses to categories', () => {
    expect(stripCategory('PENDING')).toBe('PENDING');
    expect(stripCategory('NONE')).toBe('PENDING');
    expect(stripCategory('CONFIRMED')).toBe('CONFIRMED');
    expect(stripCategory('PLATE_UNIDENTIFIED')).toBe('PLATE_UNIDENTIFIED');
    expect(stripCategory('REJECTED')).toBe('REJECTED');
    expect(stripCategory('???')).toBe('PENDING');
  });

  it('counts per category', () => {
    expect(countByCategory([v('a'), v('b', 'NONE'), v('c', 'CONFIRMED'), v('d', 'REJECTED')])).toEqual({
      PENDING: 2, CONFIRMED: 1, PLATE_UNIDENTIFIED: 0, REJECTED: 1,
    });
  });

  it('updates the status and the confirmed plate in place, keeping the order', () => {
    const out = applyUpdate([v('a'), v('b')], { id: 'a', reviewStatus: 'CONFIRMED', plateText: '34 AB 123', confirmedPlate: '34 AB 124', deleted: false });
    expect(out.map((x) => x.id)).toEqual(['a', 'b']);
    expect(out[0]).toMatchObject({ reviewStatus: 'CONFIRMED', confirmedPlate: '34 AB 124' });
    expect(out[1].reviewStatus).toBe('PENDING');
  });

  it('removes deleted violations and ignores unknown ids', () => {
    const list = [v('a'), v('b')];
    expect(applyUpdate(list, { id: 'a', deleted: true }).map((x) => x.id)).toEqual(['b']);
    expect(applyUpdate(list, { id: 'zz', reviewStatus: 'CONFIRMED' })).toBe(list);
  });

  it('accepts only known category ids', () => {
    expect(isStripCategory('REJECTED')).toBe(true);
    expect(isStripCategory('x')).toBe(false);
    expect(isStripCategory(null)).toBe(false);
  });
});
