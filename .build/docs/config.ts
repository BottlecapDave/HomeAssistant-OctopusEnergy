import * as fs from 'fs';
import * as path from 'path';
import { parseDocument } from 'yaml';

import { MKDOCS_FILE } from './paths';

/**
 * Writes a copy of mkdocs.yml to the output directory, pointing at the generated docs.
 */
export function writeConfig(outputDir: string) {
  // Edit the document rather than re-serialising the parsed object, so comments and custom tags are preserved
  const config = parseDocument(fs.readFileSync(MKDOCS_FILE, 'utf-8'));
  config.set('docs_dir', 'docs');
  config.set('site_dir', 'site');
  fs.writeFileSync(path.join(outputDir, 'mkdocs.yml'), config.toString(), 'utf-8');
}
