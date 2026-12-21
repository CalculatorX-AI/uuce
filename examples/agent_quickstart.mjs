import { convertUnits, UuceError } from '../sdk/typescript/uuce.ts';

const requests = [
  { value: '1', from_unit_id: 'cx:m', to_unit_id: 'cx:ft_i', quantity_kind: 'length', role: 'scalar' },
  { value: '20', from_unit_id: 'cx:degC', to_unit_id: 'cx:degF', quantity_kind: 'temperature' },
  { value: '1', from_unit_id: 'cx:statoersted_chertov_nominal', to_unit_id: 'cx:A_m',
    quantity_kind: 'magnetic_field_strength', role: 'scalar' },
  { value: '2', from_unit_id: 'cx:ly', to_unit_id: 'cx:m', quantity_kind: 'length', role: 'scalar' },
  { value: '2', from_unit_id: 'cx:ly', to_unit_id: 'cx:km', quantity_kind: 'length', role: 'scalar' },
];

for (const request of requests) {
  try {
    const reply = await convertUnits(request, { useCase: 'standalone_low_risk', requireLocalCheck: true });
    const gate = reply.production_preflight;
    console.log(gate.decision, gate.route ?? gate.capability_id, gate.calculation_version, reply.result.exact);
  } catch (error) {
    if (!(error instanceof UuceError) || !['NEED_CONTEXT', 'DENY'].includes(error.decision)) throw error;
    console.log(error.decision, error.code, error.message);
  }
}
