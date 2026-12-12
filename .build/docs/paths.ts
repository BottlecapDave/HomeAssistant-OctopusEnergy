import * as path from 'path';

export const ROOT = path.resolve(__dirname, '..', '..');
export const DOCS_DIR = path.join(ROOT, '_docs');
export const BLUEPRINTS_DIR = path.join(DOCS_DIR, 'blueprints');
export const SERVICES_FILE = path.join(ROOT, 'custom_components', 'octopus_energy', 'services.yaml');
export const MKDOCS_FILE = path.join(ROOT, 'mkdocs.yml');
export const DEFAULT_OUTPUT_DIR = path.join(ROOT, '.docs_build');

export const SERVICES_PAGE = 'services.md';
export const BLUEPRINTS_PAGE = 'blueprints.md';
