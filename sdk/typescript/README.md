# UUCE Agent client 0.6.1

Download the JavaScript package from the [versioned downloads](https://github.com/CalculatorX-AI/uuce/tree/main/downloads/uuce/0.6.1).
Use Node.js 22.18+ and ESM. TypeScript declarations and all four policy files are included.

```sh
npm install ./calculatorx-uuce-agent-0.6.1.tgz
```

```js
import { convertUnits, UuceError } from '@calculatorx/uuce-agent';

try {
  const answer = await convertUnits({
    value: '2', from_unit_id: 'cx:ly', to_unit_id: 'cx:m',
    quantity_kind: 'length', role: 'scalar',
  }, { useCase: 'standalone_low_risk' });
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
