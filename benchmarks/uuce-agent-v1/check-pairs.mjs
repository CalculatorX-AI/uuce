// Exhaustive arithmetic cross-check. This test does not simulate production approval.
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { replayExpression } from './artifacts/expression-execution-v1.mjs';

const read = name => JSON.parse(readFileSync(new URL('./artifacts/' + name, import.meta.url)));
const policy = read('0.6.1/uuce_agent/uuce-common-reference-1.0.0.json');
const named = read('0.6.1/uuce_agent/uuce-agent-policy-1.2.0.json').groups;
const scope = read('expression-reference-scope-v1.json').units;
const snapshot = read('0.6.1/uuce_agent/uuce-reference-policy-1.0.0.json').binding.registry_version;
const buckets = new Map();
const seen = new Set();
for (const [id, ref, kind, num, den] of policy.rows) {
  assert(!seen.has(id) && id !== ref);
  seen.add(id);
  for (const unit of [id, ref]) {
    assert.equal(scope[unit][0], ref);
    assert(scope[unit][1].some(([k, role]) => k === kind && role === 'scalar'));
  }
  const key = JSON.stringify([kind, ref]);
  if (!buckets.has(key)) buckets.set(key, []);
  buckets.get(key).push({ id, n: BigInt(num), d: BigInt(den), named: named[kind].includes(id) });
}
let checked = 0;
for (const [key, rows] of buckets) {
  const [quantity_kind] = JSON.parse(key);
  for (const a of rows) for (const b of rows) {
    if (a === b || (a.named && b.named)) continue;
    const request = { syntax: 'uuce-expression-1', snapshot, from: a.id, to: b.id,
      value: '1.25', quantity_kind, role: 'scalar' };
    const { result, error } = replayExpression(request);
    assert(result, JSON.stringify({ request, error }));
    const { numerator, denominator, pi_power, ...other } = result.exact;
    assert(pi_power === 0 && Object.keys(other).length === 0 && BigInt(denominator) > 0n &&
      BigInt(numerator) * 4n * a.d * b.n === BigInt(denominator) * 5n * a.n * b.d,
      JSON.stringify({ request, exact: result.exact }));
    checked++;
  }
}
assert.equal(checked, policy.additional_directed_pairs);

// Check the new routes through the installed JS implementation, including the
// receipt and reference transport. Expected answers never enter the client.
const extras = read('0.6.1/uuce_agent/uuce-reference-extensions-1.1.0.json');
const identities = extras.rows.filter(row => row[2] !== 'temperature');
const thermal = extras.rows.filter(row => row[2] === 'temperature');
assert.equal(identities.length, extras.identities);
const shifted = id => Object.hasOwn(extras.offsets, id);
assert.equal(extras.temperature_pairs, 1248);
assert.equal(extras.identities, 232);
const values = ['0', '0.000000000001', '1.25', '1000000'];
const cases = [];
function add(from, to, quantity_kind, role) {
  for (const value of values) {
    cases.push({ id: String(cases.length), fixture: 'current',
      inputs: { value, from_unit_id: from, to_unit_id: to, quantity_kind, role } });
  }
}
for (const [unit, , kind] of identities) {
  assert(seen.has(unit));
  add(unit, unit, kind, 'scalar');
}
for (const [from] of thermal) for (const [to] of thermal) {
  if ((shifted(from) && !extras.affine_partners.includes(to)) ||
      (shifted(to) && !extras.affine_partners.includes(from))) continue;
  if (from !== to) for (const role of ['point', 'interval']) add(from, to, 'temperature', role);
}
assert.equal(cases.length, (extras.identities + extras.temperature_pairs) * values.length);
const replies = JSON.parse(execFileSync(process.execPath, [fileURLToPath(new URL('./replay.mjs', import.meta.url)), '0.6.1'],
  { input: JSON.stringify(cases), maxBuffer: 8 * 1024 * 1024 }));
assert.equal(replies.length, cases.length);
for (const [index, { id, inputs }] of cases.entries()) {
  const { from_unit_id: from, to_unit_id: to, value, quantity_kind, role } = inputs;
  const request = { syntax: 'uuce-expression-1', snapshot, from, to, value, quantity_kind, role };
  const { result, error } = replayExpression(request);
  assert(result, JSON.stringify({ request, error }));
  const reply = replies[index];
  assert.equal(reply.id, id);
  assert.equal(reply.decision, 'ALLOW');
  assert.equal(reply.route, from === to ? 'checked_identity' : 'temperature_reference');
  assert.equal(reply.executions, from === to ? 1 :
    role === 'point' && (shifted(from) || shifted(to)) ? 3 : 2);
  assert.deepEqual(reply.exact, result.exact, JSON.stringify(request));
}
console.log(JSON.stringify({ units: seen.size, quantity_kinds: new Set(policy.rows.map(r => r[2])).size,
  additional_directed_pairs: checked, input: '1.25', mismatches: 0, extensions: {
    checked_identities: identities.length, temperature_pairs_with_roles: extras.temperature_pairs,
    values, checks: cases.length, mismatches: 0,
  } }));
