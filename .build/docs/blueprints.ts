import * as fs from 'fs';
import * as path from 'path';
import { parse } from 'yaml';

import { toPosix } from './files';
import { asSentence, renderTable } from './markdown';
import { BLUEPRINTS_DIR } from './paths';

const BLUEPRINT_RAW_BASE_URL = 'https://github.com/BottlecapDave/HomeAssistant-OctopusEnergy/blob/main/_docs/blueprints/';
const BLUEPRINT_IMPORT_URL = 'https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=';
const BLUEPRINT_NAME_PREFIX = 'Octopus Energy - ';

export interface IBlueprintInput {
  name?: string;
  description?: string;
  default?: unknown;
  input?: Record<string, IBlueprintInput | null>;
}

export interface IBlueprint {
  name: string;
  description?: string;
  input?: Record<string, IBlueprintInput | null>;
}

/**
 * Loads all blueprints, keyed by their file name without the extension.
 */
export function loadBlueprints(): Record<string, IBlueprint> {
  const blueprints: Record<string, IBlueprint> = {};
  const files = fs.readdirSync(BLUEPRINTS_DIR).filter(file => file.endsWith('.yaml')).sort();
  for (const file of files) {
    // Blueprints use the custom !input tag, which we only need to read as a plain value
    const content = parse(fs.readFileSync(path.join(BLUEPRINTS_DIR, file), 'utf-8'), {
      customTags: [{ tag: '!input', resolve: (value: string) => value }],
    });
    blueprints[path.basename(file, '.yaml')] = content.blueprint;
  }
  return blueprints;
}

function flattenBlueprintInputs(inputs: IBlueprint['input']): [string, IBlueprintInput][] {
  const flattened: [string, IBlueprintInput][] = [];
  for (const [key, rawValue] of Object.entries(inputs ?? {})) {
    const value = rawValue ?? {};
    // Blueprint input sections contain their own inputs
    if (value.input != null && typeof value.input === 'object') {
      flattened.push(...flattenBlueprintInputs(value.input));
    } else {
      flattened.push([key, value]);
    }
  }
  return flattened;
}

function renderLinks(blueprintId: string, page: string): string {
  const fileName = `${blueprintId}.yaml`;
  const installUrl = BLUEPRINT_IMPORT_URL + encodeURIComponent(BLUEPRINT_RAW_BASE_URL + fileName);
  let sourcePath = toPosix(path.relative(path.dirname(page), path.join(BLUEPRINTS_DIR, fileName)));
  if (!sourcePath.startsWith('.')) {
    sourcePath = `./${sourcePath}`;
  }

  return `[Install blueprint](${installUrl}) | [Source](${sourcePath})`;
}

function renderInputs(blueprint: IBlueprint): string[] {
  const inputs = flattenBlueprintInputs(blueprint.input);
  if (inputs.length === 0) {
    return [];
  }

  const rows = inputs.map(([key, value]) => [
    value.name ?? key,
    'default' in value ? '`yes`' : '`no`',
    asSentence(value.description),
  ]);

  return [
    '',
    '??? info "Inputs"',
    '',
    ...renderTable(['Input', 'Optional', 'Description'], rows, '    '),
  ];
}

function renderDescription(blueprint: IBlueprint): string[] {
  const description = asSentence(blueprint.description);
  return description !== '' ? ['', description] : [];
}

/**
 * Renders the install/source links, description and inputs of a blueprint, with links relative to the page it's placed on.
 */
export function renderBlueprint(blueprintId: string, blueprint: IBlueprint, page: string): string {
  return [renderLinks(blueprintId, page), ...renderDescription(blueprint), ...renderInputs(blueprint)].join('\n');
}

function blueprintTitle(blueprint: IBlueprint): string {
  return blueprint.name.startsWith(BLUEPRINT_NAME_PREFIX)
    ? blueprint.name.substring(BLUEPRINT_NAME_PREFIX.length)
    : blueprint.name;
}

/**
 * Renders a full section for a blueprint that hasn't been placed within the docs.
 */
export function renderBlueprintSection(blueprintId: string, blueprint: IBlueprint, page: string): string[] {
  return [
    `### ${blueprintTitle(blueprint)}`,
    '',
    renderBlueprint(blueprintId, blueprint, page),
    '',
  ];
}
