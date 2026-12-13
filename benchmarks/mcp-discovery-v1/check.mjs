import assert from 'node:assert/strict';
import { setTimeout as pause } from 'node:timers/promises';
import queries from './queries.json' with { type: 'json' };

const endpoint = 'https://www.calculatorx.com/mcp';
const capabilities = ['units.convert', 'units.expressions'];
const filters = { verification_status: 'VERIFIED', production_freshness: 'CURRENT', limit: 5 };
const samples = Object.values(queries).flat();
assert.equal(samples.length, 48);
assert.equal(new Set(samples).size, samples.length);

async function call(name, args) {
  const response = await fetch(endpoint, {
    method: 'POST', redirect: 'error', signal: AbortSignal.timeout(30000),
    headers: {
      'Content-Type': 'application/json', Accept: 'application/json, text/event-stream',
      'MCP-Protocol-Version': '2026-07-28', 'Mcp-Method': 'tools/call', 'Mcp-Name': name,
    },
    body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name, arguments: args } }),
  });
  if (!response.ok) throw new Error(name + ' returned HTTP ' + response.status);
  const { error, result } = await response.json();
  if (error || result?.isError || !result?.structuredContent || result.structuredContent.ok === false) throw new Error(name + ' failed');
  return result.structuredContent;
}

const report = { started: new Date().toISOString(), endpoint, filters, inspections: [], searches: {} };
for (const capability_id of capabilities) {
  let prior;
  for (const detail_level of ['summary', 'full']) {
    const { capability: cap } = await call('inspect_capability', { capability_id, detail_level });
    assert.equal(cap.capability_id, capability_id);
    const gate = cap.agent_preflight;
    assert.equal(gate.cvp_reading_rules.current_status, 'cvp_status[capability_id]');
    assert.equal(gate.cvp_reading_rules.on_conflict, 'refuse');
    assert.deepEqual(gate.cvp_reading_rules.require,
      { verification_status: 'VERIFIED', production_freshness: 'CURRENT', unexpired_receipt: true });
    if (prior) assert.deepEqual(gate, prior);
    prior = gate;
    if (capability_id === 'units.expressions') {
      assert.ok(gate.client_extension?.client_version);
      assert.equal(gate.reference_extensions?.client_version, gate.client_extension.client_version);
    }
    report.inspections.push({ capability_id, detail_level, calculation_version: cap.calculation_version,
      client_version: gate.client_extension?.client_version });
  }
}
for (const [name, group] of Object.entries(queries)) {
  assert.equal(group.length, 24);
  const rows = [];
  for (const query of group) {
    const { results } = await call('search_capabilities', { ...filters, query });
    const ids = results.map(item => item.capability_id);
    const hit = capabilities.includes(ids[0]);
    rows.push({ query, ids, hit });
    await pause(250);
  }
  const hits = rows.filter(row => row.hit).length;
  report.searches[name] = { hits, total: rows.length, rows };
  if (hits < 22) process.exitCode = 1;
}
report.finished = new Date().toISOString();
console.log(JSON.stringify(report, null, 2));
