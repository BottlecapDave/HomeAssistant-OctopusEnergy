import * as fs from 'fs';
import { parse } from 'yaml';

import { asSentence, renderTable } from './markdown';
import { SERVICES_FILE } from './paths';

const DOMAIN = 'octopus_energy';

export interface IServiceField {
  name?: string;
  description?: string;
  required?: boolean;
  default?: unknown;
  selector?: Record<string, Record<string, any> | null>;
}

export interface IService {
  name?: string;
  description?: string;
  target?: { entity?: { domain?: string | string[] } } | null;
  fields?: Record<string, IServiceField | null>;
}

export function loadServices(): Record<string, IService> {
  return parse(fs.readFileSync(SERVICES_FILE, 'utf-8')) ?? {};
}

export function hasParameters(service: IService): boolean {
  return service.target != null || Object.keys(service.fields ?? {}).length > 0;
}

/**
 * Returns the type of a field and any constraints imposed by its selector.
 */
export function describeSelector(selector: IServiceField['selector']): [string, string] {
  if (selector == null || Object.keys(selector).length === 0) {
    return ['', ''];
  }

  const [selectorType, rawOptions] = Object.entries(selector)[0];
  const options = rawOptions ?? {};
  const constraints = selectorType === 'number'
    ? describeNumberSelector(options)
    : selectorType === 'select'
      ? describeSelectSelector(options)
      : [];

  return [selectorType, constraints.length > 0 ? `${constraints.join('. ')}.` : ''];
}

function describeNumberSelector(options: Record<string, any>): string[] {
  const constraints: string[] = [];
  const hasMin = 'min' in options;
  const hasMax = 'max' in options;
  if (hasMin && hasMax) {
    constraints.push(`Must be between ${options.min} and ${options.max}`);
  } else if (hasMin) {
    constraints.push(`Must be at least ${options.min}`);
  } else if (hasMax) {
    constraints.push(`Must be at most ${options.max}`);
  }

  const step = options.step;
  if (step != null && step !== 'any' && step !== 1) {
    if (constraints.length > 0) {
      constraints[constraints.length - 1] += `, in steps of ${step}`;
    } else {
      constraints.push(`Must be in steps of ${step}`);
    }
  }

  if ('unit_of_measurement' in options) {
    constraints.push(`Measured in ${options.unit_of_measurement}`);
  }

  return constraints;
}

function describeSelectSelector(options: Record<string, any>): string[] {
  const values = (options.options ?? []).map((option: any) => typeof option === 'object' && option !== null ? option.value : option);
  return [`One of ${values.map((value: unknown) => `\`${value}\``).join(', ')}`];
}

const DOCS_LINK_PATTERN = /\s*For more information,? please see https:\/\/bottlecapdave\.github\.io\/HomeAssistant-OctopusEnergy\/\S*/gi;

export function renderServiceHeading(serviceName: string): string {
  return `### ${DOMAIN}.${serviceName}`;
}

/**
 * Renders the description of the service as defined in services.yaml. Links back to the docs are removed,
 * as they're only useful within HA.
 */
export function renderServiceDescription(service: IService): string {
  return asSentence((service.description ?? '').replace(DOCS_LINK_PATTERN, ''));
}

/**
 * Renders the heading of the service followed by its description, as defined in services.yaml.
 */
export function renderServiceIntro(serviceName: string, service: IService): string {
  const description = renderServiceDescription(service);
  return description !== '' ? `${renderServiceHeading(serviceName)}\n\n${description}` : renderServiceHeading(serviceName);
}

function defaultTargetDescription(service: IService): string {
  const domain = service.target?.entity?.domain ?? [];
  const domains = typeof domain === 'string' ? [domain] : domain;
  return 'The entities to target' + (domains.length > 0 ? ` (must be ${domains.map(d => `\`${d}\``).join(' or ')} entities)` : '');
}

export function renderServiceFields(service: IService, targetDescription: string | undefined): string {
  const rows: string[][] = [];

  if (service.target != null) {
    rows.push(['`target.entity_id`', '`entity`', '`no`', asSentence(targetDescription ?? defaultTargetDescription(service))]);
  }

  for (const [fieldName, rawField] of Object.entries(service.fields ?? {})) {
    const field = rawField ?? {};
    const [selectorType, constraints] = describeSelector(field.selector);
    let description = [asSentence(field.description), constraints].filter(part => part !== '').join(' ');
    if ('default' in field) {
      description += ` Defaults to \`${field.default}\`.`;
    }
    rows.push([
      `\`data.${fieldName}\``,
      selectorType !== '' ? `\`${selectorType}\`` : '',
      field.required ? '`no`' : '`yes`',
      description,
    ]);
  }

  if (rows.length === 0) {
    return 'This service has no parameters.';
  }

  return renderTable(['Attribute', 'Type', 'Optional', 'Description'], rows).join('\n');
}

/**
 * Renders a full section for a service that hasn't been placed within the docs.
 */
export function renderServiceSection(serviceName: string, service: IService): string[] {
  return [
    renderServiceIntro(serviceName, service),
    '',
    renderServiceFields(service, undefined),
    '',
  ];
}
