/**
 * Adds a "Contributors" footer to each built docs page.
 *
 * Zensical doesn't support the mkdocs git-authors plugin yet, so this replicates it as a
 * post-build step. Contributors are taken from `git blame` of each page's source file
 * (i.e. people with lines still present in the page) and grouped by email, matching the plugin's behaviour.
 *
 * Usage: npm run docs-contributors [-- docs_dir site_dir]
 */

import { execFileSync } from 'child_process';
import * as fs from 'fs';
import * as path from 'path';

import { listMarkdownPages } from '../docs/files';

const CONTRIBUTORS_ICON =
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M12 5.5A3.5 3.5 0 0 1 15.5 9a3.5 3.5 0 0 1-3.5 ' +
  '3.5A3.5 3.5 0 0 1 8.5 9 3.5 3.5 0 0 1 12 5.5M5 8c.56 0 1.08.15 1.53.42-.15 1.43.27 2.85 1.13 3.96C7.16 13.34 6.16 14 ' +
  '5 14a3 3 0 0 1-3-3 3 3 0 0 1 3-3m14 0a3 3 0 0 1 3 3 3 3 0 0 1-3 3c-1.16 0-2.16-.66-2.66-1.62a5.54 5.54 0 0 0 ' +
  '1.13-3.96c.45-.27.97-.42 1.53-.42M5.5 18.25c0-2.07 2.91-3.75 6.5-3.75s6.5 1.68 6.5 3.75V20h-13zM0 ' +
  '20v-1.5c0-1.39 1.89-2.56 4.45-2.9-.59.68-.95 1.62-.95 2.65V20zm24 0h-3.5v-1.75c0-1.03-.36-1.97-.95-2.65 2.56.34 ' +
  '4.45 1.51 4.45 2.9z"/></svg>';

const UNCOMMITTED_AUTHOR = 'Not Committed Yet';

interface IAuthor {
  email: string;
  name: string;
}

/** Number of lines owned by each author, keyed by `authorKey`. Map preserves insertion order. */
type BlamedLines = Map<string, { author: IAuthor, lines: number }>;

function git(...args: string[]): string {
  return execFileSync('git', args, { encoding: 'utf-8', maxBuffer: 256 * 1024 * 1024 });
}

function authorKey(author: IAuthor): string {
  return `${author.email}\n${author.name}`;
}

function addLines(blamed: BlamedLines, author: IAuthor, lines: number) {
  const key = authorKey(author);
  const existing = blamed.get(key);
  if (existing != null) {
    existing.lines += lines;
  } else {
    blamed.set(key, { author, lines });
  }
}

/**
 * Counts the lines in the file attributed to each (email, name) pair.
 */
function getBlamedLines(source: string): BlamedLines {
  const blamed: BlamedLines = new Map();
  let name: string | undefined;
  for (const line of git('blame', '--line-porcelain', '--', source).split('\n')) {
    if (line.startsWith('author ')) {
      name = line.substring('author '.length).trim();
    } else if (line.startsWith('author-mail ') && name && name !== UNCOMMITTED_AUTHOR) {
      const email = line.substring('author-mail '.length).trim().replace(/^<+|>+$/g, '').toLowerCase();
      addLines(blamed, { email, name }, 1);
    }
  }
  return blamed;
}

/**
 * People can commit under several names with the same email (like the git-authors plugin, group by email).
 * Use the name that owns the most lines across all docs, so each person is named consistently on every page.
 */
function getDisplayNames(blamed: Map<string, BlamedLines>): Map<string, string> {
  const totals: BlamedLines = new Map();
  for (const lines of blamed.values()) {
    for (const { author, lines: count } of lines.values()) {
      addLines(totals, author, count);
    }
  }

  // Sort is stable, so ties keep the order they were first seen in
  const displayNames = new Map<string, string>();
  for (const { author } of [...totals.values()].sort((a, b) => b.lines - a.lines)) {
    if (displayNames.has(author.email) === false) {
      displayNames.set(author.email, author.name);
    }
  }
  return displayNames;
}

function getBuiltPage(source: string, docsDir: string, siteDir: string): string {
  const relative = path.relative(docsDir, source).replace(/\.md$/, '');
  const name = path.basename(relative);
  if (name === 'index' || name === 'README') {
    return path.join(siteDir, path.dirname(relative), 'index.html');
  }
  return path.join(siteDir, relative, 'index.html');
}

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#x27;');
}

function buildFooter(contributors: string[]): string {
  const names = escapeHtml(contributors.join(', '));
  return '<aside class="md-source-file">' +
    '<span class="md-source-file__fact">' +
    `<span class="md-icon" title="Contributors">${CONTRIBUTORS_ICON}</span>` +
    `<nav>${names}</nav>` +
    '</span>' +
    '</aside>';
}

function main(): number {
  const docsDir = process.argv[2] ?? '_docs';
  const siteDir = process.argv[3] ?? 'site';

  // A shallow clone would attribute every line to the oldest fetched commit, giving wrong names
  if (git('rev-parse', '--is-shallow-repository').trim() === 'true') {
    console.error('Repository is a shallow clone; fetch full history (e.g. fetch-depth: 0) to add contributors');
    return 1;
  }

  const pages = new Map<string, string>();
  for (const source of listMarkdownPages(docsDir)) {
    const page = getBuiltPage(source, docsDir, siteDir);
    if (fs.existsSync(page) && fs.statSync(page).isFile()) {
      pages.set(source, page);
    }
  }

  const blamed = new Map<string, BlamedLines>();
  for (const source of pages.keys()) {
    blamed.set(source, getBlamedLines(source));
  }
  const displayNames = getDisplayNames(blamed);

  let updated = 0;
  for (const [source, page] of pages) {
    const emails = new Set([...blamed.get(source)!.values()].map(({ author }) => author.email));
    const contributors = [...new Set([...emails].map(email => displayNames.get(email)!))].sort();
    if (contributors.length === 0) {
      continue;
    }

    const content = fs.readFileSync(page, 'utf-8');
    const articleEnd = content.lastIndexOf('</article>');
    if (content.includes('title="Contributors"') || articleEnd === -1) {
      continue;
    }

    fs.writeFileSync(page, `${content.substring(0, articleEnd)}${buildFooter(contributors)}${content.substring(articleEnd)}`, 'utf-8');
    updated += 1;
  }

  console.log(`Added contributors to ${updated} page(s)`);
  return 0;
}

process.exit(main());
