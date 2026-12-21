// Plate text rules (Turkish by default) shared by ingest, review and search (PROJE.md 7.5, 11.3).
// Plates are stored without spaces ('34ABC12'); the UI adds spaces for display.

// Letters are the official set without Q, W and X (decision 76).
export const PLATE_RE = /^(0[1-9]|[1-7][0-9]|80|81)([A-PR-VYZ]\d{4,5}|[A-PR-VYZ]{2}\d{3,4}|[A-PR-VYZ]{3}\d{2,3})$/;

// Indian standard series (decision 96), see edge/app/ocr/plate_format_in.py: state, 2-digit district,
// 1-3 series letters without I and O, 4-digit number ('TS17C3932'). The edge reads at most 2 series
// letters (decision 98); a reviewer may still type a plate with 3.
export const PLATE_RE_IN =
  /^(AN|AP|AR|AS|BR|CG|CH|DD|DL|DN|GA|GJ|HP|HR|JH|JK|KA|KL|LA|LD|MH|ML|MN|MP|MZ|NL|OD|OR|PB|PY|RJ|SK|TG|TN|TR|TS|UA|UK|UP|WB)(0[1-9]|[1-9]\d)([A-HJ-NP-Z]{1,3})(\d{4})$/;

/** Country whose plate rules a camera uses (cameras.plate_format). */
export type PlateFormat = 'TR' | 'IN';
export const PLATE_FORMATS: PlateFormat[] = ['TR', 'IN'];
export const PLATE_COUNTRY: Record<PlateFormat, string> = { TR: 'Turkish', IN: 'Indian' };

const TURKISH: Record<string, string> = { Ç: 'C', Ğ: 'G', İ: 'I', Ö: 'O', Ş: 'S', Ü: 'U', ç: 'C', ğ: 'G', ı: 'I', ö: 'O', ş: 'S', ü: 'U' };

/** Upper-case, map Turkish letters, drop spaces and every other non A-Z/0-9 character. */
export function normalizePlate(input: string): string {
  return input
    .replace(/[ÇĞİÖŞÜçğıöşü]/g, (c) => TURKISH[c])
    .toUpperCase()
    .replace(/[^A-Z0-9]/g, '');
}

export function isValidPlate(text: string, format: PlateFormat = 'TR'): boolean {
  return (format === 'IN' ? PLATE_RE_IN : PLATE_RE).test(text);
}
