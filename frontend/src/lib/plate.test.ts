import { formatPlate, isValidPlate, normalizePlate } from './plate';

describe('normalizePlate', () => {
  it.each([
    ['34 abc 12', '34ABC12'],
    ['34-ABC-123', '34ABC123'],
    [' 06 xy 4321 ', '06XY4321'],
    ['34 çğü 12', '34CGU12'],
    ['35 iş 123', '35IS123'],
    ['', ''],
  ])('%j -> %j', (input, expected) => expect(normalizePlate(input)).toBe(expected));
});

describe('isValidPlate', () => {
  it.each(['34A1234', '34A12345', '34AB123', '34AB1234', '34ABC12', '34ABC123', '01A1234', '81ABC12'])('accepts %s', (p) =>
    expect(isValidPlate(p)).toBe(true),
  );
  it.each(['00A1234', '82A1234', '34ABCD12', '34A123', '34AB12', '34ABC1', 'ABC1234', '34 ABC 12', '34Q1234', '34AW123', '34XYZ12'])('rejects %s', (p) =>
    expect(isValidPlate(p)).toBe(false),
  );
});

describe('formatPlate (11.3)', () => {
  it.each([
    ['34ABC12', '34 ABC 12'],
    ['34A1234', '34 A 1234'],
    ['06YZ4321', '06 YZ 4321'],
    ['34ABC123', '34 ABC 123'],
  ])('%s -> %s', (input, expected) => expect(formatPlate(input)).toBe(expected));

  it('leaves invalid or empty text alone', () => {
    expect(formatPlate('XYZ')).toBe('XYZ');
    expect(formatPlate(null)).toBe('');
    expect(formatPlate('')).toBe('');
  });
});

describe('Indian plates (decision 96)', () => {
  it.each(['TS17C3932', 'TS15EG8120', 'AP13N0386', 'KA01ABC1234'])('accepts %s only with format IN', (p) => {
    expect(isValidPlate(p, 'IN')).toBe(true);
    expect(isValidPlate(p)).toBe(false);
  });
  it.each(['34ABC12', 'XX17C3932', 'TS00C3932', 'TS17I3932', 'TS17O3932', 'TS17C393', 'TS173932', 'TS17ABCD3932', 'TS 17 C 3932', ''])('rejects %j', (p) =>
    expect(isValidPlate(p, 'IN')).toBe(false),
  );
  it('shows the groups', () => {
    expect(formatPlate('TS17C3932')).toBe('TS 17 C 3932');
    expect(formatPlate('TS15EG8120')).toBe('TS 15 EG 8120');
  });
});
