import {pintInput, sourceResult} from './pint.mjs';

/** Bind an already loaded UUCE release to one snapshot. All inputs stay local. */
export function expressionRegistry(replayExpression, snapshot, syntax = 'uuce-expression-1') {
  return {
    convert(value, from, to, { quantityKind, role }) {
      const request = { value, from, to, quantity_kind: quantityKind, role, snapshot, syntax };
      const input = pintInput(request);
      const answer = replayExpression(input);
      if (request === input || !answer.result) return answer;
      return {...answer, result:sourceResult(request, input, answer.result)};
    },
  };
}

/** Defer loading the full expression registry until first use. Share concurrent loads. */
export function lazyExpressionRegistry(load, snapshot, syntax) {
  let pending;
  return {
    async convert(...args) {
      pending ??= Promise.resolve().then(load).then(module => {
        if (module.discovery?.snapshot?.version !== snapshot || typeof module.replayExpression !== 'function')
          throw new Error('Expression snapshot mismatch');
        return expressionRegistry(module.replayExpression, snapshot, syntax);
      }).catch(error => { pending = undefined; throw error; });
      return (await pending).convert(...args);
    },
  };
}

/** For registered IDs only. Supply an initialized native module, e.g. the
 * Node entry of @calculatorx/uuce-native. Never fall back to string parsing. */
export function lazyNativeRegistry(load, snapshot) {
  let pending;
  return {
    async convertExact(value, from, to, {quantityKind, role}) {
      pending ??= Promise.resolve().then(load).then(module => {
        if (typeof module.fullSnapshot !== 'function' || module.fullSnapshot() !== snapshot ||
            typeof module.convertExact !== 'function') throw new Error('Native snapshot mismatch');
        return module;
      }).catch(error => { pending = undefined; throw error; });
      const native = await pending;
      return native.convertExact({snapshot, value, from, to, quantity_kind:quantityKind, role});
    },
  };
}
