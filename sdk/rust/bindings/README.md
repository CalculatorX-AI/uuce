# Python and browser bindings

UUCE 1.0.0 embeds 33,664 stable unit IDs in the Python and JavaScript packages.
Start with [the full conversion API](#full-offline-stable-id-conversion-100).

## Earlier registered-unit API

The `Registry` interface uses the registered-unit core for `units.convert` 0.1.1.
Each registry instance checks the original [registry.json](https://www.calculatorx.com/data/units/0.3.0-preview.3/registry.json) bytes against
the compiled digest. Load it once and reuse it. The Python wheel and browser package run
locally and accept the same versioned request envelope.

## Python

Install the wheel matching the Python environment and platform. To build a wheel from
the SDK source root with Cargo and maturin installed:

```sh
maturin build --locked --release --manifest-path sdk/rust/bindings/python/Cargo.toml --out dist-wheels
```

The extension targets CPython's 3.9+ stable ABI. Wheels still need a build for each
supported platform and architecture. After installation:

```python
from pathlib import Path
from uuce_native import Registry

units = Registry(Path("registry.json").read_bytes())
change = units.quantity("-5", "cx:K", quantity_kind="temperature", role="interval")
response = change.to("cx:degC")
assert response["result"]["decimal"] == "-5e0"
```

## Browser

Install the Rust target with `rustup target add wasm32-unknown-unknown` and use
`wasm-bindgen-cli` 0.2.100. Run the following from the SDK source root:

```sh
cargo install --locked wasm-bindgen-cli --version 0.2.100 --bin wasm-bindgen
node scripts/build-uuce-wasm.mjs
npm pack ./.cache/uuce-bindings/wasm --pack-destination .cache/uuce-bindings
```

Serve the unpacked package files together. Serve `.wasm` as `application/wasm`.
When using a bundler, keep the generated binary next to the generated loader or
pass its URL explicitly as `initialize({ module_or_path: wasmURL })`.

```js
import { initialize, Registry } from "./index.js";

await initialize();
const response = await fetch("./registry.json");
if (!response.ok) throw new Error("Registry download failed");
const units = new Registry(new Uint8Array(await response.arrayBuffer()));
try {
  const point = units.quantity("-5", "cx:K", { quantityKind: "temperature", role: "point" });
  const answer = point.to("cx:degC");
  console.log(answer.error.code); // VALUE_OUT_OF_RANGE
} finally {
  units.close();
}
```

Conversion errors return an `error` envelope; malformed requests and registry integrity
failures raise an exception. Keep quantities as decimal strings. Both packages return
the core's exact, decimal and binary64 projections. This `Registry` interface covers the pinned
304-unit snapshot. Use `convert_exact` or `convertExact` for the full embedded registry.

## Full offline stable-ID conversion (1.0.0)

The wheel and npm package embed snapshot `0.3.0-preview.486` in their binaries.
Both expose a separate exact-result API for all 33,664 IDs. The input and output
match the [full Rust API](../README.md#full-snapshot-stable-ids).
The first call initializes the shared table. The Python function runs in process.
For a browser UI, initialize and reuse the WebAssembly module inside a Worker.

```python
from uuce_native import FULL_SNAPSHOT, convert_exact

result = convert_exact(dict(snapshot=FULL_SNAPSHOT, value="1", quantity_kind="length",
                            role="scalar", **{"from": "cx:m", "to": "cx:ft_i"}))
assert result["result"]["exact"] == {"numerator": "1250", "denominator": "381", "pi_power": 0}
```

```js
import { initialize, fullSnapshot, convertExact } from "@calculatorx/uuce-native";

await initialize();
const answer = convertExact({ snapshot: fullSnapshot(), value: "1", quantity_kind: "length",
  role: "scalar", from: "cx:m", to: "cx:ft_i" });
console.log(answer.result.exact); // 1250 / 381
```

In Node, import `convertExact` and `fullSnapshot` from `@calculatorx/uuce-native/node`. This entry point initializes the packaged WASM file on import.
