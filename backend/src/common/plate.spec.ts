import { isValidPlate, normalizePlate } from './plate.js';

describe('plate normalisation (11.3)', () => {
  it.each([
    ['34 ABC 12', '34ABC12'],
    ['34-abc-12', '34ABC12'],
    [' 06 ab 1234 ', '06AB1234'],
    ['34 çğı 12', '34CGI12'],
    ['İŞÖÜ', 'ISOU'],
    ['', ''],
  ])('%s -> %s', (input, out) => {
    expect(normalizePlate(input)).toBe(out);
  });

  it('validates the Turkish format (7.5)', () => {
    for (const ok of ['34ABC12', '34ABC123', '06AB123', '06AB1234', '01A1234', '81A12345']) expect(isValidPlate(ok)).toBe(true);
    for (const bad of ['00ABC12', '82ABC12', '34ABCD12', '34A123', '34 ABC 12', '34abc12', '']) expect(isValidPlate(bad)).toBe(false);
  });

  it('accepts only the official letters, no Q, W or X (decision 76)', () => {
    for (const c of 'ABCDEFGHIJKLMNOPRSTUVYZ') expect(isValidPlate(`34${c}1234`)).toBe(true);
    for (const bad of ['34Q1234', '34AW123', '34XYZ12']) expect(isValidPlate(bad)).toBe(false);
  });
});
