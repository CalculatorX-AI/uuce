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

Use the Agent 0.18.5 [release manifest](https://www.calculatorx.com/downloads/uuce/0.18.5/manifest.json)
or the copy under `downloads/uuce/0.18.5/` in the matching repository checkout.
If you downloaded the source ZIP, keep its adjacent manifest with the archive.
Check the version and SHA-256 of each download before installing it.
The following commands use local files. Registry packages for the offline SDK
have a separate version history.

```sh
python3 -m pip install ./uuce_agent-0.18.5-py3-none-any.whl
npm install ./calculatorx-uuce-agent-0.18.5.tgz
```

The Python distribution is now `uuce-agent`. Change `cvp_cli.uuce` imports to
`uuce_agent` and `cvp_cli.expressions` to `uuce_agent.expressions`.
The npm name stays `@calculatorx/uuce-agent`. The independent verifier
`cvp-replay-cli` provides the `cvp verify` command. Neither package requires
the other. Previously published combined packages retain their original bytes.

Install optional Verified Host 0.55.5 with the 0.18.5 wheel from the same manifest.
Use the versioned source ZIP when the repository checkout differs from these pins.

Both clients accept the 33,682 preferred Chinese labels as complete unit fields.
Lookup returns `zh`, `zh_status`, `zh_aliases` and `coefficient_basis`.
Retain shared spellings as choices. For instance, `pc`, `parsec` and `秒差距`
need a convention. `PC` keeps its case-sensitive meaning. A historical entry
remains identifiable by its ID. The Host limits sentence execution to current units.

The directory's original exactness field describes a fixed stored transform.
For the source coefficient use `defined_exact`, `nominal`, `rounded`,
`numerical`, `approximate`, `catalog_value` or `dated_rate` where reviewed.
`unclassified` means no source-precision claim. The dated rates come from
GNU Units 2.25 on 2026-01-17. Never use them as live exchange quotes.
Exact evaluation of a stored value gives no additional measurement accuracy.
Agent 0.18.5 classifies 13,821 coefficients. Reviewed SI products must match
the reference scale exactly, including powers of prefixes and π. For example,
`cx:mL` and `cx:MPa` are defined exactly. The UCUM parsec remains rounded.
Lookup also includes 5,641 Chinese alias mappings. A request for `bbl`
requires the user to choose a barrel convention before conversion.

Host 0.55.5 and MCP recognize additional bilingual requests with measurements
in a sentence or an output unit specified first. For example, a form can require
bytes while a file size is given in MiB. The Host accepts a correction only
when it agrees with the previously verified measurement. An unqualified foot
still needs a convention. An explicit edit can preserve the input or output.
For instance, after a verified conversion of 5 kg to grams, “Set the input to
8 kg and keep the output unit” preserves grams. A subsequent “再用毫克表示这个重量”
uses 8 kg. An ambiguous source still requires a choice.

The Host and MCP accept complete input and output fields in either order.
For example, `用帕斯卡·秒表示 12 微泊。` requests a conversion from micropoise
to pascal seconds. Keep the original sentence and the exact labels for
evidence. MCP discovery can suggest units, but only the Host can carry a
verified value into another turn.

If the request explicitly leaves the temperature role open, ask whether the
value is a reading or a difference. Host and MCP keep the source and target
units when the measurement is otherwise complete.

## Release notes for Agent 0.18.5 and Host 0.55.5

The Host and MCP recognize additional target-first length and mass questions,
electricity meter readings and temperature changes. If the user cannot tell
whether a temperature is a reading or a difference, ask for the missing role.

The Host accepts single-field corrections that repeat the original source unit.
A named quantity must agree with the verified input. The Host and MCP also
recognize additional energy and file-size requests and ask which convention
applies when a pint is explicitly unspecified.

The Host and MCP stop on discarded readings such as “已剔除的重量为 4 kg，换成 g”.
Ask for a valid measurement in a new request. The Host also clears pending
choices and previous values. The conversion arithmetic and receipts are unchanged.
The [clarification example](integrations/verified-host/clarification_example.py)
and [explicit form adapter](integrations/verified-host/explicit_mode.py) remain in the ZIP.

## Choose a version

| Component | Version | Scope |
| --- | --- | --- |
| [Directory](https://www.calculatorx.com/data/units/release-1.0.1.json) | 1.0.1 | 33,682 definitions in 1,324 quantity kinds |
| [Offline SDK](https://www.calculatorx.com/data/units/release-1.0.0.json) | 1.0.0 | 33,664 stable IDs in 1,309 kinds, snapshot `0.3.0-preview.486` |
| [Python](uuce_agent/uuce.py) and [TypeScript](sdk/typescript/uuce.ts) Agent clients | 0.18.5 | Measurement fields, automatic routing, receipt checks and exact outputs |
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

## Convert a measurement with names or symbols

When your application already has the user's fields, pass decimal text and two unit
spellings. Both clients recognize all 33,682 stable IDs from directory 1.0.1.
The local planner resolves fields before the online operation verifies the result.
Use `convert_units` or `convertUnits` below for explicit policy or snapshot pins.

```python
from uuce_agent import prepare_conversion, convert_measurement

item = {"value": "1.25", "from": "公斤", "to": "克"}
plan = prepare_conversion(item)  # Local only
answer = convert_measurement(item, use_case="standalone_low_risk")
if answer["decision"] == "COMPLETE":
    print(answer["result"]["exact"], answer["inputs"]["to_unit_id"])
else:
    print(answer["next_action"], answer.get("question", answer["reason"]))
```

```js
import { prepareConversion, convertMeasurement } from "@calculatorx/uuce-agent";

const item = { value: "1.25", from: "公斤", to: "克" };
console.log(prepareConversion(item));
const answer = await convertMeasurement(item, { useCase: "standalone_low_risk" });
if (answer.decision === "COMPLETE") console.log(answer.result.exact, answer.inputs.to_unit_id);
else console.log(answer.next_action, answer.reason);
```

| Decision | Application action |
| --- | --- |
| READY | Local binding only. Execute with a trusted use case. Coverage and approval are checked online. |
| CLARIFY | Ask the question and resolve any choices with the user. Submit all fields again. |
| NEEDS_CONTEXT | A physical relationship such as density or duration is missing. Use an appropriate physical model. |
| REFUSE | Stop. Keep the reason and any retry information. |
| COMPLETE | Use the exact value and target ID together. Retain the preflight record and any reference legs. |

Use [the directory](uuce_agent/vocabulary.json) offline to inspect a literal ID, name,
symbol, code, slug or alias. Symbols and codes are case sensitive. A full name of at
least four characters can also match case-insensitively when there is no exact match.
Each match includes its status, roles, additional bindings and reference ID.

```python
from uuce_agent import lookup_unit, prepare_conversion

assert lookup_unit("Å")[0]["unit_id"] == "cx:angstrom"
assert lookup_unit("cx:TEU")[0]["reference_unit_id"] is None
matches = lookup_unit("Pa", quantity_kind="a_weighted_sound_pressure")
plan = prepare_conversion({"value": "1", "from": "cx:qm", "to": "km"})
```

JavaScript exports `lookupUnit(text, quantityKind?)`. Ask the user to choose among
multiple matches. Pass the confirmed stable ID to the planner. The planner also
recognizes [reviewed phrases](uuce_agent/phrases.json) for 208 IDs and preserves
their familiar meanings and clarification rules. Plan the user's original fields
before substituting IDs. A literal directory hit for `bbl` still requires the user
to confirm which barrel they meant. The pinned reference scope lists
33,663 IDs. The other 19 entries are lookup-only. Eligibility depends on the pair,
kind, role, supplied context and receipt. For `NEEDS_CONTEXT`, inspect `required_inputs`
and provide the user's `iu_reference` or `arbitrary_unit_reference` when requested.
Unit fields allow 192 characters each. Pass the magnitude as one decimal string.
Scientific notation with a one- or two-digit exponent expands exactly before preflight.
The magnitude limit is 1,000,000 with up to 12 fractional digits. Negative values
require distinct Celsius, Fahrenheit or kelvin IDs and the unpinned temperature route.
Points below absolute zero stop locally. Only the nonnegative reference steps receive
a production receipt. The client computes the signed result locally. Optional `quantity_kind` must agree with both units. For temperature,
provide `role` as `point` or `interval`. For work written as N·m, supply explicit
`quantity_kind: "energy"`. The client records the normalized sides in `work_in_joules`.
The receipt covers the stable joule inputs. The torque ID `cx:N_m` cannot stand for work.
A same-unit request still requires verification and may be outside identity coverage.
Never accept a model's proposed fields as the user's confirmation. For conversational input,
pass the original user turn to [Verified Host 0.55.5](integrations/verified-host/README.md).
Install this host separately with Agent SDK 0.18.5. The directory and native packages
have their own versions. The verified scope comes from the matching receipt.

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
response = convert_units(inputs, use_case="standalone_low_risk", require_local_check=True)
print(response["result"]["exact"], response["production_preflight"])
```

For TypeScript, import the [source module](sdk/typescript/uuce.ts) into an app
that supports Fetch and Web Crypto. Use the same input fields. Keep the bundled JSON files and measurement module with the TypeScript source.

```typescript
import { convertUnits } from "./sdk/typescript/uuce.ts";

const inputs = { value: "2", from_unit_id: "cx:kg", to_unit_id: "cx:g",
  quantity_kind: "mass", role: "scalar" };
const response = await convertUnits(inputs, { useCase: "standalone_low_risk", requireLocalCheck: true });
console.log(response.result.exact);
```

Read `production_preflight.arithmetic_check` alongside the exact output and target ID.
An ALLOW decision records permission to execute. Both clients require explicit VERIFIED and CURRENT
status, matching pins and an unexpired receipt through response completion.

| Arithmetic check | Meaning |
| --- | --- |
| `local_transforms` | Checks the full exact representation, 34-digit decimal and binary64. The small table covers all 295 named policy IDs and 208 reviewed phrase IDs. The direct reference table covers all 33,663 in-scope IDs, including symbolic π, logarithms and square roots. |
| `reference_factors` | Computed the result locally using pinned factors checked against reference legs. The production receipt covers only those legs. |

Both clients ask for the mass convention when given `oz`, `ounce` or `盎司`. Use `cx:oz_av` (avoirdupois), `cx:oz_tr` (troy) or `cx:oz_m` (metric) when the user specifies it. Fluid ounces have separate US and imperial definitions.

Version 0.18.5 requires local arithmetic by default. It never returns `binding_only`.
The options `require_local_check=True` in Python and `requireLocalCheck: true` in
TypeScript remain valid for compatibility. A missing direct transform stops with
`LOCAL_CHECK_UNAVAILABLE` before sending the measurement. A mismatch with the local
transforms stops with `RESULT_MISMATCH`. Never retry with weaker checks.
The local planner can resolve both units while the requested pair remains outside
coverage. Keep `OUTSIDE_COVERAGE` distinct from a request for a missing definition.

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

### Additional checked routes

For unpinned standalone low-risk requests, two more routes use the
[extension policy](uuce_agent/uuce-reference-extensions-1.2.0.json) and the current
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


## Choosing a conversion interface

See the [coverage manifest](https://www.calculatorx.com/downloads/uuce/0.18.5/manifest.json)
for versioned counts, syntax profiles and receipt scope. The directory, native
registry, reference policy and measurement vocabulary have overlapping coverage.
Use `prepare_conversion` for local field resolution and check the selected policy
and current receipt before releasing an agent result.

### Check one route before execution

With this version installed, download the
[pinned reference scope](https://www.calculatorx.com/data/units/0.3.0-preview.486/expression-reference-scope-v1.json)
for reference pairs. The [offline inspector](examples/inspect_route.py) verifies
the file digest. It never submits a value or issues a receipt.

```sh
python3 examples/inspect_route.py 3 kg L
python3 examples/inspect_route.py 2 cx:ly cx:km --kind length --role scalar --scope expression-reference-scope-v1.json
```

Pass `--snapshot` to test an explicit registry pin. The first example requests
density. The second identifies checked reference steps via metres. The
`CHECK_PREFLIGHT` decision still requires current verification before execution.

### Explicit physical models in Python

Use `physical_conversion` when the user supplies the physical relationship and all
parameters. These calculations have scope `offline_model_only`. They never invoke
the verified gateway. Supply positive decimal strings within the planner bounds.

```python
from uuce_agent import physical_conversion
light = physical_conversion("500", "nm", "THz", model="vacuum_spectral")
assert light["exact"] == {"numerator": "149896229", "denominator": "250000"}
volume = physical_conversion("4", "kg", "L", model="constant_density", density_kg_per_L="0.8")
energy = physical_conversion("4", "W", "Wh", model="constant_power", duration_h="0.5")
speed = physical_conversion("99", "GHz", "km/s", model="doppler_radio", rest_GHz="100")
```

The first three models also support the reverse direction within the input bounds.
Vacuum wavelength uses m or nm and frequency uses Hz or THz. Doppler velocity requires
observed GHz, rest GHz and an explicit radio, optical or relativistic convention
(`doppler_radio`, `doppler_optical`, `doppler_relativistic`). See the
[Astropy equivalencies](https://docs.astropy.org/en/stable/units/equivalencies.html)
for the model distinctions. Always retain the model version and parameters.

### Expression spelling and loading

Choose `pint-0.26.2` explicitly with snapshot `0.3.0-preview.486` in the Python
`ExpressionRegistry`, JavaScript `expressionRegistry` or Preview expressions API.
The adapter accepts a reviewed subset of case-sensitive aliases and power syntax.
Rewritten expressions retain the source text and a `source_adapter` record with
the actual syntax and tokens sent to the pinned executable. To replay this
preprocessing, use the same client and [alias data](uuce_agent/pint-0.26.2.json).
Keep the original registry and syntax when interpreting conflicting symbols.

The JavaScript source module also exports `lazyExpressionRegistry(load, snapshot, syntax)`
and `lazyNativeRegistry(load, snapshot)`. Supply an async loader for the trusted
executable or initialized native package. The first conversion checks the snapshot.
Concurrent calls share one load. For a known pair of IDs, use the native entry.

```js
import {lazyNativeRegistry} from './sdk/javascript/expressions.mjs';
const native = lazyNativeRegistry(() => import('@calculatorx/uuce-native/node'), '0.3.0-preview.486');
const value = await native.convertExact('1', 'cx:m', 'cx:ft_i', {quantityKind:'length', role:'scalar'});
```
