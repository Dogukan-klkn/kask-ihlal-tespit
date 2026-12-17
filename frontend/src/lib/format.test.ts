import { formatPercent, needsManualReview, plateLabel, plateView, toastText, type ViolationSummary } from './format';

const v: ViolationSummary = {
  id: '1', cameraId: 'CAM-01', occurredAt: '2026-11-25T11:32:07Z', plateText: '34ABC12', plateStatus: 'READ',
  riderCount: 2, violatorCount: 1, reviewStatus: 'PENDING', thumbnailUrl: null,
};

describe('toast and labels (11.2, decision 81)', () => {
  it('shows an unconfirmed plate as the OCR suggestion', () => {
    expect(toastText(v)).toBe('CAM-01 · 2 kişi, 1 kasksız · OCR önerisi: 34 ABC 12');
    expect(plateView(v)).toEqual({ kind: 'suggestion', text: '34 ABC 12' });
  });

  it('shows the confirmed plate without the suggestion label', () => {
    const c = { ...v, reviewStatus: 'CONFIRMED', confirmedPlate: '34ABC13' };
    expect(plateView(c)).toEqual({ kind: 'confirmed', text: '34 ABC 13' });
    expect(toastText(c)).toBe('CAM-01 · 2 kişi, 1 kasksız · 34 ABC 13');
  });

  it('names unread plates instead of showing a guess', () => {
    expect(plateLabel({ plateText: null, plateStatus: 'UNREADABLE' })).toBe('Okunamadı');
    expect(plateLabel({ plateText: null, plateStatus: 'NO_PLATE', confirmedPlate: null })).toBe('Plaka yok');
    expect(plateLabel({ plateText: '34ABC12', plateStatus: 'UNREADABLE' })).toBe('Okunamadı');
    expect(toastText({ ...v, plateText: null, plateStatus: 'NO_PLATE' })).toBe('CAM-01 · 2 kişi, 1 kasksız · Plaka yok');
  });

  it('every unreviewed violation needs manual review (decision 74)', () => {
    expect(needsManualReview({ reviewStatus: 'PENDING' })).toBe(true);
    expect(needsManualReview({ reviewStatus: 'CONFIRMED' })).toBe(false);
    expect(needsManualReview({ reviewStatus: 'PLATE_UNIDENTIFIED' })).toBe(false);
    expect(needsManualReview({ reviewStatus: 'REJECTED' })).toBe(false);
  });

  it('formats ratios as percentages', () => {
    expect(formatPercent(0.1234)).toBe('%12.3');
    expect(formatPercent(null)).toBe('—');
  });
});
