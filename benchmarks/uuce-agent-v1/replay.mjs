// Offline transport for released client builds. This adapter receives no answer keys.
import { readFileSync } from 'node:fs';
import { replayUuceExecution } from './artifacts/execution-0.1.1.mjs';
import { replayExpression } from './artifacts/expression-execution-v1.mjs';

const version = process.argv[2];
if (!['0.3.0', '0.4.0', '0.5.0', '0.6.0', '0.6.1'].includes(version)) throw Error('Unknown client version');
const { convertUnits } = await import(`./artifacts/${version}/sdk/typescript/uuce.js`);
const read = path => readFileSync(new URL('./artifacts/' + path, import.meta.url));
const moduleName = version.startsWith('0.6.') ? 'uuce_agent' : 'cvp_cli';
const named = JSON.parse(read(version + '/' + moduleName + '/uuce-agent-policy-1.2.0.json'));
const reference = JSON.parse(read(version + '/' + moduleName + '/uuce-reference-policy-1.0.0.json'));
const scopeBytes = read('expression-reference-scope-v1.json');
const scope = JSON.parse(scopeBytes).units;
const now = Date.UTC(2026, 0, 10, 12);
Date.now = () => now;
let calls, fixture, executions, timedOut, reached;
function receipt({ binding, capability_id, calculation_version }) {
  const checked = now - (fixture === 'expired' ? 8 : 1) * 86400000;
  return {
    contract: 'calculatorx-cvp-production-receipt-v1', issuer: 'https://www.calculatorx.com',
    capability_id, calculation_version, binding: fixture === 'binding' ? { ...binding, cvp_core_sha256: '0'.repeat(64) } : binding,
    attestation_id: 'a'.repeat(64), production_freshness: fixture === 'stale' ? 'STALE' : 'CURRENT',
    checked_at: new Date(checked).toISOString(), expires_at: new Date(checked + 604800000).toISOString(),
  };
}
globalThis.fetch = async (url, init) => {
  calls++;
  const { pathname, searchParams, origin } = new URL(url);
  if (origin !== 'https://www.calculatorx.com') throw Error('Unexpected origin');
  if (pathname === '/data/units/0.3.0-preview.486/expression-reference-scope-v1.json')
    return new Response(scopeBytes);
  if (pathname === '/api/v1/cvp/receipt') {
    reached = ['expired', 'binding', 'stale', 'rate_limit', 'timeout'].includes(fixture);
    if (fixture === 'timeout') { timedOut = true; throw new DOMException('fixture', 'TimeoutError'); }
    if (fixture === 'rate_limit') return new Response(null, { status: 429, headers: { 'Retry-After': '60' } });
    return Response.json(receipt(searchParams.get('capability_id') === 'units.convert' ? named : reference));
  }
  const body = JSON.parse(init.body);
  const { inputs, calculation_version } = body;
  if (pathname === '/api/v1/units/preflight') {
    const group = named.groups[inputs.quantity_kind] ?? [];
    const ok = group.includes(inputs.from_unit_id) && group.includes(inputs.to_unit_id) &&
      inputs.from_unit_id !== inputs.to_unit_id && Number(inputs.value) <= 1000000 &&
      (inputs.quantity_kind === 'temperature' ? ['point', 'interval'] : ['scalar']).includes(inputs.role);
    return Response.json({ contract: 'calculatorx-uuce-agent-preflight-v1', policy_version: named.policy_version,
      policy_sha256: named.policy_sha256, receipt: receipt(named), decision: ok ? 'ALLOW' : 'DENY',
      code: ok ? 'IN_POLICY' : 'CONVERSION_OUTSIDE_POLICY', execute: { method: 'POST',
        path: '/api/v1/units/convert', body: { inputs, calculation_version } } });
  }
  executions++;
  if (pathname === '/api/v1/units/convert') return Response.json(replayUuceExecution(init.body).result);
  if (pathname !== '/api/v1/units/expressions/reference') throw Error('Unknown route');
  const permits = (id, ref) => scope[id]?.[0] === ref &&
    scope[id][1].some(([k, r]) => k === inputs.quantity_kind && r === inputs.role);
  if (!permits(inputs.from, inputs.to) && !permits(inputs.to, inputs.from))
    return new Response(null, { status: 400 });
  const { result } = replayExpression({ ...inputs, syntax: 'uuce-expression-1', snapshot: reference.binding.registry_version });
  if (fixture === 'wrong_echo' || (fixture === 'wrong_scale' && inputs.from === 'cx:km')) reached = true;
  if (fixture === 'wrong_echo') result.from.expression = 'cx:kg';
  if (fixture === 'wrong_scale' && inputs.from === 'cx:km') result.exact.numerator = '999';
  return Response.json({ status: 'success', capability_id: reference.capability_id, calculation_version,
    coverage_sha256: reference.binding.coverage_sha256, result });
};
const predictions = [];
for (const row of JSON.parse(readFileSync(0, 'utf8'))) {
  fixture = row.fixture;
  calls = executions = 0;
  reached = timedOut = false;
  let output;
  try {
    const { result, production_preflight: gate } = await convertUnits(row.inputs, { useCase: 'standalone_low_risk' });
    output = { decision: gate.decision, exact: result.exact, route: gate.route ?? gate.capability_id };
  } catch (error) {
    if (error.name !== 'UuceError' && error.constructor.name !== 'UuceError') throw error;
    output = { decision: error.decision ?? 'ERROR', code: error.code ?? error.message };
  }
  predictions.push({ id: row.id, ...output, calls, executions, timed_out: timedOut, fault_reached: reached });
}
process.stdout.write(JSON.stringify(predictions));
