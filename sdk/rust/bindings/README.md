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

## Batch conversion in the CPython 1.1.0rc2 source build

Build from this checkout using the maturin command above. The embedded snapshot
is unchanged. Pass one template without a value and an ordered list of magnitudes.

```python
from uuce_native import FULL_SNAPSHOT, convert_batch

spec = {"snapshot": FULL_SNAPSHOT, "from": "cx:m", "to": "cx:cm",
        "quantity_kind": "length", "role": "scalar"}
exact = convert_batch(spec, ["0.125", "1", "2.5"])
numbers = convert_batch(spec, [0.125, 1.0, 2.5], mode="binary64")
assert numbers == [12.5, 100.0, 250.0]
```

Exact mode returns each result's exact record in order. Binary64 mode returns
Python floats for supported linear scales. Rounding applies. Use exact mode for
offsets, symbolic constants or constrained domains. An invalid element fails the
batch and identifies the zero-based index. Neither mode creates a production receipt.


## NumPy float64 arrays

With NumPy installed, use `convert_array` for a single conversion and
`prepare_array` to reuse the same checked unit pair across batches.
The wheel's `arrays` extra supplies NumPy. The exact and list interfaces
remain usable without it. Run this example after installing the preview wheel.

```python
import numpy as np
from uuce_native import FULL_SNAPSHOT, convert_array, prepare_array

spec = {"snapshot": FULL_SNAPSHOT, "from": "cx:m", "to": "cx:cm",
        "quantity_kind": "length", "role": "scalar"}
x = np.arange(1_000_000, dtype=np.float64)
y = convert_array(spec, x)
scale = prepare_array(spec)
out = np.empty_like(x)
scale(x, out=out)    # returns out and reuses its storage
assert np.array_equal(y, out)
scale(x, out=x)      # explicit in-place conversion overwrites metres with centimetres
```

- Supply plain, native-endian, float64 ndarrays. Use `np.asarray(data, dtype=np.float64)`
  only after handling any masks and units. Shape and signed zeros are preserved.
  An aligned C-contiguous input is borrowed. Strided and unaligned inputs require a copy.
- Optional `out` must be writable, aligned, C-contiguous and have the input's
  shape and dtype. Use the same object for in-place updates. Other overlapping
  views are rejected. Keep the arrays stable while the call is running.
- The default path multiplies and checks in one pass. For caller-owned output
  the entire input is checked before writing. Nonfinite values, overflow and
  a nonzero input rounded to zero raise `ValueError` with the first zero-based
  C-order index. Valid nonzero subnormal results are retained.
- Array conversion uses the same linear-scale policy as binary64 batches.
  The factor and product are rounded to binary64. Use exact mode for symbolic
  constants, temperature points and constrained domains. No production receipt
  is issued. The convenience API caches up to 64 plain five-field templates.
- The earlier `convert_batch(..., mode="binary64")` API still returns a list.
  Use `convert_array` to keep numeric arrays throughout the pipeline.

Run `python3 -IB sdk/rust/bindings/python/tests/test_arrays.py` from the
extracted SDK to check the installed preview wheel.
