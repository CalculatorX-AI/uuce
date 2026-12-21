/** Directory literals are data. Do not compile them as token patterns. */
import vocabulary from '../../uuce_agent/vocabulary.json' with { type: 'json' };
import labels from '../../uuce_agent/directory-names.json' with { type: 'json' };
import terms from '../../uuce_agent/directory-terms.json' with { type: 'json' };
import named from '../../uuce_agent/uuce-agent-policy-1.2.0.json' with { type: 'json' };
import common from '../../uuce_agent/uuce-common-reference-1.0.0.json' with { type: 'json' };
import extensions from '../../uuce_agent/uuce-reference-extensions-1.2.0.json' with { type: 'json' };

export interface UnitMatch {
  unit_id: string; symbol: string; name: string; code: string; slug: string;
  zh: string; zh_status: string; zh_aliases: string[]; coefficient_basis: string;
  aliases: string[]; usage_status: string; quantity_kind: string; roles: string[];
  additional_bindings: string[][]; reference_unit_id: string | null;
}

type RecordRow = {kind:string; row:string[]};
const roles: Record<string,string[]> = vocabulary.roles;
const extra: Record<string,string[][]> = vocabulary.additional_bindings;
const units: Record<string,string[][]> = vocabulary.units;
const basis: Record<string,string> = vocabulary.coefficient_basis;
type Label = [suffix:string, name:string, zh:string, current:boolean, ...note:string[]];
const localized = new Map((labels as Label[]).map(row => ['cx:'+row[0],row]));
let directory: Map<string,RecordRow>;
let index: {exact: Map<string,string[]>; names: Map<string,string[]>};

function records() {
  if (!directory) {
    directory = new Map();
    for (const [kind, group] of Object.entries(units))
      for (const row of group) directory.set('cx:'+row[0], {kind,row});
  }
  return directory;
}
function normalized(text:string) {
  return text.trim().replace(/\s+/g, ' ');
}
function nameKey(text:string) {
  return normalized(text.normalize('NFC')).replaceAll('（','(').replaceAll('）',')').toLowerCase();
}

function spellings() {
  if (!index) {
    const exact = new Map<string,string[]>(), names = new Map<string,string[]>();
    const add = (table:Map<string,string[]>, key:string, uid:string) => {
      const ids = table.get(key);
      if (ids) ids.push(uid);
      else table.set(key,[uid]);
    };
    for (const [uid,{row}] of records()) {
      for (const key of new Set([...row.slice(1,5), ...row.slice(7)].map(normalized)))
        add(exact, key, uid);
      const name = normalized(row[2]);
      if (Array.from(name).length >= 4) add(names, name.toLowerCase(), uid);
    }
    for (const [uid,row] of localized) {
      for (const word of [row[2], ...row.slice(5) as string[]]) add(names,nameKey(word),uid);
    }
    for (const [words, choices] of Object.entries(terms.directoryChoices))
      for (const word of words.split('|'))
        for (const suffix of choices) add(names,nameKey(word),'cx:'+suffix);
    for (const [word, choices] of Object.entries(vocabulary.reviewed_aliases))
      for (const uid of [...names.get(word) ?? [], ...choices]) add(exact,word,uid);
    for (const [symbol, choices] of Object.entries(terms.symbols))
      exact.set(symbol, choices.map(suffix => 'cx:'+suffix));
    index = {exact, names};
  }
  return index;
}

export function unitRoles(uid:string, kind:string) {
  const entry = records().get(uid);
  if (!entry) return [];
  if (entry.kind === kind) return roles[kind];
  return (extra[uid] ?? []).filter(([k]) => k === kind).map(([,role]) => role);
}

/** List matches without selecting a route or authorizing execution. */
export function lookupUnit(text:string, quantityKind?:string): UnitMatch[] {
  if (typeof text !== 'string' || Array.from(text).length > 192) return [];
  const token = normalized(text);
  const ids = token.startsWith('cx:') ? [token] :
    spellings().exact.get(token) ?? spellings().names.get(nameKey(token)) ?? [];
  const result: UnitMatch[] = [];
  for (const uid of new Set(ids)) {
    const entry = records().get(uid);
    if (!entry) continue;
    const kind = quantityKind ?? entry.kind, row = entry.row;
    const [,,zh,,status,...zh_aliases] = localized.get(uid)!;
    const slots = unitRoles(uid, kind);
    if (slots.length) result.push({unit_id:uid, symbol:row[1], name:row[2], code:row[3], slug:row[4],
      zh, zh_status:status ?? (/[a-zA-Z]/.test(zh) ? 'mixed' : 'composed'), zh_aliases,
      coefficient_basis:basis[uid] ?? 'unclassified',
      aliases:row.slice(7), usage_status:row[6], quantity_kind:kind, roles:[...slots],
      additional_bindings:(extra[uid] ?? []).map(pair => [...pair]), reference_unit_id:row[5] || null});
  }
  return result;
}

const factors = new Map<string[][],Map<string,string[]>>();
function factorTable(rows:string[][]) {
  let table = factors.get(rows);
  if (!table) {
    table = new Map(rows.map(row => [row[0],row]));
    factors.set(rows,table);
  }
  return table;
}

/** A lookup never extends the set of eligible direct or sampled reference legs. */
export function covered(from:string, to:string, kind:string, role:string) {
  const groups: Record<string,string[]> = named.groups;
  if (from !== to && Object.hasOwn(groups, kind) && [from,to].every(uid => groups[kind].includes(uid))
      && (kind === 'temperature' ? ['point','interval'] : ['scalar']).includes(role)) return true;
  const permits = (uid:string, ref:string) =>
    records().get(uid)?.row[5] === ref && unitRoles(uid,kind).includes(role);
  if (permits(from,to) || permits(to,from)) return true;
  if (kind === 'temperature') {
    if (from === to || [from,to].includes('cx:K')) return false;
    for (const [uid,other] of [[from,to],[to,from]])
      if (Object.hasOwn(extensions.offsets, uid) && !extensions.affine_partners.includes(other)) return false;
  } else if (role !== 'scalar') return false;
  const table = factorTable(kind === 'temperature' || from === to ? extensions.rows : common.rows);
  const a = table.get(from), b = table.get(to);
  return !!a && !!b && a[1] === b[1] && a[2] === kind && b[2] === kind
    && [from,to,a[1]].every(uid => permits(uid,a[1]));
}
