import initialize, { calculation_version, full_convert_exact_json, full_snapshot, NativeRegistry, snapshot } from './uuce_wasm.js';

export { initialize, full_snapshot as fullSnapshot };

export function convertExact(request) {
  return JSON.parse(full_convert_exact_json(JSON.stringify(request)));
}

export class Registry {
  #native;

  constructor(registryBytes) {
    this.#native = new NativeRegistry(registryBytes);
  }

  quantity(value, unit, { quantityKind, role }) {
    return {
      to: target => this.convert({
        calculation_version: calculation_version(),
        inputs: {
          snapshot: snapshot(), value, from_unit_id: unit, to_unit_id: target,
          quantity_kind: quantityKind, role,
        },
      }),
    };
  }

  convert(request) {
    if (!this.#native) throw new Error('Registry is closed');
    return JSON.parse(this.#native.convert_json(JSON.stringify(request)));
  }

  close() {
    this.#native?.free();
    this.#native = undefined;
  }
}
