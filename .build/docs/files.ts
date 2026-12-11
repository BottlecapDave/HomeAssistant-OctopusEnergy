import * as fs from 'fs';
import * as path from 'path';

/**
 * Returns all markdown files within the directory (including sub directories), sorted by path.
 */
export function listMarkdownPages(dir: string): string[] {
  return (fs.readdirSync(dir, { recursive: true }) as string[])
    .filter(file => file.endsWith('.md'))
    .map(file => path.join(dir, file))
    .sort();
}

export function toPosix(value: string): string {
  return value.split(path.sep).join('/');
}
