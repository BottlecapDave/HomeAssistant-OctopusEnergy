export function collapseWhitespace(value: string): string {
  return value.split(/\s+/).filter(part => part !== '').join(' ');
}

/**
 * Formats a value so it can be safely placed within a markdown table cell.
 */
export function escapeCell(value: unknown): string {
  return collapseWhitespace(String(value)).replace(/\|/g, '\\|');
}

/**
 * Collapses whitespace and makes sure the value ends with punctuation.
 */
export function asSentence(value: string | undefined | null): string {
  const sentence = collapseWhitespace(value ?? '');
  return sentence !== '' && !/[.!?]$/.test(sentence) ? `${sentence}.` : sentence;
}

export function renderTable(headers: string[], rows: string[][], indent = ''): string[] {
  return [
    `${indent}| ${headers.join(' | ')} |`,
    `${indent}| ${headers.map(header => '-'.repeat(header.length)).join(' | ')} |`,
    ...rows.map(row => `${indent}| ${row.map(escapeCell).join(' | ')} |`),
  ];
}
