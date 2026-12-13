/** Application client for versioned CalculatorX UUCE preflight policies. */

import extensions from '../../uuce_agent/uuce-reference-extensions-1.1.0.json' with { type: 'json' };
import commonPolicy from '../../uuce_agent/uuce-common-reference-1.0.0.json' with { type: 'json' };
import defaultPolicy from '../../uuce_agent/uuce-agent-policy-1.2.0.json' with { type: 'json' };

import referencePolicy from '../../uuce_agent/uuce-reference-policy-1.0.0.json' with { type: 'json' };

const origin = 'https://www.calculatorx.com';
const capability = 'units.convert';
const calculationVersion = '0.1.1';
const legacyPolicyVersion = '1.0.0';
const expandedPolicyVersion = '1.1.0';
const conversionPath = '/api/v1/units/convert';
const maxResponseBytes = 256 * 1024;
const sha256 = /^[a-f0-9]{64}(?![\s\S])/;
const decimal = /^(?:0|[1-9][0-9]{0,6})(?:\.[0-9]{1,12})?(?![\s\S])/;

export interface UuceInputs {
  value: string;
  from_unit_id: string;
  to_unit_id: string;
  quantity_kind: string;
  role: string;
  snapshot: string;
}

export interface UuceBinding {
  profile: string;
  verification_revision: string;
  cvp_core_sha256: string;
  registry_version: string;
  definition_sha256: string;
  execution_projection_sha256: string;
  integrity_manifest_sha256: string;
  numerical_policy: string;
}

export interface UuceReferenceBinding extends Omit<UuceBinding, 'integrity_manifest_sha256' | 'numerical_policy'> {
  coverage_sha256: string;
  runtime_scope_sha256: string;
  expression_release_sha256: string;
}

export interface UuceExpandedPolicy {
  format: 'calculatorx-uuce-agent-client-pins-v1';
  capability_id: 'units.convert';
  calculation_version: '0.1.1';
  policy_version: '1.1.0' | '1.2.0';
  policy_sha256: string;
  binding: UuceBinding;
  groups: Record<string, string[]>;
}

type JsonObject = Record<string, unknown>;
type Decision = 'ALLOW' | 'DENY' | 'NEED_CONTEXT';
export interface UuceResult extends JsonObject {
  exact: { numerator: string; denominator: string; pi_power: -1 | 0 | 1 };
  decimal: string;
  binary64: number;
  binary64_status: 'finite';
}

export class UuceError extends Error {
  readonly code?: string;
  readonly decision?: Decision;
  readonly status?: number;
  readonly retryAfter?: string;

  constructor(message: string, details: { code?: string; decision?: Decision; status?: number; retryAfter?: string } = {}) {
    super(message);
    this.name = 'UuceError';
    Object.assign(this, details);
  }
}

const record = (value: unknown): value is JsonObject =>
  value !== null && typeof value === 'object' && !Array.isArray(value);

function equal(actual: unknown, expected: unknown, depth = 0): boolean {
  if (depth > 32) return false;
  if (actual === expected) return true;
  if (Array.isArray(actual) && Array.isArray(expected)) {
    return actual.length === expected.length && expected.every((value, index) => equal(actual[index], value, depth + 1));
  }
  return record(actual) && record(expected) && Object.keys(actual).length === Object.keys(expected).length &&
    Object.entries(expected).every(([key, value]) => Object.hasOwn(actual, key) && equal(actual[key], value, depth + 1));
}

async function requestJson(path: string, body?: JsonObject, scopeDigest?: string): Promise<JsonObject> {
  try {
    const response = await fetch(origin + path, {
      method: body ? 'POST' : 'GET',
      redirect: 'error',
      signal: AbortSignal.timeout(10000),
      headers: { Accept: 'application/json', ...(body ? { 'Content-Type': 'application/json' } : {}) },
      cache: 'no-store',
      body: body ? JSON.stringify(body) : undefined,
    });
    if (response.status !== 200 || !response.body) {
      await response.body?.cancel();
      throw new UuceError(`Unexpected HTTP ${response.status}`, {
        status: response.status,
        code: response.status === 429 ? 'RATE_LIMITED' : undefined,
        retryAfter: response.headers.get('Retry-After') ?? undefined,
      });
    }
    const reader = response.body.getReader();
    const chunks: Uint8Array[] = [];
    let size = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > (scopeDigest ? 4 * 1024 * 1024 : maxResponseBytes)) {
        await reader.cancel();
        throw new UuceError('UUCE response exceeds its size limit');
      }
      chunks.push(value);
    }
    const bytes = new Uint8Array(size);
    let offset = 0;
    for (const chunk of chunks) {
      bytes.set(chunk, offset);
      offset += chunk.byteLength;
    }
    if (scopeDigest) {
      const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
      if (Array.from(hash, n => n.toString(16).padStart(2, '0')).join('') !== scopeDigest)
        throw new UuceError('Pinned reference scope digest differs');
    }
    const data: unknown = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
    if (!record(data)) throw new UuceError('Expected a UUCE JSON object');
    return data;
  } catch (error) {
    if (error instanceof UuceError) throw error;
    throw new UuceError('Could not read the CalculatorX response');
  }
}

function timestamp(value: unknown): number {
  if (typeof value !== 'string') return NaN;
  const ms = Date.parse(value);
  return Number.isFinite(ms) && new Date(ms).toISOString() === value ? ms : NaN;
}

function verifyReceipt(receipt: JsonObject, binding: UuceBinding | UuceReferenceBinding, id: string = capability) {
  const checked = timestamp(receipt.checked_at);
  const expires = timestamp(receipt.expires_at);
  const now = Date.now();
  if (receipt.contract !== 'calculatorx-cvp-production-receipt-v1' || receipt.issuer !== origin ||
      receipt.capability_id !== id || receipt.calculation_version !== calculationVersion ||
      ('verification_status' in receipt && receipt.verification_status !== 'VERIFIED') ||
      receipt.production_freshness !== 'CURRENT' || !equal(receipt.binding, binding) ||
      typeof receipt.attestation_id !== 'string' || !sha256.test(receipt.attestation_id) ||
      !(checked <= now && now < expires) || expires - checked !== 7 * 24 * 60 * 60 * 1000) {
    throw new UuceError('Production receipt is expired, unavailable or differs from the trusted pins');
  }
}

type LegacyPolicy = Pick<UuceExpandedPolicy, 'format' | 'capability_id' | 'calculation_version' | 'binding'> & {
  policy_version: '1.0.0';
};

async function checkPolicy(policy: unknown, binding: UuceBinding) {
  if (!record(policy) || policy.format !== 'calculatorx-uuce-agent-client-pins-v1' ||
      policy.capability_id !== capability || policy.calculation_version !== calculationVersion ||
      !equal(policy.binding, binding)) {
    throw new UuceError('The trusted policy record differs from the calculation or receipt pins');
  }
  if (policy.policy_version === legacyPolicyVersion) {
    return { pins: { policy_version: legacyPolicyVersion }, groups: new Map([['length', ['cx:m', 'cx:ft_i']]]) };
  }
  if ((policy.policy_version !== expandedPolicyVersion && policy.policy_version !== defaultPolicy.policy_version) ||
      typeof policy.policy_sha256 !== 'string' || !sha256.test(policy.policy_sha256) || !record(policy.groups)) {
    throw new UuceError('Invalid trusted policy scope');
  }
  const digest = policy.policy_sha256;
  const entries: [string, string[]][] = [];
  for (const [kind, units] of Object.entries(policy.groups)) {
    if (!/^[a-z0-9][a-z0-9._-]{0,127}(?![\s\S])/.test(kind) || !Array.isArray(units) || units.length < 2 ||
        ![...units].every(id => typeof id === 'string' && /^cx:[A-Za-z0-9_.-]{1,124}(?![\s\S])/.test(id)) ||
        new Set(units).size !== units.length) {
      throw new UuceError('Invalid trusted policy unit group');
    }
    entries.push([kind, [...units]]);
  }
  entries.sort(([left], [right]) => left < right ? -1 : left > right ? 1 : 0);
  const bytes = new TextEncoder().encode(JSON.stringify(entries));
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
  const hex = Array.from(hash, byte => byte.toString(16).padStart(2, '0')).join('');
  if (!entries.length || hex !== digest) throw new UuceError('Trusted policy scope does not match its digest');
  return { pins: { policy_version: policy.policy_version, policy_sha256: digest }, groups: new Map(entries) };
}

function inPolicy(inputs: UuceInputs, binding: UuceBinding, groups: Map<string, string[]>, version: string) {
  const { from_unit_id: from, to_unit_id: to, quantity_kind: kind } = inputs;
  const units = groups.get(kind);
  const [whole, fraction = ''] = inputs.value.split('.');
  const roles = version === defaultPolicy.policy_version && kind === 'temperature' ? ['point', 'interval'] : ['scalar'];
  return from !== to && units?.includes(from) && units.includes(to) && roles.includes(inputs.role) &&
    inputs.snapshot === binding.registry_version && decimal.test(inputs.value) &&
    Number(whole) <= 1000000 && (whole !== '1000000' || !/[1-9]/.test(fraction));
}

function resultFor(response: JsonObject, binding: UuceBinding, inputs: UuceInputs) {
  const { verification, result } = response;
  if (response.status !== 'success' || response.capability_id !== capability ||
      response.calculation_version !== calculationVersion || !record(verification) ||
      verification.cvp !== 'verified' || verification.calculation_version !== calculationVersion ||
      verification.verification_revision !== binding.verification_revision ||
      verification.evidence_digest !== binding.cvp_core_sha256 ||
      verification.execution_projection_sha256 !== binding.execution_projection_sha256 ||
      !record(result) || !equal(result.snapshot, {
        version: binding.registry_version, content_digest: binding.definition_sha256,
        execution_projection_sha256: binding.execution_projection_sha256,
        integrity_manifest_sha256: binding.integrity_manifest_sha256,
      }) || result.numerical_policy !== binding.numerical_policy ||
      !equal(result.input, { value: inputs.value, quantity_kind: inputs.quantity_kind, role: inputs.role }) ||
      !record(result.from) || result.from.unit_id !== inputs.from_unit_id ||
      !record(result.to) || result.to.unit_id !== inputs.to_unit_id) {
    throw new UuceError('Conversion response differs from the approved version, binding or inputs', { decision: 'ALLOW' });
  }
  const exact = result.exact;
  const powers = ['plane_angle', 'angular_velocity'].includes(inputs.quantity_kind) ? [-1, 0, 1] : [0];
  const numerator = inputs.quantity_kind === 'temperature' && inputs.role === 'point' ? /^-?[0-9]+(?![\s\S])/ : /^[0-9]+(?![\s\S])/;
  if (!record(exact) || typeof exact.pi_power !== 'number' || !powers.includes(exact.pi_power) ||
      typeof exact.numerator !== 'string' || !numerator.test(exact.numerator) ||
      typeof exact.denominator !== 'string' || !/^[1-9][0-9]*(?![\s\S])/.test(exact.denominator) ||
      typeof result.decimal !== 'string' || typeof result.binary64 !== 'number' ||
      !Number.isFinite(result.binary64) || result.binary64_status !== 'finite') {
    throw new UuceError('Invalid UUCE result for the approved scalar conversion', { decision: 'ALLOW' });
  }
  return result as UuceResult;
}

async function convertNamed(source: UuceInputs, options: {
  binding: UuceBinding; useCase: 'standalone_low_risk'; policy?: UuceExpandedPolicy | LegacyPolicy;
}) {
  const useCase = options?.useCase;
  if (useCase !== 'standalone_low_risk') {
    throw new UuceError('Confirm standalone_low_risk before requesting a conversion', {
      code: 'CONTEXT_REQUIRED', decision: 'NEED_CONTEXT',
    });
  }
  const inputs = { ...source };
  const binding = { ...options.binding };
  const bindingFields = ['profile', 'verification_revision', 'cvp_core_sha256', 'registry_version',
    'definition_sha256', 'execution_projection_sha256', 'integrity_manifest_sha256', 'numerical_policy'];
  const pins: JsonObject = { ...binding };
  if (Object.keys(binding).length !== bindingFields.length || !bindingFields.every(key =>
    typeof pins[key] === 'string' && pins[key] && (!key.endsWith('_sha256') || sha256.test(pins[key] as string)))) {
    throw new UuceError('Supply a complete, independently trusted UUCE binding', { code: 'INVALID_TRUST_PIN' });
  }
  const inputFields: (keyof UuceInputs)[] = ['value', 'from_unit_id', 'to_unit_id', 'quantity_kind', 'role', 'snapshot'];
  if (Object.keys(inputs).length !== inputFields.length ||
      !inputFields.every(key => typeof inputs[key] === 'string' && inputs[key])) {
    throw new UuceError('Supply explicit unit IDs, decimal text, quantity kind, role and snapshot', { code: 'INVALID_INPUT' });
  }
  const { pins: policyPins, groups } = await checkPolicy(options.policy === undefined ? defaultPolicy : options.policy, binding);
  const query = new URLSearchParams({ capability_id: capability, calculation_version: calculationVersion });
  const receipt = await requestJson('/api/v1/cvp/receipt?' + query);
  verifyReceipt(receipt, binding);
  const envelope = { calculation_version: calculationVersion, inputs };
  const approval = await requestJson('/api/v1/units/preflight', {
    ...envelope, ...policyPins, trust: binding, context: { use_case: useCase },
  });
  if (approval.contract !== 'calculatorx-uuce-agent-preflight-v1' ||
      Object.entries(policyPins).some(([key, pin]) => approval[key] !== pin)) {
    throw new UuceError('Production preflight contract or policy pins differ');
  }
  if (approval.decision === 'DENY' || approval.decision === 'NEED_CONTEXT') {
    throw new UuceError(`Production preflight returned ${approval.decision}`, {
      decision: approval.decision, code: typeof approval.code === 'string' ? approval.code : undefined,
    });
  }
  if (approval.decision !== 'ALLOW' || approval.code !== 'IN_POLICY' || !inPolicy(inputs, binding, groups, policyPins.policy_version) ||
      !equal(approval.receipt, receipt) ||
      !equal(approval.execute, { method: 'POST', path: conversionPath, body: envelope })) {
    throw new UuceError('Production approval differs from the pinned policy, receipt or request');
  }
  verifyReceipt(receipt, binding);
  const result = resultFor(await requestJson(conversionPath, envelope), binding, inputs);
  return {
    result,
    production_preflight: {
      decision: 'ALLOW' as const, code: 'IN_POLICY', capability_id: capability, calculation_version: calculationVersion, ...policyPins,
      attestation_id: receipt.attestation_id as string, expires_at: receipt.expires_at as string,
    },
  };
}

export type AgentInput = Omit<UuceInputs, 'snapshot'> & {
  snapshot?: string; iu_reference?: string; arbitrary_unit_reference?: string;
};
export type AgentOptions = {
  useCase: 'standalone_low_risk'; binding?: UuceBinding | UuceReferenceBinding;
  policy?: UuceExpandedPolicy | LegacyPolicy;
};

let scopeRequest: Promise<JsonObject> | undefined;
function referenceScope(): Promise<JsonObject> {
  const pins = referencePolicy.binding;
  scopeRequest ??= requestJson(`/data/units/${pins.registry_version}/expression-reference-scope-v1.json`,
    undefined, pins.runtime_scope_sha256).then(scope => {
    if (scope.coverage_sha256 !== pins.coverage_sha256 || !record(scope.units))
      throw new UuceError('Invalid pinned expression reference scope');
    return scope.units;
  }).catch(error => { scopeRequest = undefined; throw error; });
  return scopeRequest;
}

interface ReferenceResult extends JsonObject {
  exact: { numerator: string; denominator: string; pi_power: number } & JsonObject;
  decimal: string;
  binary64: number | null;
  binary64_status: 'finite' | 'underflow' | 'overflow';
}

type Factor = { ref: string; kind: string; numerator: string; denominator: string };
const indexes = new Map<typeof commonPolicy | typeof extensions, Map<string, Factor>>();
async function referencePlan(from: string, to: string, kind: string, role: string,
    permits: (unit: string, ref: string) => boolean) {
  const temperature = kind === 'temperature';
  if (temperature ? (from === to || !['point', 'interval'].includes(role)) : role !== 'scalar') return;
  const route = temperature ? 'temperature_reference' : from === to ? 'checked_identity' : 'common_reference';
  const policy = route === 'common_reference' ? commonPolicy : extensions;
  let factorIndex = indexes.get(policy);
  if (!factorIndex) {
    const { policy_sha256, ...payload } = policy;
    const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(JSON.stringify(payload)));
    const hash = Array.from(new Uint8Array(digest), n => n.toString(16).padStart(2, '0')).join('');
    if (hash !== policy_sha256 || payload.runtime_scope_sha256 !== referencePolicy.binding.runtime_scope_sha256)
      throw new UuceError('Reference factor policy differs from the pinned scope');
    factorIndex = new Map(payload.rows.map(([uid, ref, kind, numerator, denominator]) =>
      [uid, { ref, kind, numerator, denominator }]));
    indexes.set(policy, factorIndex);
  }
  if (temperature) {
    for (const [uid, other] of [[from, to], [to, from]]) {
      if (Object.hasOwn(extensions.offsets, uid) && !extensions.affine_partners.includes(other)) return;
    }
  }
  const a = factorIndex.get(from), b = factorIndex.get(to);
  if (a && b && a.ref === b.ref && a.kind === kind && b.kind === kind &&
      [from, to, a.ref].every(uid => permits(uid, a.ref))) return { route, policy, a, b } as const;
}

// Round once from the exact positive ratio, independently in decimal and binary.
// The policy caps each factor at 100 digits so a nonzero result is always normal.
function projection(n: bigint, d: bigint, base: bigint, precision: number) {
  const radix = Number(base);
  let exponent = n.toString(radix).length - d.toString(radix).length;
  if (exponent >= 0 ? n < d * base ** BigInt(exponent) : n * base ** BigInt(-exponent) < d) exponent--;
  const shift = precision - 1 - exponent;
  const top = shift >= 0 ? n * base ** BigInt(shift) : n;
  const bottom = shift >= 0 ? d : d * base ** BigInt(-shift);
  let digits = top / bottom;
  const twice = 2n * (top % bottom);
  if (twice > bottom || (twice === bottom && digits % 2n)) digits++;
  if (digits === base ** BigInt(precision)) { digits /= base; exponent++; }
  return { digits, exponent };
}

type Ratio = [bigint, bigint];
function reduced(n: bigint, d: bigint): Ratio {
  let x = n < 0n ? -n : n, y = d;
  while (y) [x, y] = [y, x % y];
  return [n / x, d / x];
}

function applyFactor([n, d]: Ratio, factor: Factor, uid: string, role: string, inverse = false): Ratio {
  const shifts: Record<string, string[]> = extensions.offsets;
  const [offset, div] = (role === 'point' && Object.hasOwn(shifts, uid) ? shifts[uid] : ['0', '1']).map(BigInt);
  const a = BigInt(factor.numerator), b = BigInt(factor.denominator);
  return inverse ? reduced((n * div - d * offset) * b, d * div * a)
    : reduced(n * a * div + offset * d * b, d * b * div);
}

function commonValue(value: string, a: Factor, b: Factor, from: string, to: string, role: string) {
  const [whole, fraction = ''] = value.split('.');
  const ref = applyFactor([BigInt(whole + fraction), 10n ** BigInt(fraction.length)], a, from, role);
  const [n, d] = applyFactor(ref, b, to, role, true);
  const exact = { numerator: String(n), denominator: String(d), pi_power: 0 };
  if (!n) return { exact, decimal: '0', binary64: 0 };
  const magnitude = n < 0n ? -n : n;
  const dec = projection(magnitude, d, 10n, 34), binary = projection(magnitude, d, 2n, 53);
  const text = String(dec.digits).replace(/0+$/, '');
  const decimal = (n < 0n ? '-' : '') + text[0] + (text.length > 1 ? '.' + text.slice(1) : '') + 'e' + dec.exponent;
  return { exact, decimal, binary64: (n < 0n ? -1 : 1) * Number(binary.digits) * 2 ** (binary.exponent - 52) };
}

async function convertReference(input: AgentInput, allowExtensions = false) {
  const { capability_id, calculation_version, binding } = referencePolicy;
  const { from_unit_id: from, to_unit_id: to, quantity_kind, value, role } = input;
  if (input.snapshot !== undefined && input.snapshot !== binding.registry_version)
    throw new UuceError('Unsupported reference snapshot', { code: 'SNAPSHOT_MISMATCH' });
  if (!decimal.test(value) || Number(value.split('.')[0]) > 1000000 ||
      (value.split('.')[0] === '1000000' && /[1-9]/.test(value.split('.')[1] ?? '')))
    throw new UuceError('Value outside automatic policy', { decision: 'DENY', code: 'VALUE_OUTSIDE_POLICY' });

  let field: 'iu_reference' | 'arbitrary_unit_reference' | undefined;
  if (quantity_kind.startsWith('international_unit_activity') || quantity_kind === 'reciprocal_international_unit_activity')
    field = 'iu_reference';
  if (['arbitrary_unit', 'reciprocal_arbitrary_unit'].includes(quantity_kind)) field = 'arbitrary_unit_reference';
  if (!Object.keys(input).every(k => k === field ||
      ['value', 'quantity_kind', 'role', 'from_unit_id', 'to_unit_id', 'snapshot'].includes(k)))
    throw new UuceError('Unexpected reference context', { code: 'INVALID_INPUT' });
  const reference = field && input[field];
  if (field && (!reference || reference.length > 128 || reference.trim() !== reference || /[\p{Cc}\p{Cs}]/u.test(reference)))
    throw new UuceError(`Supply ${field}`, { decision: 'NEED_CONTEXT', code: 'CONTEXT_REQUIRED' });
  const scope = await referenceScope();
  const permits = (unit: string, target: string) => {
    const row = scope[unit];
    return Object.hasOwn(scope, unit) && Array.isArray(row) && row[0] === target && Array.isArray(row[1]) &&
      row[1].some((pair: unknown) => equal(pair, [quantity_kind, role]));
  };
  const plan = allowExtensions ? await referencePlan(from, to, quantity_kind, role, permits) : undefined;
  if (!plan && !permits(from, to) && !permits(to, from)) {
    const reasons: Record<string, string> = referencePolicy.deferred_reasons;
    const deferred = [from, to].find(unit => Object.hasOwn(reasons, unit));
    let message = 'No direct reference conversion covers this pair, quantity kind and role.';
    if (deferred) {
      message = reasons[deferred];
    } else {
      for (const unit of new Set([from, to])) {
        const row = scope[unit];
        if (Array.isArray(row) && permits(unit, row[0]))
          message += ` The listed reference for ${unit} is ${row[0]}.`;
      }
    }
    throw new UuceError(message, { decision: 'DENY', code: 'OUTSIDE_COVERAGE' });
  }
  const receipt = await requestJson('/api/v1/cvp/receipt?' + new URLSearchParams({ capability_id, calculation_version }));
  verifyReceipt(receipt, binding, capability_id);
  const original = { quantity_kind, role, value };
  async function execute(from: string, to: string, echo: typeof original) {
    verifyReceipt(receipt, binding, capability_id);
    const response = await requestJson('/api/v1/units/expressions/reference', { calculation_version,
      inputs: { ...echo, from, to, ...(field && { [field]: reference }) } });
    const result = response.result;
    if (response.status !== 'success' || response.capability_id !== capability_id ||
        response.calculation_version !== calculation_version || response.coverage_sha256 !== binding.coverage_sha256 ||
        !record(result) || result.syntax !== 'uuce-expression-1' || !equal(result.input, echo) ||
        !equal(result.snapshot, { version: binding.registry_version, content_digest: binding.definition_sha256 }) ||
        !record(result.from) || result.from.expression !== from || !record(result.to) || result.to.expression !== to ||
        (field && result[field] !== reference)) throw new UuceError('Reference conversion differs from the approved request or snapshot');
    const exact = result.exact;
    if (!record(exact) || typeof exact.numerator !== 'string' || !/^-?[0-9]+(?![\s\S])/.test(exact.numerator) ||
        typeof exact.denominator !== 'string' || !/^[1-9][0-9]*(?![\s\S])/.test(exact.denominator) ||
        !Number.isSafeInteger(exact.pi_power) || typeof result.decimal !== 'string' ||
        !(result.binary64_status === 'finite' && Number.isFinite(result.binary64) ||
          result.binary64 === null && (result.binary64_status === 'overflow' || result.binary64_status === 'underflow')))
      throw new UuceError('Invalid reference result');
    verifyReceipt(receipt, binding, capability_id);
    return result as ReferenceResult;
  }
  const gate = { decision: 'ALLOW' as const, code: 'IN_POLICY', capability_id, calculation_version,
    attestation_id: receipt.attestation_id, expires_at: receipt.expires_at };
  if (!plan) {
    const result = await execute(from, to, original);
    return { result, production_preflight: { ...gate, policy_version: '1.0.0', policy_sha256: binding.runtime_scope_sha256 } };
  }
  const { route, policy, a, b } = plan;
  const legs = [];
  const checks: [string, Factor][] = [[from, a]];
  if (route !== 'checked_identity') checks.push([to, b]);
  for (const [uid, factor] of checks) {
    const shifted = role === 'point' && Object.hasOwn(extensions.offsets, uid);
    for (const sample of shifted ? ['0', '1'] : ['1']) {
      const result = await execute(uid, factor.ref, { ...original, value: sample });
      const [n, d] = applyFactor([BigInt(sample), 1n], factor, uid, role);
      const exact = { numerator: String(n), denominator: String(d), pi_power: 0 };
      if (!equal(result.exact, exact)) throw new UuceError('Reference factor differs from the pinned linear scale or offset');
      legs.push({ from: uid, to: factor.ref, value: sample, exact });
    }
  }
  const result: ReferenceResult = {
    syntax: 'uuce-expression-1', snapshot: { version: binding.registry_version, content_digest: binding.definition_sha256 },
    input: original, from: { expression: from }, to: { expression: to },
    ...commonValue(value, a, b, from, to, role), binary64_status: 'finite',
  };
  verifyReceipt(receipt, binding, capability_id);
  return { result, production_preflight: { ...gate, route,
    verification_scope: 'reference_legs_only' as const, reference_unit_id: a.ref, legs,
    policy_version: policy.policy_version, policy_sha256: policy.policy_sha256,
    runtime_scope_sha256: policy.runtime_scope_sha256 } };
}

export function convertUnits(input: UuceInputs, options: AgentOptions & { binding: UuceBinding }): ReturnType<typeof convertNamed>;
export function convertUnits(input: AgentInput, options: AgentOptions): Promise<
  Awaited<ReturnType<typeof convertNamed>> | Awaited<ReturnType<typeof convertReference>>>;
export async function convertUnits(source: AgentInput, options: AgentOptions) {
  if (options?.useCase !== 'standalone_low_risk')
    throw new UuceError('Confirm standalone_low_risk', { decision: 'NEED_CONTEXT', code: 'CONTEXT_REQUIRED' });
  const input = { ...source };
  if (input.quantity_kind === 'temperature' && (input.role == null || input.role === ''))
    throw new UuceError('Specify point for a temperature reading or interval for a difference',
      { decision: 'NEED_CONTEXT', code: 'CONTEXT_REQUIRED' });
  if (![input.value, input.from_unit_id, input.to_unit_id, input.quantity_kind, input.role].every(v => typeof v === 'string' && v) ||
      Object.values(input).some(v => typeof v !== 'string' || !v)) throw new UuceError('Invalid inputs', { code: 'INVALID_INPUT' });
  if (options.binding !== undefined || options.policy !== undefined) {
    if (equal(options.binding, referencePolicy.binding) && options.policy === undefined) return convertReference(input);
    const binding = options.binding === undefined ? options.policy?.binding : options.binding;
    if (typeof binding !== 'object' || binding === null || !('numerical_policy' in binding)) throw new UuceError('Invalid named binding', { code: 'INVALID_TRUST_PIN' });
    return convertNamed({ ...input, snapshot: input.snapshot ?? binding.registry_version }, { ...options, binding });
  }
  const groups: Record<string, string[]> = defaultPolicy.groups;
  const units = Object.hasOwn(groups, input.quantity_kind) ? groups[input.quantity_kind] : [];
  const roles = input.quantity_kind === 'temperature' ? ['point', 'interval'] : ['scalar'];
  const named = input.from_unit_id !== input.to_unit_id && units.includes(input.from_unit_id) &&
    units.includes(input.to_unit_id) && roles.includes(input.role);
  const snapshot = input.snapshot ?? (named ? defaultPolicy.binding.registry_version : referencePolicy.binding.registry_version);
  if (snapshot === defaultPolicy.binding.registry_version)
    return convertNamed({ ...input, snapshot }, { ...options, binding: defaultPolicy.binding });
  return convertReference(input, input.snapshot === undefined);
}
