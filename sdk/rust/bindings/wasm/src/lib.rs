use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub struct NativeRegistry(uuce_core::Registry);

#[wasm_bindgen]
impl NativeRegistry {
    #[wasm_bindgen(constructor)]
    pub fn new(bytes: &[u8]) -> Result<NativeRegistry, JsError> {
        uuce_core::Registry::from_bytes(bytes)
            .map(Self)
            .map_err(|e| JsError::new(&e.to_string()))
    }

    pub fn convert_json(&self, request: &str) -> Result<String, JsError> {
        self.0
            .convert_json(request)
            .map_err(|e| JsError::new(&e.to_string()))
    }
}

#[wasm_bindgen]
pub fn snapshot() -> String {
    uuce_core::SNAPSHOT.to_owned()
}

#[wasm_bindgen]
pub fn calculation_version() -> String {
    uuce_core::CALCULATION_VERSION.to_owned()
}

#[wasm_bindgen]
pub fn full_convert_exact_json(request: &str) -> Result<String, JsError> {
    uuce_core::full::Registry::bundled()
        .convert_exact_json(request)
        .map_err(|e| JsError::new(&e.to_string()))
}
#[wasm_bindgen]
pub fn full_snapshot() -> String {
    uuce_core::full::SNAPSHOT.to_owned()
}
