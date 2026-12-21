import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { verifySignedReceipt, lookupUnit, prepareConversion, convertMeasurement, convertUnits, UuceError, type UuceExpandedPolicy } from './uuce.ts';

test('Chinese labels, aliases, and case sensitive parsec choices', () => {
  assert.equal(lookupUnit('PC')[0].unit_id,'cx:PC');
  assert.equal(lookupUnit('公斤')[0].unit_id,'cx:kg');
  assert.equal(lookupUnit('升').length,2);
  assert.equal(lookupUnit('斤').length,5);
  assert.equal(lookupUnit('pc (UCUM)')[0].coefficient_basis,'rounded');
  assert.equal(lookupUnit('秒差距（IAU）')[0].coefficient_basis,'defined_exact');
  for (const id of ['mL','MPa','mPa','cm2','km_h','mdegC','degF','kWh','mAh','g0','bar','eV'])
    assert.equal(lookupUnit('cx:'+id)[0].coefficient_basis,'defined_exact',id);
  assert.equal(lookupUnit('cx:TEU')[0].coefficient_basis,'nominal');
  assert.equal(lookupUnit('cx:bbl_us')[0].coefficient_basis,'unclassified');
  for (const word of ['bbl','barrel','barrels']) {
    for (const [from,to] of [[word,'L'],['L',word]]) {
      const plan = prepareConversion({value:'1',from,to});
      assert.equal(plan.decision,'CLARIFY');
      assert.ok('choices' in plan && new Set(plan.choices).size === 7);
    }
  }
  for (const from of ['pc','parsec','秒差距']) {
    const plan = prepareConversion({value:'1',from,to:'m'});
    assert.equal(plan.decision,'CLARIFY');
    assert.ok('choices' in plan && plan.choices?.length === 4);
  }
});

const { binding, policy_sha256 } = JSON.parse(readFileSync(new URL('../../uuce_agent/uuce-agent-policy-1.2.0.json', import.meta.url), 'utf8'));
const inputs = {
  value: '2', from_unit_id: 'cx:ft_i', to_unit_id: 'cx:m', quantity_kind: 'length',
  role: 'scalar', snapshot: binding.registry_version,
};
const options = { binding, useCase: 'standalone_low_risk' as const };
const checked = Date.now() - 3600000;
const receipt = {
  contract: 'calculatorx-cvp-production-receipt-v1', issuer: 'https://www.calculatorx.com',
  capability_id: 'units.convert', calculation_version: '0.1.1', production_freshness: 'CURRENT', verification_status: 'VERIFIED',
  attestation_id: '1'.repeat(64), binding,
  checked_at: new Date(checked).toISOString(),
  expires_at: new Date(checked + 7 * 86400000).toISOString(),
};
test('offline receipt verification requires an independent key, signed bytes, pins and freshness', async () => {
  const pair = await crypto.subtle.generateKey('Ed25519',true,['sign','verify']);
  const other = await crypto.subtle.generateKey('Ed25519',true,['sign','verify']);
  const spki = async (key:CryptoKey) => new Uint8Array(await crypto.subtle.exportKey('spki',key));
  const key = await spki(pair.publicKey);
  const encode = (doc:unknown) => new TextEncoder().encode(JSON.stringify(doc));
  const sign = async (bytes:Uint8Array) =>
    new Uint8Array(await crypto.subtle.sign('Ed25519',pair.privateKey,new Uint8Array(bytes)));
  const body = encode(receipt), sig = await sign(body);
  const check = verifySignedReceipt(body,sig,key,'units.convert');
  body.fill(0);
  assert.equal((await check).verification_scope,'offline_receipt_only');
  await assert.rejects(verifySignedReceipt(body,sig,key,'units.convert'),UuceError);
  await assert.rejects(verifySignedReceipt(encode(receipt),sig,await spki(other.publicKey),'units.convert'),UuceError);
  await assert.rejects(verifySignedReceipt(encode(receipt),sig,key,'units.expressions'),UuceError);
  for (const patch of [{production_freshness:'STALE'},{binding:{}},{verification_status:'PENDING'},
                       {checked_at:new Date(0).toISOString(),expires_at:new Date(7*86400000).toISOString()}]) {
    const invalid = encode({...receipt,...patch});
    await assert.rejects(verifySignedReceipt(invalid,await sign(invalid),key,'units.convert'),UuceError);
  }
});

const approval = {
  contract: 'calculatorx-uuce-agent-preflight-v1', policy_version: '1.2.0', policy_sha256, decision: 'ALLOW', code: 'IN_POLICY',
  receipt, execute: { method: 'POST', path: '/api/v1/units/convert', body: { calculation_version: '0.1.1', inputs } },
};
const output = {
  status: 'success', capability_id: 'units.convert', calculation_version: '0.1.1',
  verification: {
    cvp: 'verified', calculation_version: '0.1.1', verification_revision: binding.verification_revision,
    evidence_digest: binding.cvp_core_sha256, execution_projection_sha256: binding.execution_projection_sha256,
  },
  result: {
    exact: { numerator: '381', denominator: '625', pi_power: 0 },
    decimal: '6.096e-1', binary64: 0.6096, binary64_status: 'finite',
    snapshot: { version: binding.registry_version, content_digest: binding.definition_sha256,
      execution_projection_sha256: binding.execution_projection_sha256, integrity_manifest_sha256: binding.integrity_manifest_sha256 },
    numerical_policy: binding.numerical_policy, input: { value: '2', quantity_kind: 'length', role: 'scalar' },
    from: { unit_id: 'cx:ft_i' }, to: { unit_id: 'cx:m' },
  },
};

test('executes the original request after verifying approval and returns the bound result', async t => {
  const replies = [receipt, approval, output];
  const fetch = t.mock.method(globalThis, 'fetch', async (url, request) => {
    assert.equal(new URL(url).origin, receipt.issuer);
    assert.equal(request.redirect, 'error');
    if (replies.length === 1) assert.deepEqual(JSON.parse(request.body), approval.execute.body);
    return Response.json(replies.shift());
  });
  const converted = await convertUnits(inputs, options);
  assert.equal(fetch.mock.callCount(), 3);
  assert.deepEqual(converted.result.exact, output.result.exact);
  assert.equal(converted.production_preflight.decision, 'ALLOW');
});

test('rejects a denial, changed approval, expired receipt and limits before conversion', async t => {
  const cases = [
    { replies: [receipt, { ...approval, decision: 'DENY', code: 'CONVERSION_OUTSIDE_POLICY' }], code: 'CONVERSION_OUTSIDE_POLICY' },
    { replies: [receipt, { ...approval, execute: { ...approval.execute, path: '/different' } }] },
    { replies: [{ ...receipt, expires_at: new Date(checked).toISOString() }] },
    { replies: [new Response(null, { status: 429, headers: { 'Retry-After': '7' } })], code: 'RATE_LIMITED', retryAfter: '7' },
  ];
  for (const { replies, code, retryAfter } of cases) {
    const pending = [...replies];
    const fetch = t.mock.method(globalThis, 'fetch', async url => {
      assert.notEqual(new URL(url).pathname, '/api/v1/units/convert');
      const reply = pending.shift();
      return reply instanceof Response ? reply : Response.json(reply);
    });
    try {
      await assert.rejects(convertUnits(inputs, options),
        error => error instanceof UuceError && error.code === code && error.retryAfter === retryAfter);
      assert.equal(fetch.mock.callCount(), replies.length);
    } finally {
      fetch.mock.restore();
    }
  }
});

test('requires explicit context and checks the returned binding', async t => {
  const replies = [receipt, approval, { ...output, verification: { ...output.verification, evidence_digest: '0'.repeat(64) } }];
  const fetch = t.mock.method(globalThis, 'fetch', async () => Response.json(replies.shift()));
  await assert.rejects(convertUnits(inputs, { binding } as typeof options), { decision: 'NEED_CONTEXT' });
  assert.equal(fetch.mock.callCount(), 0);
  await assert.rejects(convertUnits(inputs, options), /differs from the approved version/);
  assert.equal(fetch.mock.callCount(), 3);
});

test('default policy accepts mass, temperature roles and exact angular velocity', async t => {
  const cases = [
    ['mass', 'scalar', 'cx:kg', 'cx:g', '2000', '1', 0, 2000],
    ['temperature', 'point', 'cx:K', 'cx:degC', '-5423', '20', 0, -271.15],
    ['temperature', 'interval', 'cx:K', 'cx:degC', '2', '1', 0, 2],
    ['angular_velocity', 'scalar', 'cx:rpm', 'cx:rad_s', '1', '15', 1, 0.20943951023931956],
  ] as const;
  for (const [kind, role, from, to, numerator, denominator, pi_power, value] of cases) {
    const sample = { ...inputs, quantity_kind: kind, role, from_unit_id: from, to_unit_id: to };
    const exact = { numerator, denominator, pi_power };
    const response = { ...output, result: { ...output.result, exact, decimal: pi_power ? '0.2094395102393195492308428922186335' : String(value), binary64: value,
      input: { value: sample.value, quantity_kind: kind, role }, from: { unit_id: from }, to: { unit_id: to } } };
    const fetch = t.mock.method(globalThis, 'fetch', async (url, request) => {
      const path = new URL(url).pathname;
      if (path.endsWith('/receipt')) return Response.json(receipt);
      if (path.endsWith('/preflight')) {
        const body = JSON.parse(request.body);
        assert.equal(body.policy_version, '1.2.0');
        assert.equal(body.policy_sha256, policy_sha256);
        return Response.json({ ...approval, execute: { ...approval.execute, body: { ...approval.execute.body, inputs: sample } } });
      }
      assert.equal(path, '/api/v1/units/convert');
      return Response.json(response);
    });
    try {
      assert.deepEqual((await convertUnits(sample, options)).result.exact, exact);
    } finally {
      fetch.mock.restore();
    }
  }
});

test('an explicit 1.0.0 pin sends the legacy preflight contract', async t => {
  const legacy = JSON.parse(readFileSync(new URL('../../releases/uuce-agent-policy-1.0.0.json', import.meta.url), 'utf8'));
  const { policy_sha256: _digest, ...legacyApproval } = approval;
  const replies = [receipt, { ...legacyApproval, policy_version: '1.0.0' }, output];
  t.mock.method(globalThis, 'fetch', async (url, request) => {
    if (new URL(url).pathname.endsWith('/preflight')) {
      const body = JSON.parse(request.body);
      assert.equal(body.policy_version, '1.0.0');
      assert.equal(Object.hasOwn(body, 'policy_sha256'), false);
    }
    return Response.json(replies.shift());
  });
  const result = await convertUnits(inputs, { ...options, policy: legacy });
  assert.equal(result.production_preflight.policy_version, '1.0.0');
});

test('opts into a pinned expanded policy for mass and rejects a changed digest', async t => {
  const policy: UuceExpandedPolicy = JSON.parse(readFileSync(new URL('../../releases/uuce-agent-policy-1.1.0.json', import.meta.url), 'utf8'));
  const mass = { ...inputs, quantity_kind: 'mass', from_unit_id: 'cx:kg', to_unit_id: 'cx:g' };
  const body = { calculation_version: '0.1.1', inputs: mass };
  const expanded = { ...approval, policy_version: '1.1.0', policy_sha256: policy.policy_sha256,
    execute: { ...approval.execute, body } };
  const massOutput = { ...output, result: { ...output.result, exact: { numerator: '2000', denominator: '1', pi_power: 0 },
    decimal: '2e3', binary64: 2000, input: { ...output.result.input, quantity_kind: 'mass' },
    from: { unit_id: 'cx:kg' }, to: { unit_id: 'cx:g' } } };
  const replies = [receipt, expanded, massOutput, receipt, { ...expanded, policy_sha256: '0'.repeat(64) }];
  const fetch = t.mock.method(globalThis, 'fetch', async (url, request) => {
    if (new URL(url).pathname.endsWith('/preflight')) assert.equal(JSON.parse(request.body).policy_sha256, policy.policy_sha256);
    return Response.json(replies.shift());
  });
  const result = await convertUnits(mass, { ...options, policy });
  assert.equal(result.result.decimal, '2e3');
  assert.equal(result.production_preflight.policy_version, '1.1.0');
  await assert.rejects(convertUnits(mass, { ...options, policy }), /policy pins differ/);
  await assert.rejects(convertUnits(mass, { ...options, policy: { ...policy, groups: { mass: ['cx:kg', 'cx:g'] } } }), /scope does not match/);
  assert.equal(fetch.mock.callCount(), 5);
});

const explicit = { useCase: 'standalone_low_risk' as const };
test('same local measurement decisions as Python, including stops before network access', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => { throw Error('Unexpected network access'); });
  const cases = JSON.parse(readFileSync(new URL('../../tests/measurement-cases.json', import.meta.url), 'utf8'));
  for (const [request, expected] of cases) {
    const plan = prepareConversion(request);
    if (Array.isArray(expected)) {
      const [from_unit_id, to_unit_id, quantity_kind, role] = expected;
      assert.equal(plan.decision, 'READY');
      assert.deepEqual(plan.inputs, { value: request.value, from_unit_id, to_unit_id, quantity_kind, role });
      assert.equal(plan.next_action, 'execute');
    } else {
      assert.notEqual(plan.decision, 'READY');
      assert.ok('reason' in plan);
      assert.equal(plan.reason, expected);
      assert.deepEqual(await convertMeasurement(request, explicit), plan);
      assert.equal(plan.next_action, plan.decision === 'REFUSE' ? 'stop' : 'ask_user');
      assert.ok(!('inputs' in plan));
    }
  }
  assert.equal(fetch.mock.callCount(), 0);
});

test('high-level execution verifies the approved fields, result and projections', async t => {
  const request = { value: '2', from: '国际英尺', to: 'meters' };
  for (const [changes, decision] of [
    [{}, 'COMPLETE'], [{ decimal: '0.60960000000000000000001' }, 'REFUSE'],
    [{ binary64: 1 }, 'REFUSE'], [{ binary64: 42, decimal: '42',
      exact: { numerator: '42', denominator: '1', pi_power: 0 } }, 'REFUSE'],
  ] as const) {
    const pending = [receipt, approval, { ...output, result: { ...output.result, ...changes } }];
    const fetch = t.mock.method(globalThis, 'fetch', async () => Response.json(pending.shift()));
    const answer = await convertMeasurement(request, explicit);
    assert.equal(answer.decision, decision);
    if (answer.decision === 'COMPLETE') {
      assert.deepEqual(answer.result.exact, output.result.exact);
      assert.equal(answer.production_preflight.attestation_id, receipt.attestation_id);
    } else assert.ok(!('result' in answer));
    assert.equal(fetch.mock.callCount(), 3);
    fetch.mock.restore();
  }
});

test('low-level checks explicit status, arithmetic and expiry through response completion', async t => {
  const { verification_status, ...missing } = receipt;
  for (const first of [missing, { ...receipt, verification_status: null }, { ...receipt, verification_status: 'FAILED' },
    { ...receipt, production_freshness: undefined }]) {
    const fetch = t.mock.method(globalThis, 'fetch', async () => Response.json(first));
    await assert.rejects(convertUnits(inputs, options), /receipt/);
    assert.equal(fetch.mock.callCount(), 1);
    fetch.mock.restore();
  }
  for (const change of [{ decimal: '42' }, { binary64: 42 }, { exact: { ...output.result.exact, numerator: '1' } },
    { decimal: '42', binary64: 42, exact: { numerator: '42', denominator: '1', pi_power: 0 } }]) {
    const replies = [receipt, approval, { ...output, result: { ...output.result, ...change } }];
    const fetch = t.mock.method(globalThis, 'fetch', async () => Response.json(replies.shift()));
    await assert.rejects(convertUnits(inputs, options), { code: 'RESULT_MISMATCH' });
    fetch.mock.restore();
  }
  const replies = [receipt, approval, output];
  t.mock.method(Date, 'now', () => replies.length ? checked + 1000 : Date.parse(receipt.expires_at));
  t.mock.method(globalThis, 'fetch', async () => Response.json(replies.shift()));
  await assert.rejects(convertUnits(inputs, options), /receipt/);
});
