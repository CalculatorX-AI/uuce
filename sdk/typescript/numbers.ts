/** Exact decimal shift using digits only. Do not round a value across a policy limit. */
export function amount(raw: string): string | undefined {
  if (typeof raw !== 'string' || raw.length > 96) return;
  const match = /^([-−]?)(0|[1-9][0-9]*)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]{1,2}))?(?![\s\S])/.exec(raw);
  if (!match) return;
  const [, sign, whole, fraction = '', exponent] = match;
  let plain = raw.slice(sign.length);
  if (exponent !== undefined) {
    const digits = whole + fraction, split = whole.length + Number(exponent);
    const left = digits.slice(0, Math.max(0, split)).padEnd(Math.max(0, split), '0').replace(/^0+/, '') || '0';
    const right = ('0'.repeat(Math.max(0, -split)) + digits.slice(Math.max(0, split))).replace(/0+$/, '');
    plain = right ? left + '.' + right : left;
  }
  if (!/^(?:0|[1-9][0-9]{0,6})(?:\.[0-9]{1,12})?$/.test(plain)
      || Number(plain) > 1000000 || /^1000000\.[0-9]*[1-9]/.test(plain)) return;
  return sign && /[1-9]/.test(plain) ? '-' + plain : plain;
}

const floor: Record<string,bigint> = {'cx:degC':27315n, 'cx:degF':45967n, 'cx:K':0n};
export function signedError(value: string, source: string, target: string, kind: string, role: string) {
  if (!value.startsWith('-')) return;
  if (kind !== 'temperature' || source === target || !Object.hasOwn(floor,source) ||
      !Object.hasOwn(floor,target) || !['point','interval'].includes(role)) return 'VALUE_OUTSIDE_POLICY';
  const [whole, part = ''] = value.slice(1).split('.');
  if (role === 'point' && BigInt(whole+part)*100n > floor[source]*10n**BigInt(part.length))
    return 'BELOW_ABSOLUTE_ZERO';
}
