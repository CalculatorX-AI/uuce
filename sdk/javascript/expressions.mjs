/** Bind an already loaded UUCE release to one snapshot. All inputs stay local. */
export function expressionRegistry(replayExpression, snapshot, syntax = 'uuce-expression-1') {
  return {
    convert(value, from, to, { quantityKind, role }) {
      return replayExpression({ value, from, to, quantity_kind: quantityKind, role, snapshot, syntax });
    },
  };
}
