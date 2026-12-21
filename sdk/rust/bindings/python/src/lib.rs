mod array;

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use serde::Deserialize;

#[pyclass(frozen)]
struct NativeRegistry(uuce_core::Registry);

#[pymethods]
impl NativeRegistry {
    #[new]
    fn new(bytes: &[u8]) -> PyResult<Self> {
        uuce_core::Registry::from_bytes(bytes)
            .map(Self)
            .map_err(|e| PyValueError::new_err(e.to_string()))
    }

    fn convert_json(&self, request: &str) -> PyResult<String> {
        self.0
            .convert_json(request)
            .map_err(|e| PyValueError::new_err(e.to_string()))
    }
}

#[pyfunction]
fn full_convert_exact_json(request: &str) -> PyResult<String> {
    uuce_core::full::Registry::bundled()
        .convert_exact_json(request)
        .map_err(|e| PyValueError::new_err(e.to_string()))
}

fn numeric_error(error: uuce_core::Error) -> PyErr {
    PyValueError::new_err(format!("{} ({})", error.code, error.field))
}

#[pyfunction]
fn batch_exact_json(template: &str, values: Vec<String>) -> PyResult<String> {
    let json: serde_json::Value =
        serde_json::from_str(template).map_err(|e| PyValueError::new_err(e.to_string()))?;
    let input = uuce_core::full::Input::deserialize(&json)
        .map_err(|e| PyValueError::new_err(e.to_string()))?;
    let plan = uuce_core::full::Registry::bundled()
        .prepare(&input)
        .map_err(numeric_error)?;
    let mut rows = Vec::with_capacity(values.len());
    for (index, value) in values.iter().enumerate() {
        rows.push(
            plan.exact(value)
                .map_err(|e| PyValueError::new_err(format!("{} at index {}", e.code, index)))?,
        );
    }
    serde_json::to_string(&rows).map_err(|e| PyValueError::new_err(e.to_string()))
}

fn linear_scale(template: &str) -> PyResult<f64> {
    let json: serde_json::Value =
        serde_json::from_str(template).map_err(|e| PyValueError::new_err(e.to_string()))?;
    let input = uuce_core::full::Input::deserialize(&json)
        .map_err(|e| PyValueError::new_err(e.to_string()))?;
    uuce_core::full::Registry::bundled()
        .prepare(&input)
        .and_then(|p| p.linear_scale())
        .map_err(numeric_error)
}

#[pyfunction]
fn batch_float(template: &str, mut values: Vec<f64>) -> PyResult<Vec<f64>> {
    let scale = linear_scale(template)?;
    for (i, v) in values.iter_mut().enumerate() {
        let out = *v * scale;
        if array::invalid(*v, out, scale.abs() < 1.0) {
            return Err(array::range_error(i));
        }
        *v = out;
    }
    Ok(values)
}

#[pymodule]
fn _native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(batch_exact_json, module)?)?;
    module.add_function(wrap_pyfunction!(batch_float, module)?)?;
    module.add_function(wrap_pyfunction!(array::prepare_array_json, module)?)?;
    module.add_function(wrap_pyfunction!(full_convert_exact_json, module)?)?;
    module.add("FULL_SNAPSHOT", uuce_core::full::SNAPSHOT)?;
    module.add_class::<NativeRegistry>()?;
    module.add("SNAPSHOT", uuce_core::SNAPSHOT)?;
    module.add("CALCULATION_VERSION", uuce_core::CALCULATION_VERSION)
}
