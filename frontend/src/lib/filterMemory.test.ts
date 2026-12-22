import { clearAllFilters, clearFilterState, loadFilters, saveFilters } from './filterMemory';

beforeEach(() => sessionStorage.clear());
afterEach(() => vi.restoreAllMocks());

describe('filterMemory', () => {
  it('saves and loads the query string per page and user', () => {
    saveFilters('violations', 'u1', 'cameraId=CAM-01&page=2');
    expect(loadFilters('violations', 'u1')).toBe('cameraId=CAM-01&page=2');
    expect(loadFilters('violations', 'u2')).toBeNull(); // another user sees nothing
    expect(loadFilters('audit', 'u1')).toBeNull();
  });

  it('an empty query and clearFilterState remove the saved state', () => {
    saveFilters('violations', 'u1', 'order=asc');
    saveFilters('violations', 'u1', '');
    expect(loadFilters('violations', 'u1')).toBeNull();
    saveFilters('violations', 'u1', 'order=asc');
    clearFilterState('violations', 'u1');
    expect(loadFilters('violations', 'u1')).toBeNull();
  });

  it('clearAllFilters removes only the saved filters', () => {
    saveFilters('violations', 'u1', 'order=asc');
    saveFilters('violations', 'u2', 'page=3');
    sessionStorage.setItem('kask.accessToken', 't');
    clearAllFilters();
    expect(loadFilters('violations', 'u1')).toBeNull();
    expect(loadFilters('violations', 'u2')).toBeNull();
    expect(sessionStorage.getItem('kask.accessToken')).toBe('t');
  });

  it('never throws when storage fails', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('denied'); });
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('quota'); });
    vi.spyOn(Storage.prototype, 'removeItem').mockImplementation(() => { throw new Error('denied'); });
    expect(() => saveFilters('violations', 'u1', 'order=asc')).not.toThrow();
    expect(loadFilters('violations', 'u1')).toBeNull();
    expect(() => clearFilterState('violations', 'u1')).not.toThrow();
    expect(() => clearAllFilters()).not.toThrow();
  });
});
