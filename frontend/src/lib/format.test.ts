import { formatPercent, needsManualReview, plateLabel, toastText, type ViolationSummary } from './format';

const v: ViolationSummary = {
  id: '1', cameraId: 'CAM-01', occurredAt: '2026-11-25T11:32:07Z', plateText: '34ABC12', plateStatus: 'READ',
  riderCount: 2, violatorCount: 1, reviewStatus: 'NONE', thumbnailUrl: null,
};

describe('toast and labels (11.2)', () => {
  it('matches the 11.2 example', () => {
    expect(toastText(v)).toBe('CAM-01 · 2 kişi, 1 kasksız · 34 ABC 12');
  });

  it('names unread plates instead of showing a guess', () => {
    expect(plateLabel({ plateText: null, plateStatus: 'UNREADABLE' })).toBe('Okunamadı');
    expect(plateLabel({ plateText: null, plateStatus: 'NO_PLATE' })).toBe('Plaka yok');
    expect(toastText({ ...v, plateText: null, plateStatus: 'NO_PLATE' })).toBe('CAM-01 · 2 kişi, 1 kasksız · Plaka yok');
  });

  it('flags UNREADABLE and NO_PLATE for manual review', () => {
    expect(needsManualReview({ plateStatus: 'READ' })).toBe(false);
    expect(needsManualReview({ plateStatus: 'UNREADABLE' })).toBe(true);
    expect(needsManualReview({ plateStatus: 'NO_PLATE' })).toBe(true);
  });

  it('formats ratios as percentages', () => {
    expect(formatPercent(0.1234)).toBe('%12.3');
    expect(formatPercent(null)).toBe('—');
  });
});
