import * as path from 'path';
import { parse } from 'yaml';

import { IBlueprint, renderBlueprint, renderBlueprintSection } from './blueprints';
import { toPosix } from './files';
import { BLUEPRINTS_DIR, DOCS_DIR, ROOT, SERVICES_FILE } from './paths';
import { hasParameters, IService, renderServiceFields, renderServiceIntro, renderServiceSection } from './services';

const MARKER_PATTERN = /<!--\s*(service|service-fields|blueprint):\s*([\w-]+)([\s\S]*?)-->/g;

/**
 * Expands the docs markers within pages, keeping track of which services/blueprints have been
 * referenced and any errors found along the way.
 */
export class MarkerExpander {
  readonly errors: string[] = [];
  private readonly referencedServices = new Set<string>();
  private readonly referencedServiceFields = new Set<string>();
  private readonly referencedBlueprints = new Set<string>();

  constructor(
    private readonly services: Record<string, IService>,
    private readonly blueprints: Record<string, IBlueprint>,
  ) {}

  expand(content: string, page: string): string {
    return content.replace(MARKER_PATTERN, (marker: string, kind: string, name: string, body: string) => {
      const location = `${toPosix(path.relative(DOCS_DIR, page))}: '${kind}: ${name}'`;
      const expanded = kind === 'blueprint'
        ? this.expandBlueprint(name, page, location)
        : kind === 'service'
          ? this.expandService(name, location)
          : this.expandServiceFields(name, body, location);

      return expanded ?? marker;
    });
  }

  private expandBlueprint(name: string, page: string, location: string): string | undefined {
    if (name in this.blueprints === false) {
      this.errors.push(`${location} references a blueprint that doesn't exist in ${toPosix(path.relative(ROOT, BLUEPRINTS_DIR))}`);
      return undefined;
    }

    this.referencedBlueprints.add(name);
    return renderBlueprint(name, this.blueprints[name], page);
  }

  private expandService(name: string, location: string): string | undefined {
    if (this.serviceExists(name, location) === false) {
      return undefined;
    }

    if (this.referencedServices.has(name)) {
      this.errors.push(`${location} is documented more than once`);
    }
    this.referencedServices.add(name);
    return renderServiceIntro(name, this.services[name]);
  }

  private expandServiceFields(name: string, body: string, location: string): string | undefined {
    if (this.serviceExists(name, location) === false) {
      return undefined;
    }

    const options = body.trim() !== '' ? parse(body) : {};
    if (options == null || typeof options !== 'object' || Array.isArray(options)) {
      this.errors.push(`${location} has options that aren't valid yaml key/values`);
      return undefined;
    }

    this.referencedServiceFields.add(name);
    return renderServiceFields(this.services[name], options.target);
  }

  private serviceExists(name: string, location: string): boolean {
    if (name in this.services) {
      return true;
    }

    this.errors.push(`${location} references a service that doesn't exist in ${toPosix(path.relative(ROOT, SERVICES_FILE))}`);
    return false;
  }

  unreferencedServices(): string[] {
    return Object.keys(this.services).filter(name => this.referencedServices.has(name) === false);
  }

  unreferencedBlueprints(): string[] {
    return Object.keys(this.blueprints).filter(name => this.referencedBlueprints.has(name) === false);
  }

  /**
   * Renders an "Other" section containing all services that haven't been referenced, or an empty string if there are none.
   */
  unreferencedServicesSection(): string {
    const missing = this.unreferencedServices();
    if (missing.length === 0) {
      return '';
    }

    return ['## Other', '', ...missing.flatMap(name => renderServiceSection(name, this.services[name]))].join('\n');
  }

  /**
   * Renders an "Other" section containing all blueprints that haven't been referenced, or an empty string if there are none.
   */
  unreferencedBlueprintsSection(page: string): string {
    const missing = this.unreferencedBlueprints();
    if (missing.length === 0) {
      return '';
    }

    return ['## Other', '', ...missing.flatMap(name => renderBlueprintSection(name, this.blueprints[name], page))].join('\n');
  }

  /**
   * Checks that each documented service has both its heading and parameters documented.
   */
  validate() {
    for (const name of [...this.referencedServices].filter(name => this.referencedServiceFields.has(name) === false).sort()) {
      if (hasParameters(this.services[name])) {
        this.errors.push(`service '${name}' is documented, but its parameters aren't. Add a '<!-- service-fields: ${name} -->' marker`);
      }
    }

    for (const name of [...this.referencedServiceFields].filter(name => this.referencedServices.has(name) === false).sort()) {
      this.errors.push(`service '${name}' has its parameters documented, but not its heading. Add a '<!-- service: ${name} -->' marker`);
    }
  }
}
