/** Application client for versioned CalculatorX UUCE preflight policies. */

import {amount, signedError} from './numbers.ts';
import extensions from '../../uuce_agent/uuce-reference-extensions-1.2.0.json' with { type: 'json' };
import commonPolicy from '../../uuce_agent/uuce-common-reference-1.0.0.json' with { type: 'json' };
import defaultPolicy from '../../uuce_agent/uuce-agent-policy-1.2.0.json' with { type: 'json' };

import referencePolicy from '../../uuce_agent/uuce-reference-policy-1.0.0.json' with { type: 'json' };

import { prepareConversion, stop, type Measurement, type Prepared } from './measurement.ts';
import scales from '../../uuce_agent/scales.json' with { type: 'json' };
import measurementRules from '../../uuce_agent/measurement.json' with { type: 'json' };

export { prepareConversion, type Measurement, type Prepared };
export { lookupUnit, type UnitMatch } from './catalog.ts';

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
      receipt.verification_status !== 'VERIFIED' ||
      receipt.production_freshness !== 'CURRENT' || !equal(receipt.binding, binding) ||
      typeof receipt.attestation_id !== 'string' || !sha256.test(receipt.attestation_id) ||
      !(checked <= now && now < expires) || expires - checked !== 7 * 24 * 60 * 60 * 1000) {
    throw new UuceError('Production receipt is expired, unavailable or differs from the trusted pins');
  }
}

/** Verify an optional detached signature on the original UTF-8 receipt bytes.
 * Supply an independently trusted Ed25519 public key (SPKI DER). This offline
 * check never authorizes execution or replaces the live preflight. */
export async function verifySignedReceipt(bytes: Uint8Array, signature: Uint8Array,
  trustedSpki: Uint8Array, expected: 'units.convert' | 'units.expressions') {
  if (!(bytes instanceof Uint8Array) || bytes.length > maxResponseBytes ||
      !(signature instanceof Uint8Array) || signature.length !== 64 ||
      !(trustedSpki instanceof Uint8Array) || trustedSpki.length > 1024 ||
      (expected !== capability && expected !== referencePolicy.capability_id))
    throw new UuceError('Invalid signed receipt parameters');
  // Take copies before the first await. Parse exactly the bytes verified.
  const body = new Uint8Array(bytes), sig = new Uint8Array(signature);
  try {
    const key = await crypto.subtle.importKey('spki', new Uint8Array(trustedSpki), 'Ed25519', false, ['verify']);
    if (!await crypto.subtle.verify('Ed25519', key, sig, body)) throw new UuceError('Receipt signature mismatch');
    const receipt: unknown = JSON.parse(new TextDecoder('utf-8', {fatal:true}).decode(body));
    if (!record(receipt)) throw new UuceError('Invalid signed receipt');
    verifyReceipt(receipt, expected === capability ? defaultPolicy.binding : referencePolicy.binding, expected);
    return {capability_id:expected, attestation_id:receipt.attestation_id as string,
      expires_at:receipt.expires_at as string, verification_scope:'offline_receipt_only' as const};
  } catch (error) {
    if (error instanceof UuceError) throw error;
    throw new UuceError('Cannot verify signed receipt');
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
    throw new UuceError('Conversion response differs from the approved version, binding or inputs');
  }
  const exact = result.exact;
  const powers = ['plane_angle', 'angular_velocity'].includes(inputs.quantity_kind) ? [-1, 0, 1] : [0];
  const numerator = inputs.quantity_kind === 'temperature' && inputs.role === 'point' ? /^-?[0-9]+(?![\s\S])/ : /^[0-9]+(?![\s\S])/;
  if (!record(exact) || typeof exact.pi_power !== 'number' || !powers.includes(exact.pi_power) ||
      typeof exact.numerator !== 'string' || !numerator.test(exact.numerator) ||
      typeof exact.denominator !== 'string' || !/^[1-9][0-9]*(?![\s\S])/.test(exact.denominator) ||
      typeof result.decimal !== 'string' || typeof result.binary64 !== 'number' ||
      !Number.isFinite(result.binary64) || result.binary64_status !== 'finite') {
    throw new UuceError('Invalid UUCE result for the approved scalar conversion');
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
  verifyArithmetic(inputs, result);
  verifyReceipt(receipt, binding);
  return {
    result,
    production_preflight: {
      arithmetic_check: 'local_transforms' as const,
      decision: 'ALLOW' as const, code: 'IN_POLICY', capability_id: capability, calculation_version: calculationVersion, ...policyPins,
      attestation_id: receipt.attestation_id as string, expires_at: receipt.expires_at as string,
    },
  };
}

export type AgentInput = Omit<UuceInputs, 'snapshot'> & {
  snapshot?: string; iu_reference?: string; arbitrary_unit_reference?: string;
};
export type AgentOptions = {
  requireLocalCheck?: boolean;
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
    permits: (unit: string, ref: string) => boolean, signed: boolean) {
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
  if (signed) {
    if (!temperature || ![from, to].every(uid => extensions.signed_temperatures.includes(uid))) return;
  } else if (temperature) {
    if ([from, to].includes('cx:K')) return;
    for (const [uid, other] of [[from, to], [to, from]]) {
      if (Object.hasOwn(extensions.offsets, uid) && !extensions.affine_partners.includes(other)) return;
    }
  }
  const a = factorIndex.get(from), b = factorIndex.get(to);
  if (a && b && a.ref === b.ref && a.kind === kind && b.kind === kind &&
      [from, to, a.ref].every(uid => permits(uid, a.ref))) return { route, policy, a, b } as const;
}

// Round once from the exact positive ratio, independently in decimal and binary.
// For roots, compare the squared midpoint instead of rounding a floating-point sqrt.
function projection(n: bigint, d: bigint, base: bigint, precision: number, root = false) {
  const radix = Number(base);
  let exponent = n.toString(radix).length - d.toString(radix).length;
  if (exponent >= 0 ? n < d * base ** BigInt(exponent) : n * base ** BigInt(-exponent) < d) exponent--;
  if (root) exponent = Math.floor(exponent / 2);
  if (base === 2n) exponent = Math.max(-1022, exponent);
  const shift = (precision - 1 - exponent) * (root ? 2 : 1);
  const top = shift >= 0 ? n * base ** BigInt(shift) : n;
  const bottom = shift >= 0 ? d : d * base ** BigInt(-shift);
  let digits = top / bottom;
  if (root && digits) {
    let above = 1n << BigInt(Math.ceil(digits.toString(2).length / 2));
    for (;;) {
      const next = (above + digits / above) >> 1n;
      if (next >= above) break;
      above = next;
    }
    digits = above;
  }
  const degree = root ? 2n : 1n;
  const distance = (top << degree) - bottom * (2n * digits + 1n) ** degree;
  if (distance > 0n || (distance === 0n && digits % 2n)) digits++;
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

// Direct reference transforms are pinned to the same registry as the scope.
// Load the larger table only when a direct reference is actually used.
async function directTransform(uid: string) {
  const { default: data } = await import('../../uuce_agent/reference-transforms.json', { with: { type: 'json' } });
  const index: Record<string, number> = data.index;
  if (data.runtime_scope_sha256 !== referencePolicy.binding.runtime_scope_sha256 || !Object.hasOwn(index, uid))
    throw new UuceError('Missing pinned reference transform', { code: 'LOCAL_CHECK_UNAVAILABLE' });
  return { row: data.factors[index[uid]], logs: data.logs };
}

function matchesDirect(result: ReferenceResult, input: AgentInput,
                       transform: Awaited<ReturnType<typeof directTransform>>, inverse: boolean) {
  const [a, b, twicePi, radical, ln2, ln3, ln10, shift, div] = transform.row;
  const [n0, d0] = decimalRatio(input.value);
  const degree = radical ? 2n : 1n;
  const amount = n0 ** degree, divisor = d0 ** degree;
  const offset = input.role === 'point' ? BigInt(shift) : 0n, base = BigInt(div);
  let n = inverse ? (amount * base - offset * divisor) * BigInt(b)
    : amount * BigInt(a) * base + offset * divisor * BigInt(b);
  let d = divisor * base * BigInt(inverse ? a : b);
  if (d < 0n) { n = -n; d = -d; }
  [n, d] = reduced(n, d);
  const direction = n ? (inverse ? -1 : 1) : 0;
  const pi = direction * Number(twicePi);
  const residual = pi % 2, power = (pi - residual) / 2;
  const root = Boolean(n && (radical || residual));
  if (residual && !radical) {
    n *= n < 0n ? -n : n;
    d *= d;
  }
  const expected: JsonObject = { numerator: String(n), denominator: String(d), pi_power: power };
  if (root) expected.square_root = true;
  if (residual) expected.radicand_pi_power = residual;
  const order = root ? 2 : 1;
  function applyConstant(text: string, exponent: number) {
    if (!exponent) return;
    const [top, bottom] = decimalRatio(text);
    n *= (exponent > 0 ? top : bottom) ** BigInt(Math.abs(exponent));
    d *= (exponent > 0 ? bottom : top) ** BigInt(Math.abs(exponent));
  }
  applyConstant(measurementRules.pi, power * order + residual);
  for (const [i, value] of [ln2, ln3, ln10].entries()) {
    const exponent = direction * Number(value);
    if (exponent) {
      expected[['ln2_power', 'ln3_power', 'ln10_power'][i]] = exponent;
      applyConstant(transform.logs[i], exponent * order);
    }
  }
  return equal(result.exact, expected) && matchesProjections(result, n, d, root);
}

async function convertReference(input: AgentInput, allowExtensions = false) {
  const { capability_id, calculation_version, binding } = referencePolicy;
  const { from_unit_id: from, to_unit_id: to, quantity_kind, value, role } = input;
  if (input.snapshot !== undefined && input.snapshot !== binding.registry_version)
    throw new UuceError('Unsupported reference snapshot', { code: 'SNAPSHOT_MISMATCH' });
  const signed = value.startsWith('-');
  if (signed && allowExtensions && amount(value) === value) {
    const code = signedError(value, from, to, quantity_kind, role);
    if (code) throw new UuceError('Signed temperature outside policy', {decision:'DENY', code});
  } else if (!decimal.test(value) || Number(value.split('.')[0]) > 1000000 ||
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
  const plan = allowExtensions ? await referencePlan(from, to, quantity_kind, role, permits, signed) : undefined;
  if (signed && !plan) throw new UuceError('No signed reference route', {decision:'DENY',code:'OUTSIDE_COVERAGE'});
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
  const local = Object.hasOwn(scales, from) && Object.hasOwn(scales, to);
  const inverse = !permits(from, to);
  const direct = plan ? undefined : await directTransform(inverse ? to : from);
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
  const arithmetic_check = local || !plan ? 'local_transforms' : 'reference_factors';
  const gate = { arithmetic_check, decision: 'ALLOW' as const, code: 'IN_POLICY', capability_id, calculation_version,
    attestation_id: receipt.attestation_id, expires_at: receipt.expires_at };
  if (!plan) {
    const result = await execute(from, to, original);
    if (!direct || !matchesDirect(result, input, direct, inverse))
      throw new UuceError('Reference result differs from the pinned transform', { code: 'RESULT_MISMATCH' });
    verifyReceipt(receipt, binding, capability_id);
    return { result, production_preflight: { ...gate, policy_version: '1.0.0', policy_sha256: binding.runtime_scope_sha256 } };
  }
  const { route, policy, a, b } = plan;
  const legs = [];
  const checks: [string, Factor][] = [[from, a]];
  if (route !== 'checked_identity') checks.push([to, b]);
  for (const [uid, factor] of checks) {
    if (route === 'temperature_reference' && uid === factor.ref) continue;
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
  if (local) verifyArithmetic(input, result);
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
  if (options.requireLocalCheck !== undefined && typeof options.requireLocalCheck !== 'boolean')
    throw new UuceError('requireLocalCheck must be boolean', { code: 'INVALID_INPUT' });
  const input = { ...source };
  if (input.quantity_kind === 'temperature' && (input.role == null || input.role === ''))
    throw new UuceError('Specify point for a temperature reading or interval for a difference',
      { decision: 'NEED_CONTEXT', code: 'CONTEXT_REQUIRED' });
  if (![input.value, input.from_unit_id, input.to_unit_id, input.quantity_kind, input.role].every(v => typeof v === 'string' && v) ||
      Object.values(input).some(v => typeof v !== 'string' || !v)) throw new UuceError('Invalid inputs', { code: 'INVALID_INPUT' });
  if (options.binding !== undefined || options.policy !== undefined) {
    if (equal(options.binding, referencePolicy.binding) && options.policy === undefined) return convertReference(input, false);
    const binding = options.binding === undefined ? options.policy?.binding : options.binding;
    if (typeof binding !== 'object' || binding === null || !('numerical_policy' in binding)) throw new UuceError('Invalid named binding', { code: 'INVALID_TRUST_PIN' });
    return convertNamed({ ...input, snapshot: input.snapshot ?? binding.registry_version }, { ...options, binding });
  }
  if (input.snapshot === undefined) {
    const value = amount(input.value);
    if (value === undefined) throw new UuceError('Value outside automatic policy', {decision:'DENY',code:'VALUE_OUTSIDE_POLICY'});
    input.value = value;
  }
  const groups: Record<string, string[]> = defaultPolicy.groups;
  const units = Object.hasOwn(groups, input.quantity_kind) ? groups[input.quantity_kind] : [];
  const roles = input.quantity_kind === 'temperature' ? ['point', 'interval'] : ['scalar'];
  const named = !input.value.startsWith('-') && input.from_unit_id !== input.to_unit_id && units.includes(input.from_unit_id) &&
    units.includes(input.to_unit_id) && roles.includes(input.role);
  const snapshot = input.snapshot ?? (named ? defaultPolicy.binding.registry_version : referencePolicy.binding.registry_version);
  if (snapshot === defaultPolicy.binding.registry_version)
    return convertNamed({ ...input, snapshot }, { ...options, binding: defaultPolicy.binding });
  return convertReference(input, input.snapshot === undefined);
}

function decimalRatio(text: string): Ratio {
  if (typeof text !== 'string' || text.length > 100 || !/^-?\d+(?:\.\d+)?(?:[eE][+-]?\d{1,3})?(?![\s\S])/.test(text))
    throw new UuceError('Invalid decimal', { code: 'RESULT_MISMATCH' });
  const [digits, exponent = '0'] = text.split(/[eE]/);
  const power = Number(exponent) - (digits.split('.')[1] ?? '').length;
  const n = BigInt(digits.replace('.', ''));
  return power >= 0 ? [n * 10n ** BigInt(power), 1n] : [n, 10n ** BigInt(-power)];
}

// Recompute all three projections locally, including offsets and symbolic pi.
function verifyArithmetic(input: AgentInput, result: UuceResult | ReferenceResult) {
  if (!matchesMeasurement(input, result))
    throw new UuceError('Result differs from the pinned transforms', { code: 'RESULT_MISMATCH' });
}

function matchesMeasurement(args: AgentInput, result: UuceResult | ReferenceResult) {
  const table: Record<string, string[]> = scales;
  if (!Object.hasOwn(table, args.from_unit_id) || !Object.hasOwn(table, args.to_unit_id)) return false;
  const [ref, a, b, p, x, y] = table[args.from_unit_id];
  const [other, c, d, q, u, v] = table[args.to_unit_id];
  if (ref !== other || result.binary64_status !== 'finite') return false;
  const [amount, div] = decimalRatio(args.value);
  let n = amount * BigInt(a), den = div * BigInt(b);
  if (args.role === 'point') {
    const common = BigInt(y) * BigInt(v);
    n = n * common + den * (BigInt(x) * BigInt(v) - BigInt(u) * BigInt(y));
    den *= common;
  }
  [n, den] = reduced(n * BigInt(d), den * BigInt(c));
  const power = n ? Number(p) - Number(q) : 0;
  if (!equal(result.exact, { numerator: String(n), denominator: String(den), pi_power: power })) return false;
  const [piN, piD] = decimalRatio(measurementRules.pi);
  if (power === 1) { n *= piN; den *= piD; }
  else if (power === -1) { n *= piD; den *= piN; }
  else if (power) return false;
  return matchesProjections(result, n, den, false);
}

function matchesProjections(result: UuceResult | ReferenceResult, n: bigint, den: bigint, root: boolean) {
  const [decimalN, decimalD] = decimalRatio(result.decimal);
  if (!n) return !decimalN && result.binary64 === 0 && result.binary64_status === 'finite';
  const magnitude = n < 0n ? -n : n, sign = n < 0n ? -1 : 1;
  const dec = projection(magnitude, den, 10n, 34, root), binary = projection(magnitude, den, 2n, 53, root);
  const shift = dec.exponent - 33;
  const value = sign * Number(binary.digits) * 2 ** (binary.exponent - 52);
  const status = !Number.isFinite(value) ? 'overflow' : value === 0 ? 'underflow' : 'finite';
  return decimalN * 10n ** BigInt(Math.max(0, -shift)) ===
      BigInt(sign) * dec.digits * decimalD * 10n ** BigInt(Math.max(0, shift)) &&
    result.binary64_status === status && result.binary64 === (status === 'finite' ? value : null);
}

/** One application call with explicit fields. A plan alone never authorizes output. */
export async function convertMeasurement(request: Measurement, options: Pick<AgentOptions, 'useCase'>) {
  if (options?.useCase !== 'standalone_low_risk') return stop('CONTEXT_REQUIRED');
  if (Object.keys(options).some(key => key !== 'useCase')) return stop('INVALID_INPUT');
  const plan = prepareConversion(request);
  if (plan.decision !== 'READY') return plan;
  try {
    const answer = await convertUnits(plan.inputs, { useCase: options.useCase });
    // convertReference has already checked the full direct transform or each
    // pinned factor and its reference sample. Repeat the small-table check
    // only when both units belong to that table.
    const local = [plan.inputs.from_unit_id, plan.inputs.to_unit_id].every(id => Object.hasOwn(scales,id));
    if ((local ? !matchesMeasurement(plan.inputs, answer.result)
         : answer.production_preflight.capability_id !== 'units.expressions'
           || !['local_transforms','reference_factors'].includes(answer.production_preflight.arithmetic_check)) ||
        !(Date.now() < timestamp(answer.production_preflight.expires_at))) return stop('UNVERIFIED');
    return { ...plan, ...answer, decision: 'COMPLETE' as const, next_action: 'return_result' as const };
  } catch (error) {
    return error instanceof UuceError ? stop(error.code ?? 'UNVERIFIED', error.retryAfter) : stop('UNVERIFIED');
  }
}
