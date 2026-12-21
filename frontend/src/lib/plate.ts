// Plate rules (Turkish by default), identical to backend/src/common/plate.ts (PROJE.md 7.5, 11.3).
// Stored without spaces ('34ABC12'); shown with spaces between groups ('34 ABC 12').

// Letters are the official set without Q, W and X (decision 76).
export const PLATE_RE = /^(0[1-9]|[1-7][0-9]|80|81)([A-PR-VYZ]\d{4,5}|[A-PR-VYZ]{2}\d{3,4}|[A-PR-VYZ]{3}\d{2,3})$/;

// Indian standard series (decision 96), see edge/app/ocr/plate_format_in.py: state, 2-digit district,
// 1-3 series letters without I and O, 4-digit number ('TS17C3932'). The edge reads at most 2 series
// letters (decision 98); a reviewer may still type a plate with 3.
export const PLATE_RE_IN =
  /^(AN|AP|AR|AS|BR|CG|CH|DD|DL|DN|GA|GJ|HP|HR|JH|JK|KA|KL|LA|LD|MH|ML|MN|MP|MZ|NL|OD|OR|PB|PY|RJ|SK|TG|TN|TR|TS|UA|UK|UP|WB)(0[1-9]|[1-9]\d)([A-HJ-NP-Z]{1,3})(\d{4})$/;

/** Country whose plate rules a camera uses (cameras.plate_format). */
export type PlateFormat = 'TR' | 'IN';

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

/** '34ABC12' -> '34 ABC 12', 'TS17C3932' -> 'TS 17 C 3932' (the formats never overlap). Text that is not a valid plate is returned unchanged. */
export function formatPlate(text: string | null | undefined): string {
  if (!text) return '';
  const india = PLATE_RE_IN.exec(text);
  if (india) return india.slice(1).join(' ');
  const m = /^(\d{2})([A-Z]{1,3})(\d{2,5})$/.exec(text);
  return m && isValidPlate(text) ? `${m[1]} ${m[2]} ${m[3]}` : text;
}
