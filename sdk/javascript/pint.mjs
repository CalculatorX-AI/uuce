import profile from '../../uuce_agent/pint-0.26.2.json' with { type: 'json' };

// Translate complete Pint identifiers only in the explicitly selected source
// registry. The historical replay artifact remains byte-for-byte unchanged.
const canonical = text => text.replace(/[A-Za-z][A-Za-z0-9_]*/g,
  token => Object.hasOwn(profile.aliases, token) ? profile.aliases[token] : token)
  .replace(/\*\*(?=\s*[-+]?\d)/g, '^');
export function pintInput(request) {
  if (request?.syntax !== 'pint-0.26.2' || request.snapshot !== profile.snapshot ||
      ![request.from, request.to].every(s => typeof s === 'string' && s.length <= 160)) return request;
  const from = canonical(request.from), to = canonical(request.to);
  const pair = [from, to].map(s => Object.hasOwn(profile.direct, s.trim()) && profile.direct[s.trim()]);
  if (request.role === 'scalar' && pair.every(row => row && row[0] === request.quantity_kind))
    return {...request, syntax:'uuce-expression-1', from:pair[0][1], to:pair[1][1]};
  return from === request.from && to === request.to ? request : {...request, from, to};
}

export function sourceResult(request, input, result) {
  if (request === input || !result) return result;
  return {...result, syntax:request.syntax,
    source_adapter:{version:'1', syntax:input.syntax, from:input.from, to:input.to},
    from:{...result.from, expression:request.from}, to:{...result.to, expression:request.to}};
}
