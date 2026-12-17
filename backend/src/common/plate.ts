// Turkish plate text rules shared by ingest, review and search (PROJE.md 7.5, 11.3).
// Plates are stored without spaces ('34ABC12'); the UI adds spaces for display.

// Letters are the official set without Q, W and X (decision 76).
export const PLATE_RE = /^(0[1-9]|[1-7][0-9]|80|81)([A-PR-VYZ]\d{4,5}|[A-PR-VYZ]{2}\d{3,4}|[A-PR-VYZ]{3}\d{2,3})$/;

const TURKISH: Record<string, string> = { Ç: 'C', Ğ: 'G', İ: 'I', Ö: 'O', Ş: 'S', Ü: 'U', ç: 'C', ğ: 'G', ı: 'I', ö: 'O', ş: 'S', ü: 'U' };

/** Upper-case, map Turkish letters, drop spaces and every other non A-Z/0-9 character. */
export function normalizePlate(input: string): string {
  return input
    .replace(/[ÇĞİÖŞÜçğıöşü]/g, (c) => TURKISH[c])
    .toUpperCase()
    .replace(/[^A-Z0-9]/g, '');
}

export function isValidPlate(text: string): boolean {
  return PLATE_RE.test(text);
}
