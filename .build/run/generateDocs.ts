/**
 * Generates the parts of the docs that are driven from code, ready for zensical to build.
 *
 * The source docs in `_docs` are copied to an output directory (default `.docs_build`) and the
 * following markers are expanded in every markdown page:
 *
 *   <!-- service: <service_name> -->
 *       Replaced with the heading and description for the service defined in services.yaml.
 *
 *   <!-- service-fields: <service_name>
 *   target: Optional markdown describing what the target entity should be
 *   -->
 *       Replaced with a table of the service's target and fields, as defined in services.yaml.
 *
 *   <!-- blueprint: <blueprint_file_name_without_extension> -->
 *       Replaced with the install/source links, description and inputs of the blueprint in _docs/blueprints.
 *
 * Services and blueprints that aren't referenced by any marker are appended to the end of
 * services.md and blueprints.md respectively, so new ones are always documented. Markers that
 * reference services/blueprints that don't exist fail the build.
 *
 * A copy of mkdocs.yml pointing at the generated docs is written alongside them, so the docs can
 * be built with `zensical build -f .docs_build/mkdocs.yml`, which outputs the site to `.docs_build/site`.
 *
 * Usage: npm run docs-generate [-- output_dir]
 */

import * as fs from 'fs';
import * as path from 'path';

import { loadBlueprints } from '../docs/blueprints';
import { writeConfig } from '../docs/config';
import { listMarkdownPages } from '../docs/files';
import { MarkerExpander } from '../docs/markerExpander';
import { BLUEPRINTS_PAGE, DEFAULT_OUTPUT_DIR, DOCS_DIR, SERVICES_PAGE } from '../docs/paths';
import { loadServices } from '../docs/services';

function appendSection(page: string, section: string) {
  if (section !== '') {
    fs.appendFileSync(page, `\n\n${section}`, 'utf-8');
  }
}

/**
 * Generates the docs, returning any errors that were found.
 */
function generate(outputDir: string): string[] {
  const expander = new MarkerExpander(loadServices(), loadBlueprints());

  fs.rmSync(outputDir, { recursive: true, force: true });
  const generatedDocsDir = path.join(outputDir, 'docs');
  fs.cpSync(DOCS_DIR, generatedDocsDir, { recursive: true });

  for (const page of listMarkdownPages(DOCS_DIR)) {
    const content = fs.readFileSync(page, 'utf-8');
    const expanded = expander.expand(content, page);
    if (expanded !== content) {
      fs.writeFileSync(path.join(generatedDocsDir, path.relative(DOCS_DIR, page)), expanded, 'utf-8');
    }
  }

  expander.validate();
  if (expander.errors.length > 0) {
    return expander.errors;
  }

  appendSection(path.join(generatedDocsDir, SERVICES_PAGE), expander.unreferencedServicesSection());
  appendSection(path.join(generatedDocsDir, BLUEPRINTS_PAGE), expander.unreferencedBlueprintsSection(path.join(DOCS_DIR, BLUEPRINTS_PAGE)));

  for (const name of expander.unreferencedServices()) {
    console.warn(`warning: service '${name}' isn't referenced in the docs, so has been added to the 'Other' section of ${SERVICES_PAGE}`);
  }
  for (const name of expander.unreferencedBlueprints()) {
    console.warn(`warning: blueprint '${name}' isn't referenced in the docs, so has been added to the 'Other' section of ${BLUEPRINTS_PAGE}`);
  }

  writeConfig(outputDir);
  return [];
}

const output = path.resolve(process.argv[2] ?? DEFAULT_OUTPUT_DIR);
const errors = generate(output);
if (errors.length > 0) {
  console.error(`Failed to generate docs:\n${errors.map(error => `  - ${error}`).join('\n')}`);
  process.exit(1);
}
console.log(`Generated docs in ${output}`);
