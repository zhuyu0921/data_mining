import type { SqlResult } from '../../api/types';

export const PAGE_SIZE = 25;

export function csvEscape(value: unknown): string {
  let text = value == null ? '' : String(value);
  if (/^[\s\u0000-\u001f]*[=+@\-]/.test(text)) text = `'${text}`;
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

export function resultToCsv(result: SqlResult): string {
  return [result.columns, ...result.rows].map((row) => row.map(csvEscape).join(',')).join('\n');
}

export function numericColumns(result: SqlResult): number[] {
  return result.columns.map((_, index) => result.rows.length > 0 && result.rows.every((row) => typeof row[index] === 'number') ? index : -1).filter((index) => index >= 0);
}
