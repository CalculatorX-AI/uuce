# UUCE integrations

Use [Verified Host](verified-host/README.md) for a single conversational request.
Use [unit_arrays.py](unit_arrays.py) for offline arrays with known provenance.
The adapter is optional and runs separately from the Agent SDK and Host wheels.

## Import a labeled array

The caller supplies the exact library profile and spelling used to store the data.
A source profile describes the original default unit registry. Confirm custom definitions
before importing. Unknown profiles, spellings and target IDs fail closed.
The adapter uses UUCE definitions, so approximate constants in the original library
can produce small differences. For example, the US liquid gallon is 3.785411784 L.

| Source profile | Selected spellings and meaning |
|---|---|
| `pint-0.26.2` | `m/h` metres per hour, `t` tonne, `ton` US short ton, `F` farad, `delta_degF` interval |
| `unyt-3.2.0` | `hr` hour, `gal_US` US liquid gallon, `gal_UK` imperial gallon |
| `astropy-8.0.3` with imperial enabled | `gallon` US liquid gallon, `deg_F` temperature point, `kW h` energy |
| `mathjs-15.3.0` | `gal` US liquid gallon, `m/h` metres per hour, `F` farad |
| `convert-units-2.3.4` | `m/h` miles per hour, `t` US short ton, `mt` tonne, `F` Fahrenheit point |

With NumPy, UUCE Native and UUCE Physics installed, run this example from the public SDK root.
The tested versions are NumPy 2.5.5, Native 1.1.0rc2 built from
[the Rust bindings](../sdk/rust/bindings/python) and Physics 0.1.0 from
[the offline wheel](https://www.calculatorx.com/downloads/uuce/physics-0.1.0/uuce_physics-0.1.0-py3-none-any.whl).
The five external libraries are only needed to reproduce the comparison.

```python
import numpy as np
from integrations.unit_arrays import convert_array, resolve_unit

source = resolve_unit("convert-units-2.3.4", "m/h")
assert source.unit_id == "cx:mph"
speed, record = convert_array(np.array([1., 2.]), "m/h", "cx:km_h",
                              profile="convert-units-2.3.4")
np.testing.assert_allclose(speed, [1.609344, 3.218688])
frequency, model_record = convert_array(np.array([500.]), "nm", "cx:THz",
                                        profile="pint-0.26.2", model="vacuum_spectral")
np.testing.assert_allclose(frequency, [599.584916])
```

The input and optional `out` buffer must satisfy the selected engine's float64 array
contract. Save the returned record alongside the result. It identifies the source,
canonical IDs, quantity kinds, role, SDK version and local calculation scope.
Native records also identify the snapshot and calculation version. Model records
identify the model and its explicit parameters. Neither route issues a CVP receipt.

For an array known to come from the default Pint 0.26.2 registry,
`convert_array(values, "pc", "cx:m", profile="pint-0.26.2")` records
`cx:parsec_pint` and uses that convention. The same profile also accepts
`parsec`, `au`, `astronomical_unit`, `ly` and `light_year`. If provenance is
unknown, ask which parsec definition applies before importing the data.

## Choose the computation

For a same-kind conversion omit the model. Native rejects unsupported binary64 work
with `EXACT_REQUIRED`, including temperature and capacitance in this snapshot.
Use `resolve_unit` and the Native exact scalar API with the original decimal inputs
when precision matters. The adapter never silently changes arithmetic.

For different kinds select one of the following models explicitly. Supply parameters
as a dictionary of decimal strings. Both directions are supported within the listed units.

| Model | Units on each side | Required parameters |
|---|---|---|
| `vacuum_spectral` | m, km, cm, mm, nm, angstrom ↔ Hz, kHz, MHz, GHz, THz | none |
| `constant_density` | mL, L ↔ mg, g, kg | `{"density_kg_per_L": "0.8"}` |
| `constant_power` | W, kW ↔ J, Wh, kWh | `{"duration_h": "0.5"}` |

Run `python -IB -m unittest discover -s integrations -p test_unit_arrays.py`
from the public SDK root to check these examples, collisions, inverse conversions
and untouched output buffers on rejection.
