from uuce_agent import UuceError, convert_units

requests = [
    {"value": "1", "from_unit_id": "cx:m", "to_unit_id": "cx:ft_i",
     "quantity_kind": "length", "role": "scalar"},
    {"value": "20", "from_unit_id": "cx:degC", "to_unit_id": "cx:degF",
     "quantity_kind": "temperature"},
    {"value": "1", "from_unit_id": "cx:statoersted_chertov_nominal", "to_unit_id": "cx:A_m",
     "quantity_kind": "magnetic_field_strength", "role": "scalar"},
    {"value": "2", "from_unit_id": "cx:ly", "to_unit_id": "cx:m",
     "quantity_kind": "length", "role": "scalar"},
    {"value": "2", "from_unit_id": "cx:ly", "to_unit_id": "cx:km",
     "quantity_kind": "length", "role": "scalar"},
]

for request in requests:
    try:
        reply = convert_units(request, use_case="standalone_low_risk", require_local_check=True)
    except UuceError as error:
        if error.decision not in ("NEED_CONTEXT", "DENY"):
            raise
        print(error.decision, error.code, str(error))
        continue
    gate = reply["production_preflight"]
    print(gate["decision"], gate.get("route", gate["capability_id"]), gate["calculation_version"], reply["result"]["exact"])
