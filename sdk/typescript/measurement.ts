import {amount, signedError} from './numbers.ts';
import {covered, lookupUnit, unitRoles} from './catalog.ts';
/** Local, single-measurement binding. The caller owns the supplied fields. */
import vocabulary from '../../uuce_agent/phrases.json' with { type: 'json' };
import config from '../../uuce_agent/measurement.json' with { type: 'json' };

export type Measurement = {
  value: string;
  from: string;
  to: string;
  quantity_kind?: string;
  role?: 'scalar' | 'point' | 'interval';
  iu_reference?: string;
  arbitrary_unit_reference?: string;
};
export type Prepared = {
  decision: 'READY';
  next_action: 'execute';
  inputs: { value: string; from_unit_id: string; to_unit_id: string; quantity_kind: string; role: string;
    iu_reference?: string; arbitrary_unit_reference?: string };
  work_in_joules?: string[];
};
type Question = {
  decision: 'CLARIFY' | 'NEEDS_CONTEXT';
  next_action: 'ask_user';
  reason: string;
  question: string;
  choices?: string[];
  field?: 'from' | 'to';
  required_inputs?: string[];
};
export function stop(reason: string, retryAfter?: string) {
  return { decision: 'REFUSE' as const, reason, next_action: 'stop' as const,
    ...(retryAfter ? { retry_after: retryAfter } : {}) };
}

function ask(reason: keyof typeof config.questions, details: Pick<Question, 'choices' | 'field' | 'required_inputs'> = {}): Question {
  return { decision: details.required_inputs ? 'NEEDS_CONTEXT' : 'CLARIFY',
    reason, question: config.questions[reason], next_action: 'ask_user', ...details };
}

type Unit = { kind: string; id: string } | { choices: string[]; literal?: boolean };
function lexicon() {
  const names: [RegExp, Unit][] = [];
  const ids = new Map<string, Unit>();
  for (const [kind, rows] of Object.entries(vocabulary.units)) {
    for (const [uid, symbols, labels] of rows) {
      const unit = { kind, id: uid ? 'cx:' + uid : '' };
      if (uid) ids.set(unit.id, unit);
      if (symbols) names.push([new RegExp('^(?:' + symbols + ')$'), unit]);
      names.push([new RegExp('^(?:' + labels + ')$', 'i'), unit]);
    }
  }
  for (const [, labels, choices] of vocabulary.ambiguous) {
    names.push([new RegExp('^(?:' + labels + ')$', 'i'), { choices: (choices as string[]).map(id => 'cx:' + id) }]);
  }
  return { names, ids };
}
let cached: ReturnType<typeof lexicon>;
function lookup(token: string, kind?: string): Unit | undefined {
  const { names, ids } = cached ??= lexicon();
  const symbols: Record<string, string> = config.symbols;
  const uid = Object.hasOwn(symbols, token) ? symbols[token] : token;
  const unit = ids.get(uid) ?? (token.startsWith('cx:') ? undefined : names.find(([p]) => p.test(token))?.[1]);
  if (unit) {
    if ('id' in unit && unit.id && kind && unit.kind !== kind) {
      if (unitRoles(unit.id,kind).length) return {kind,id:unit.id};
      const choices = lookupUnit(token,kind);
      if (choices.length === 1) return {kind,id:choices[0].unit_id};
      if (choices.length) return {choices:choices.map(row => row.unit_id)};
    }
    return unit;
  }
  let rows = lookupUnit(token,kind);
  if (kind && !rows.length) rows = lookupUnit(token);
  if (rows.length > 1) return {choices:rows.map(r => r.unit_id), literal:true};
  if (rows.length) return {kind:rows[0].quantity_kind,id:rows[0].unit_id};
}

export function prepareConversion(request: Measurement): Prepared | Question | ReturnType<typeof stop> {
  if (!request || typeof request !== 'object' || Array.isArray(request) ||
      !['value', 'from', 'to'].every(k => Object.hasOwn(request, k)) ||
      !Object.entries(request).every(([k, v]) => ['value', 'from', 'to', 'quantity_kind', 'role','iu_reference','arbitrary_unit_reference'].includes(k)
        && typeof v === 'string' && v.trim() && Array.from(v).length <=
          (k === 'from' || k === 'to' ? 192 : k.endsWith('_reference') ? 128 : 96))) return stop('INVALID_INPUT');
  let role: string | undefined = request.role;
  const value = amount(request.value);
  if (value === undefined) return stop('VALUE_OUTSIDE_POLICY');
  const kind = request.quantity_kind === 'work' ? 'energy' : request.quantity_kind;
  const pair = [], work: string[] = [];
  for (const field of ['from', 'to'] as const) {
    const token = request[field].trim().replace(/\s+/g, ' ');
    let unit = lookup(token,kind);
    if (!unit) return ask('UNKNOWN_UNIT', { field });
    if ('choices' in unit && unit.literal && !kind) {
      const other = lookup(request[field === 'from' ? 'to' : 'from'].trim().replace(/\s+/g,' '));
      if (other && 'id' in other && other.id) {
        const same = unit.choices.filter(id => unitRoles(id,other.kind).length);
        if (same.length === 1) unit = {kind:other.kind,id:same[0]};
      }
    }
    if ('choices' in unit) return ask('UNIT_CONVENTION', { field, choices: [...unit.choices] });
    if (unit.kind === 'product') {
      if (!kind) return ask('WORK_OR_TORQUE', { choices: ['energy', 'torque'] });
      if (kind !== 'energy') return stop('DIFFERENT_KINDS');
      work.push(field);
      pair.push({ kind: 'energy', id: 'cx:J' });
    } else pair.push(unit);
  }
  const [source, target] = pair;
  const expanded = pair.some(u => (cached.ids.get(u.id) as {kind:string}|undefined)?.kind !== u.kind);
  const kinds = [source.kind, target.kind];
  if (kind && !kinds.includes(kind)) return ask('KIND_CONFLICT');
  if (source.kind !== target.kind) {
    if (kinds.includes('volume') && kinds.includes('mass')) return ask('DENSITY_REQUIRED', { required_inputs: ['density'] });
    if (kinds.includes('energy') && kinds.includes('power')) return ask('DURATION_REQUIRED', { required_inputs: ['duration'] });
    return stop('DIFFERENT_KINDS');
  }
  if (source.kind === 'temperature') {
    if (!role) return ask('TEMPERATURE_ROLE', { choices: ['point', 'interval'] });
    if (!['point', 'interval'].includes(role)) return stop('INVALID_ROLE');
  } else if (expanded) {
    const allowed = unitRoles(source.id,source.kind);
    role ??= allowed[0];
    if (!allowed.includes(role) || !unitRoles(target.id,target.kind).includes(role)) return stop('INVALID_ROLE');
  } else if (role && role !== 'scalar') return stop('INVALID_ROLE');
  const error = signedError(value, source.id, target.id, source.kind, role ?? 'scalar');
  if (error) return stop(error);
  const field = source.kind.startsWith('international_unit_activity') || source.kind === 'reciprocal_international_unit_activity'
    ? 'iu_reference' : ['arbitrary_unit','reciprocal_arbitrary_unit'].includes(source.kind) ? 'arbitrary_unit_reference' : undefined;
  for (const key of ['iu_reference','arbitrary_unit_reference'] as const) {
    const ref = request[key];
    if (ref !== undefined && (key !== field || ref.trim() !== ref || ref.length > 128 || /[\p{Cc}\p{Cs}]/u.test(ref)))
      return stop('INVALID_INPUT');
  }
  if (field && !request[field]) return ask('CONTEXT_REQUIRED', {required_inputs:[field]});
  if (expanded && !covered(source.id,target.id,source.kind,role ?? 'scalar')) return stop('OUTSIDE_COVERAGE');
  return { decision: 'READY', next_action: 'execute',
    inputs: { value, from_unit_id: source.id, to_unit_id: target.id, quantity_kind: source.kind, role: role ?? 'scalar',
      ...(field ? {[field]:request[field]} : {}) },
    ...(work.length ? { work_in_joules: work } : {}) };
}
