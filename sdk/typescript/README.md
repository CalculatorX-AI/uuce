# UUCE Agent client 0.18.5

Check the local candidate tarball against the supplied SHA-256 manifest.
Use Node.js 22.18+ and ESM. TypeScript declarations and all four policy files are included.

```sh
npm install ./calculatorx-uuce-agent-0.18.5.tgz
```

Use application-supplied fields and a decimal string. Provide the user's explicit
temperature role or regional definition when needed. Only COMPLETE authorizes display.
Retain the production preflight and any reference steps.

```js
import { prepareConversion, convertMeasurement } from '@calculatorx/uuce-agent';
const item = { value: '1.25', from: '公斤', to: '克' };
console.log(prepareConversion(item)); // local decision
const reply = await convertMeasurement(item, { useCase: 'standalone_low_risk' });
if (reply.decision === 'COMPLETE') console.log(reply.result.exact, reply.inputs.to_unit_id);
else console.log(reply.next_action, reply.reason);
```

Use `lookupUnit('Å')` or `lookupUnit('Pa', 'a_weighted_sound_pressure')` to inspect
matching directory entries offline. The planner accepts all 33,682 stable IDs and
directory spellings. Plan the original fields first. Even a single literal hit
such as `bbl` can require confirmation. Use the user's confirmed ID. Symbols
and codes are case sensitive. The 19 entries with no reference are lookup-only.
If `required_inputs` requests `iu_reference` or `arbitrary_unit_reference`, ask
for that context before retrying. Unit fields allow 192 characters each.

Use the ID interface for explicit policy pins. Require explicit VERIFIED and CURRENT status
and a valid receipt through completion. Inspect `production_preflight.arithmetic_check`.
`local_transforms` verifies the exact fraction, symbolic powers, roots, decimal and binary64.
`reference_factors` uses checked legs and a local calculation. All 33,663 in-scope direct
reference IDs have pinned transforms, loaded on first use. A missing transform stops
with `LOCAL_CHECK_UNAVAILABLE`. The client always checks arithmetic, including when
the compatibility option `requireLocalCheck` is omitted or false.
Keep `RESULT_MISMATCH` and `OUTSIDE_COVERAGE` terminal.

```js
import { convertUnits, UuceError } from '@calculatorx/uuce-agent';

try {
  const answer = await convertUnits({
    value: '2', from_unit_id: 'cx:ly', to_unit_id: 'cx:m',
    quantity_kind: 'length', role: 'scalar',
  }, { useCase: 'standalone_low_risk', requireLocalCheck: true });
  console.log(answer.result.exact, answer.production_preflight);
} catch (error) {
  if (!(error instanceof UuceError)) throw error;
  console.error(error.decision, error.code, error.message);
}
```

Ask for missing information on `NEED_CONTEXT`. Stop on `DENY`, invalid receipts
and verification errors. The client requires HTTPS access to www.calculatorx.com.
For offline conversion use `@calculatorx/uuce-native@1.0.0`.

Unpinned requests can also return `checked_identity` for approved identical
scalar IDs or `temperature_reference` for approved linear and affine temperature
units with explicit `point` or `interval` role. Save the policy digest and
reference legs. Only those legs are covered by the production receipt.

Bare `oz` requests a convention. Use `cx:oz_av`, `cx:oz_tr` or `cx:oz_m` for a confirmed mass definition.

Use `lookupUnit("秒差距")` for four alternatives. Choose a convention before
calling `prepareConversion`. Lookup returns the preferred Chinese label in
`zh`, earlier labels in `zh_aliases` and source classification in
`coefficient_basis`. Treat `unclassified` as unknown precision.
For example, `lookupUnit("cx:mL")` reports `defined_exact` while the UCUM
parsec is `rounded`. Both `bbl` and `pc` require a convention.

### Optional detached receipt verification

For third-party archives use
`verifySignedReceipt(receiptBytes, signatureBytes, trustedSpki, "units.convert")`
or specify `"units.expressions"`. Supply the original UTF-8 bytes, the detached
Ed25519 signature and an independently pinned SPKI DER public key. Obtain the
trusted key separately from the evidence being checked. The check requires
the packaged binding and a current receipt. It attests only to the signed
receipt under the supplied key. It gives no authority to execute. The live
service continues to use its existing preflight and issues no signature here.

### Input limits in 0.18.5

Use decimal strings. Scientific notation accepts a one- or two-digit exponent and
is expanded before validation. Magnitude is limited to 1,000,000 with 12 fractional
digits. For example, plan a signed temperature locally with
`prepareConversion({value:'-4e1', from:'°C', to:'°F', role:'point'})`.
Negative values require the unpinned temperature route and distinct Celsius,
Fahrenheit or kelvin IDs. The client rejects points below absolute zero.
The receipt covers nonnegative reference checks only.

The measurement planner returns `NEEDS_CONTEXT` for missing density or duration.
Check `required_inputs` before choosing a physical model. The Python offline
models are separate from this package.
