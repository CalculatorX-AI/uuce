# Universal Unit Conversion Engine (UUCE)

Convert measurements using versioned unit definitions and explicit quantity
kinds. The native libraries work offline. The Python and TypeScript Agent
clients use current production receipts for standalone, low-risk conversions.

[Unit directory](https://www.calculatorx.com/units) ·
[API and installation guide](https://www.calculatorx.com/developers/units) ·
[Independent CVP verifier](https://github.com/CVPDEV/cvp-cli)

## Install the Agent client

From a checkout of this repository, install the Python package with
`python3 -m pip install .` (Python 3.9+). For Node.js 22.18+ use
`node examples/agent_quickstart.mjs` or the published JavaScript tarball.
Live examples contact www.calculatorx.com. The offline tests below use fixtures.

[Download the Python wheel, JavaScript package, source ZIP and SHA-256 manifest](https://github.com/CalculatorX-AI/uuce/tree/main/downloads/uuce/0.6.1).
To install the downloaded files in your own project, run the command for your runtime.

```sh
python3 -m pip install ./uuce_agent-0.6.1-py3-none-any.whl
npm install ./calculatorx-uuce-agent-0.6.1.tgz
```

The Python distribution is now `uuce-agent`. Change `cvp_cli.uuce` imports to
`uuce_agent` and `cvp_cli.expressions` to `uuce_agent.expressions`.
The npm name stays `@calculatorx/uuce-agent`. The independent verifier
`cvp-replay-cli` provides the `cvp verify` command. Neither package requires
the other. Previously published combined packages retain their original bytes.

## Choose a version

| Component | Version | Scope |
| --- | --- | --- |
| [Directory](https://www.calculatorx.com/data/units/release-1.0.1.json) | 1.0.1 | 33,682 definitions in 1,324 quantity kinds |
| [Offline SDK](https://www.calculatorx.com/data/units/release-1.0.0.json) | 1.0.0 | 33,664 stable IDs in 1,309 kinds, snapshot `0.3.0-preview.486` |
| [Python](uuce_agent/uuce.py) and [TypeScript](sdk/typescript/uuce.ts) Agent clients | 0.6.1 | Automatic routing, receipt checks and exact outputs |
| Named conversions | `units.convert` 0.1.1 | Policy 1.2.0 covers 295 units in 59 kinds |
| Direct reference conversions | `units.expressions` 0.1.1 | Reference policy 1.0.0 covers 33,663 IDs in their listed scope |

Install the full offline SDK with **one** of these commands in your project:

```sh
python3 -m pip install uuce-native==1.0.0
npm install --save-exact @calculatorx/uuce-native@1.0.0
cargo add uuce-core@=1.0.0
```

See [Rust](sdk/rust/README.md) and [Python and WebAssembly](sdk/rust/bindings/README.md)
for build instructions and examples. Use the full exact-result API for the embedded
snapshot. The earlier `Registry` API accepts the separate 304-unit registry.
Directory changes and online syntax previews do not update a downloaded SDK or extend
the scope of a receipt. Agent clients require a network connection for live decisions.

## Use UUCE from an application

The Python module and TypeScript source run the receipt and preflight checks
before sending a conversion. Declare standalone, low-risk use for the current task.
From this directory, run the [online examples](examples/agent_quickstart.py)
with `python3 -m examples.agent_quickstart`. The client selects the route.
A metre-to-foot conversion returns an exact result and its preflight record.
A temperature request missing its role asks for a reading or a difference.
The deferred Chertov nominal statoersted returns a denial with the reference discrepancy.
Light-years to metres uses the direct reference route. For Node.js 22.18+,
run `node examples/agent_quickstart.mjs`. A missing, stale or expired receipt stops
execution. Never infer current approval from a historical replay.

```python
from uuce_agent import convert_units

inputs = {
    "value": "2", "from_unit_id": "cx:kg", "to_unit_id": "cx:g",
    "quantity_kind": "mass", "role": "scalar",
}
response = convert_units(inputs, use_case="standalone_low_risk")
print(response["result"]["exact"], response["production_preflight"])
```

For TypeScript, import the [source module](sdk/typescript/uuce.ts) into an app
that supports Fetch and Web Crypto. Use the same input fields. Include all three bundled policy JSON files when copying the TypeScript source.

```typescript
import { convertUnits } from "./sdk/typescript/uuce.ts";

const inputs = { value: "2", from_unit_id: "cx:kg", to_unit_id: "cx:g",
  quantity_kind: "mass", role: "scalar" };
const response = await convertUnits(inputs, { useCase: "standalone_low_risk" });
console.log(response.result.exact);
```

Both clients return the checked result and its preflight record. They throw
`UuceError` for a rejection or a verification failure. HTTP 429 exposes the
server's `Retry-After` value on the error as `retry_after` in Python and
`retryAfter` in TypeScript.

### Automatic reference conversions

To let the client select the capability, omit both the snapshot and binding. The same call
prefers the named policy for an eligible pair, then considers direct, bidirectional
reference conversions from the 33,663-entry expression scope. An explicit snapshot,
binding or named policy confines the call to that route. Both clients bundle the
[named-unit policy and release binding](uuce_agent/uuce-agent-policy-1.2.0.json).
Pass a trusted policy record to select an earlier named policy.

```python
response = convert_units({
    "value": "2", "from_unit_id": "cx:ly", "to_unit_id": "cx:m",
    "quantity_kind": "length", "role": "scalar",
}, use_case="standalone_low_risk")
```

TypeScript accepts the same fields with `convertUnits(inputs, { useCase: "standalone_low_risk" })`.
Both clients download the immutable scope once per process, verify its SHA-256 and
reuse it. Each reference conversion checks its own current production receipt.
The reference scope can include identity conversions. International and arbitrary
unit quantities require the measurement reference supplied by the caller.
The result preserves the engine’s exact symbolic representation and range status.

### Read a UUCE production receipt

Use `links.manifest` for the current version projection and `links.live_status` for the
capability row. Keep `links.historical_manifest` and `cvp_probe_status` for replay.
A historical STALE observation can coexist with a current binding of the same core.
Require a matching capability, calculation version, revision, profile, full core digest,
VERIFIED status and CURRENT freshness within the receipt validity window.
The [reading rules](https://www.calculatorx.com/developers/cvp#current-status) also apply
when the site reports stale capabilities elsewhere.

### Common-reference pairs in 0.4.0

With no explicit pins, a third route handles distinct linear scalar units sharing one
listed reference and primary quantity kind. For example, change `cx:m` to `cx:km`
in the light-year request above. Two light-years equal exactly 94607304725808/5 km.
This route checks the [client policy](uuce_agent/uuce-common-reference-1.0.0.json),
the live expression receipt and two `/expressions/reference` responses for one unit
of each endpoint. It checks each rational coefficient against the bundled data,
then computes the input times the source coefficient divided by the target coefficient.
It rounds only the final decimal and binary projections.

Look for `production_preflight.route == "common_reference"`, the two `legs`,
`reference_unit_id` and `verification_scope == "reference_legs_only"`.
The CVP receipt applies to the two reference conversions. The ratio is calculated by
the client. The named and single-reference routes take priority. An explicit snapshot,
binding or policy disables this extension. Errors, changed scales or expired receipts stop
execution. Identity, offset, symbolic, contextual and historical units are excluded
from this extension. See the [replay benchmark](https://www.calculatorx.com/developers/units#agent-benchmark).

### Additional checked routes in 0.6.1

For unpinned standalone low-risk requests, two more routes use the
[extension policy](uuce_agent/uuce-reference-extensions-1.1.0.json) and the current
expression receipt. The original named and direct-reference paths keep priority.

* `checked_identity` accepts the same stable ID on both sides for 232 current,
  exact scalar units in the extension policy. For
  example, `cx:km` to `cx:km` checks one kilometre against the pinned metre
  scale before returning the exact input. `cx:ly` to `cx:ly` remains outside scope.
* `temperature_reference` accepts two distinct units among the 24 SI-prefixed
  kelvins and Rankine. Supply `point` or `interval` explicitly. Both scales
  must match the reference responses in that role. For example, 1
  `cx:degR` equals 5000/9 `cx:mK`. The route also connects Celsius or Fahrenheit
  with mK, cK, dK, daK, hK and kK in either direction. For points the client
  checks both zero and one against kelvin before applying the offset. An
  interval uses only the scale. Negative point outputs are supported.

Keep the route, policy digest and reference legs with the result. Only the
reference executions are covered by the receipt (`reference_legs_only`).
Unconfirmed context, explicit pins, unsupported pairs, failed checks and
expired receipts never trigger a retry through a less restrictive route.

### Check the decision paths offline

Run the following from the extracted source directory with Python 3.9+ and Node.js
22.18+. The tests use local receipts, including an expired receipt that must stop
before the conversion request, plus approvals, missing context, denials and
reference conversions. No account or live approval is required.

```sh
python3 -m unittest discover -s tests -v
node --test sdk/typescript/uuce.test.ts
```

## Agent benchmark

The [benchmark sources](benchmarks/uuce-agent-v1/) include the independent
exact-value scorer and offline transport. See the [benchmark guide](benchmarks/uuce-agent-v1/README.md)
for pinned execution assets, task conventions and replay commands. The measurements
use resolved unit IDs and simulated receipts.

## Local UUCE expression bindings

Use Node.js 22 and a fixed expression executable from the [expression release documentation](https://www.calculatorx.com/developers/units#comparison-replay).
The JavaScript and Python bindings run the same executable. The release manifest identifies its snapshot and expected SHA-256.
Keep the original composite expression when its physical meaning depends on the caller's quantity kind.

Download the pinned executable separately. Verify the digest before importing it.
On Linux use `sha256sum -c -` in place of `shasum -a 256 -c -` if needed.

```sh
curl -fSLO https://www.calculatorx.com/data/units/0.3.0-preview.486/expression-execution-v1.mjs
echo "2b671424b27622db386616f98d4d071708204bc56f99beefd1c1b4341ded449f  expression-execution-v1.mjs" | shasum -a 256 -c -
```

```js
import { replayExpression } from "./expression-execution-v1.mjs";
import { expressionRegistry } from "./sdk/javascript/expressions.mjs";

const units = expressionRegistry(replayExpression, "0.3.0-preview.486");
const work = units.convert("1", "N*m", "J", { quantityKind: "energy", role: "scalar" });
console.log(work.result.decimal); // 1e0
const torque = units.convert("1", "N*m", "J", { quantityKind: "torque", role: "scalar" });
console.log(torque.error.code); // QUANTITY_KIND_MISMATCH
```

Python's context manager checks the digest, keeps a private copy for the session and releases it on exit.
Use `convert_many` for an ordered batch. Domain failures appear in the corresponding result envelope.
An installation from this checkout includes the adapter. Node must be on the executable path.

```python
from uuce_agent.expressions import ExpressionRegistry

with ExpressionRegistry(
    "expression-execution-v1.mjs",
    sha256="2b671424b27622db386616f98d4d071708204bc56f99beefd1c1b4341ded449f",
    snapshot="0.3.0-preview.486",
) as units:
    change = units.convert("-5", "K", "degC", quantity_kind="temperature", role="interval")
    print(change["result"]["decimal"])  # -5e0
```

The offline artifact projects errors to their code and field. The expression REST endpoint also
returns candidate IDs when a unit is ambiguous. The versioned preflight clients described above
remain the entry point for checking production approval.


## Native registered-unit conversion in Rust

The [Rust crate](sdk/rust/README.md) computes directly with the pinned
304-unit registry used by `units.convert` 0.1.1. It supports rational scales,
symbolic powers of π, temperature points and intervals, and structured alias
diagnostics. Run `cargo test --locked --manifest-path sdk/rust/Cargo.toml` from this directory.


The [registered-unit Python and browser bindings](sdk/rust/bindings/README.md) expose
the native core through PyO3 and WebAssembly. They accept fixed registry bytes and
offer `quantity(...).to(...)` for callers that know the physical kind and role.
The expression bindings above continue to use the larger expression release.
