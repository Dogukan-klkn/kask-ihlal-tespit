import { apiUrl, initApi, toQuery } from './client';
import { readConfig } from './config';

describe('readConfig (18.5)', () => {
  it('requires both URLs and trims trailing slashes', () => {
    expect(readConfig({ VITE_API_URL: 'http://h:3000/api/v1/', VITE_WS_URL: 'http://h:3000' })).toEqual({ apiUrl: 'http://h:3000/api/v1', wsUrl: 'http://h:3000' });
    expect(() => readConfig({ VITE_API_URL: '', VITE_WS_URL: undefined })).toThrow(/VITE_API_URL, VITE_WS_URL/);
  });
});

describe('apiUrl', () => {
  beforeAll(() => initApi({ apiUrl: 'http://h:3000/api/v1', wsUrl: 'http://h:3000' }, () => {}));

  it('joins relative paths to the API base', () => {
    expect(apiUrl('/violations')).toBe('http://h:3000/api/v1/violations');
    expect(apiUrl('stats/summary')).toBe('http://h:3000/api/v1/stats/summary');
  });

  it('accepts server-provided /api/v1 paths (evidence URLs) without doubling the prefix', () => {
    expect(apiUrl('/api/v1/evidence/abc')).toBe('http://h:3000/api/v1/evidence/abc');
  });
});

describe('toQuery', () => {
  it('drops empty filters', () => {
    expect(toQuery({ page: 1, cameraId: '', plate: undefined, plateStatus: 'READ', x: null })).toBe('?page=1&plateStatus=READ');
    expect(toQuery({})).toBe('');
  });
});
