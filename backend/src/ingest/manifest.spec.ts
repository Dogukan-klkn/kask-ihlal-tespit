import { samplePackage } from '../../test/fixtures.js';
import { ManifestError, parseManifest } from './manifest.js';

const base = () => samplePackage().manifest;
const parse = (patch: Record<string, unknown>) => () => parseManifest({ ...base(), ...patch });

describe('parseManifest', () => {
  it('accepts the 8.3 example shape and normalises ids and plate text', () => {
    const m = base();
    const out = parseManifest({ ...m, event_id: m.event_id.toUpperCase(), plate: { ...m.plate, text: '34 abc 123' } });
    expect(out.event_id).toBe(m.event_id);
    expect(out.occurred_at.toISOString()).toBe('2026-11-25T11:32:07.412Z');
    expect(out.plate).toMatchObject({ status: 'READ', text: '34ABC123', consensus_conf: 0.88 });
    expect(out.plate.reads[2]).toEqual({ text: '', conf: 0.1, frame_index: 9 });
    expect(out.heads[0].position).toBe('driver');
    expect(out.files).toHaveLength(4);
  });

  it('keeps UNREADABLE / NO_PLATE plates empty (the system never guesses a plate)', () => {
    const out = parseManifest({ ...base(), plate: { status: 'UNREADABLE', text: null, consensus_conf: 0.41, reads: [] } });
    expect(out.plate.text).toBeNull();
    expect(parse({ plate: { status: 'NO_PLATE', text: '34ABC123', reads: [] } })).toThrow(/must be null/);
  });

  it.each<[string, Record<string, unknown>, RegExp]>([
    ['non-object', { heads: 'x' }, /heads must be an array/],
    ['event_id not a UUID', { event_id: 'evt-1' }, /UUID/],
    ['timestamp without offset', { occurred_at: '2026-11-25T14:32:07' }, /ISO 8601/],
    ['impossible date', { occurred_at: '2026-13-45T14:32:07Z' }, /ISO 8601/],
    ['violators > riders', { rider_count: 1, violator_count: 2 }, /exceed/],
    ['unknown head label', { heads: [{ label: 'hat', conf: 0.5, bbox: [0, 0, 1, 1] }] }, /label/],
    ['short bbox', { heads: [{ label: 'helmet', conf: 0.5, bbox: [0, 0, 1] }] }, /4 integers/],
    ['conf above 1', { heads: [{ label: 'helmet', conf: 1.5, bbox: [0, 0, 1, 1] }] }, /conf/],
    ['bad plate status', { plate: { status: 'MAYBE', text: null, reads: [] } }, /plate.status/],
    ['invalid READ plate', { plate: { status: 'READ', text: 'ABC', reads: [] } }, /not a valid Turkish plate/],
    ['bad hash', { files: [{ name: 'original.jpg', sha256: 'abc' }] }, /64 hex/],
    ['lower-case type', { violation_type: 'helmet' }, /upper case/],
  ])('rejects %s', (_name, patch, msg) => {
    expect(parse(patch)).toThrow(ManifestError);
    expect(parse(patch)).toThrow(msg);
  });

  it('rejects a non-object manifest', () => {
    expect(() => parseManifest([])).toThrow(/manifest must be an object/);
    expect(() => parseManifest(null)).toThrow(ManifestError);
  });
});

describe('parseManifest plate format (decision 96)', () => {
  const plate = { status: 'READ', text: 'TS17C3932', consensus_conf: 1, reads: [] };
  it('checks a READ plate against the country of the camera', () => {
    expect(parseManifest({ ...base(), plate }, 'IN').plate.text).toBe('TS17C3932');
    expect(() => parseManifest({ ...base(), plate })).toThrow(/not a valid Turkish plate/);
    expect(() => parseManifest(base(), 'IN')).toThrow(/not a valid Indian plate/);
  });
});
