use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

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

#[pymodule]
fn _native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(full_convert_exact_json, module)?)?;
    module.add("FULL_SNAPSHOT", uuce_core::full::SNAPSHOT)?;
    module.add_class::<NativeRegistry>()?;
    module.add("SNAPSHOT", uuce_core::SNAPSHOT)?;
    module.add("CALCULATION_VERSION", uuce_core::CALCULATION_VERSION)
}
