# UUCE 1.0.0 for Rust

Use `uuce_core::full::Registry::bundled()` for offline exact conversion across
33,664 stable unit IDs and 1,309 quantity kinds. The crate embeds the verified
`0.3.0-preview.486` snapshot. See [the full API example](#full-snapshot-stable-ids) below.

## Earlier registered-unit API

This crate converts registered unit IDs locally using the `units.convert` arithmetic contract
`0.1.1` and the fixed registry `0.3.0-preview.3`. Load the original
[registry.json](https://www.calculatorx.com/data/units/0.3.0-preview.3/registry.json) bytes
once. The crate checks their SHA-256 against its compiled pin before reading unit definitions.
An installation from a checkout needs Cargo and the dependencies in Cargo.lock. Conversion
requires neither a network connection nor Node.js.

The [Python wheel and browser WebAssembly package](bindings/README.md) share this registered-unit core.

## Use from a Rust application

Add `uuce-core` as a Cargo path dependency pointing at this directory. Pass decimal text,
a quantity kind and a role. Use the registered IDs; an ambiguous token returns sorted
candidates that the caller can present for clarification.

```rust
use uuce_core::{Inputs, Registry, SNAPSHOT};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let units = Registry::from_bytes(&std::fs::read("registry.json")?)?;
    let input = Inputs {
        snapshot: SNAPSHOT, value: "-5", from_unit_id: "cx:K",
        to_unit_id: "cx:degC", quantity_kind: "temperature", role: "interval",
    };
    assert_eq!(units.convert(&input)?.decimal, "-5e0");
    let point = Inputs { role: "point", ..input };
    assert_eq!(units.convert(&point).unwrap_err().code, "VALUE_OUT_OF_RANGE");
    Ok(())
}
```

The result contains the reduced exact numerator and denominator, a symbolic π exponent,
a 34-significant-digit decimal rounded to nearest with ties to even, and a binary64 value
or its overflow/underflow status. For π-dependent projections it uses the registered-unit
engine’s fixed π approximation. Use `convert_versioned` when a caller supplies the engine
version. The crate returns numeric results and conversion errors. Production attestation,
preflight and free-form expression parsing use their existing interfaces.

## Run the native tests

From the top of the SDK source tree, run:

```sh
cargo test --locked --manifest-path sdk/rust/Cargo.toml
curl -fSLo registry.json https://www.calculatorx.com/data/units/0.3.0-preview.3/registry.json
```

The native example reads one JSON request per line and emits one result/error line.
For example, from the same directory:

```sh
echo '{"calculation_version":"0.1.1","inputs":{"snapshot":"0.3.0-preview.3","value":"1","from_unit_id":"cx:m","to_unit_id":"cx:ft_i","quantity_kind":"length","role":"scalar"}}' | cargo run --quiet --locked --manifest-path sdk/rust/Cargo.toml --example convert -- registry.json
```

## Full snapshot, stable IDs

Use `uuce_core::full::Registry::bundled()` for the 33,664 registered IDs in
`0.3.0-preview.486`. The crate embeds the compact table and initializes it once.
The input names a source and target stable ID, quantity kind, role, snapshot and
decimal value. International-unit and arbitrary-unit quantities also require their
respective shared reference identifier. This API returns a symbolic exact result.
Use the expression engine for free-form unit names, expression grammars and
cross-kind models.

```rust
use uuce_core::full::{Input, Registry, SNAPSHOT};

let units = Registry::bundled();
let exact = units.convert_exact(&Input {
    snapshot: SNAPSHOT, value: "1", from: "cx:m", to: "cx:ft_i",
    quantity_kind: "length", role: "scalar",
    iu_reference: None, arbitrary_unit_reference: None,
})?;
assert_eq!(exact.coefficient.numerator, "1250");
assert_eq!(exact.coefficient.denominator, "381");
# Ok::<(), uuce_core::Error>(())
```

The exact coefficient is a reduced fraction. When `square_root` is true its sign
stays outside the root, and `radicand_pi_power` belongs inside. Multiply the
result by the indicated powers of π, ln(2), ln(3) and ln(10), then add the
optional rational offset. Missing powers are zero.
