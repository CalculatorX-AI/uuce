//! Native numeric and diagnostic projections of the pinned UUCE registered-unit engine.
pub mod full;
mod number;

use num_rational::BigRational;
use num_traits::{Signed, ToPrimitive, Zero};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeSet, HashMap};
use std::fmt;

pub const SNAPSHOT: &str = "0.3.0-preview.3";
pub const CALCULATION_VERSION: &str = "0.1.1";
pub const REGISTRY_SHA256: &str =
    "d51ddd53d3dc6b47903bd12ac3c08127a2ae85bd8f5a936068023565b3c103aa";
const PI: &str =
    "3.14159265358979323846264338327950288419716939937510582097494459230781640628620899";

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Inputs<'a> {
    pub snapshot: &'a str,
    pub value: &'a str,
    pub from_unit_id: &'a str,
    pub to_unit_id: &'a str,
    pub quantity_kind: &'a str,
    pub role: &'a str,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request<'a> {
    calculation_version: &'a str,
    #[serde(borrow)]
    inputs: Inputs<'a>,
}

#[derive(Debug, Serialize)]
pub struct Exact {
    pub numerator: String,
    pub denominator: String,
    pub pi_power: i32,
}

#[derive(Debug, Serialize)]
pub struct Conversion {
    pub exact: Exact,
    pub decimal: String,
    pub binary64: Option<f64>,
    pub binary64_status: &'static str,
}

#[derive(Debug, Serialize)]
pub struct Error {
    pub code: &'static str,
    pub field: &'static str,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub candidates: Vec<String>,
}

impl Error {
    fn new(code: &'static str, field: &'static str) -> Self {
        Self {
            code,
            field,
            candidates: Vec::new(),
        }
    }
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{} ({})", self.code, self.field)
    }
}
impl std::error::Error for Error {}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Coefficient {
    numerator: String,
    denominator: String,
    #[serde(default)]
    pi_power: i32,
}

impl Coefficient {
    fn rational(&self) -> BigRational {
        // The loader has authenticated the fixed registry before these fields are used.
        BigRational::new(
            self.numerator.parse().unwrap(),
            self.denominator.parse().unwrap(),
        )
    }
}

#[derive(Deserialize)]
struct Transform {
    reference_unit: String,
    scale: Coefficient,
    offset: Coefficient,
}
#[derive(Deserialize)]
struct Unit {
    unit_id: String,
    quantity_kinds: Vec<String>,
    roles: Vec<String>,
    normalized_transform: Transform,
}
#[derive(Deserialize)]
struct Kind {
    id: String,
    roles: Vec<String>,
}
type Index = HashMap<String, Vec<String>>;
#[derive(Deserialize)]
struct Lookup {
    code: Index,
    symbol: Index,
    alias: Index,
}
#[derive(Deserialize)]
struct Snapshot {
    units: Vec<Unit>,
    kinds: Vec<Kind>,
    lookup: Lookup,
}

pub struct Registry {
    units: HashMap<String, Unit>,
    kinds: HashMap<String, Vec<String>>,
    lookup: Lookup,
    pi: BigRational,
}

impl Registry {
    /// Load the original registry.json bytes once. The digest is pinned in this crate.
    pub fn from_bytes(bytes: &[u8]) -> Result<Self, Error> {
        if format!("{:x}", Sha256::digest(bytes)) != REGISTRY_SHA256 {
            return Err(Error::new("REGISTRY_DIGEST_MISMATCH", "registry"));
        }
        let snapshot: Snapshot = serde_json::from_slice(bytes)
            .map_err(|_| Error::new("INVALID_REGISTRY", "registry"))?;
        Ok(Self {
            units: snapshot
                .units
                .into_iter()
                .map(|u| (u.unit_id.clone(), u))
                .collect(),
            kinds: snapshot
                .kinds
                .into_iter()
                .map(|k| (k.id, k.roles))
                .collect(),
            lookup: snapshot.lookup,
            pi: number::decimal_input(PI).unwrap(),
        })
    }

    /// Return candidate stable IDs in the same order as the registered-unit API.
    pub fn candidates(&self, token: &str) -> Vec<String> {
        if self.units.contains_key(token) {
            return vec![token.to_owned()];
        }
        let lower = token.to_lowercase();
        let mut ids = BTreeSet::new();
        for (index, key) in [
            (&self.lookup.code, token),
            (&self.lookup.symbol, token),
            (&self.lookup.alias, token),
            (&self.lookup.alias, lower.as_str()),
        ] {
            if let Some(matches) = index.get(key) {
                ids.extend(matches.iter().cloned());
            }
        }
        ids.into_iter().collect()
    }

    fn unit(&self, id: &str, field: &'static str) -> Result<&Unit, Error> {
        if id.is_empty() || id.encode_utf16().count() > 128 {
            return Err(Error::new("INVALID_INPUT", field));
        }
        self.units.get(id).ok_or_else(|| {
            let candidates = self.candidates(id);
            let code = match candidates.len() {
                0 => "UNIT_NOT_FOUND",
                1 => "UNIT_ID_REQUIRED",
                _ => "AMBIGUOUS_UNIT",
            };
            Error {
                code,
                field,
                candidates,
            }
        })
    }

    /// Run a strict versioned request. Conversion errors are returned in the envelope;
    /// malformed JSON and invalid request shapes fail at the serialization boundary.
    pub fn convert_json(&self, json: &str) -> Result<String, serde_json::Error> {
        let value: serde_json::Value = serde_json::from_str(json)?;
        let request = Request::deserialize(&value)?;
        let output = match self.convert_versioned(request.calculation_version, &request.inputs) {
            Ok(result) => serde_json::json!({ "result": result }),
            Err(error) => serde_json::json!({ "error": error }),
        };
        serde_json::to_string(&output)
    }

    /// Check a caller's engine pin before executing the typed request.
    pub fn convert_versioned(
        &self,
        version: &str,
        input: &Inputs<'_>,
    ) -> Result<Conversion, Error> {
        if version != CALCULATION_VERSION {
            return Err(Error::new("VERSION_MISMATCH", "calculation_version"));
        }
        self.convert(input)
    }

    /// Convert registered unit IDs using the arithmetic version compiled into the crate.
    pub fn convert(&self, input: &Inputs<'_>) -> Result<Conversion, Error> {
        if input.snapshot.is_empty() {
            return Err(Error::new("INVALID_INPUT", "snapshot"));
        }
        if input.snapshot != SNAPSHOT {
            return Err(Error::new("SNAPSHOT_MISMATCH", "snapshot"));
        }
        let from = self.unit(input.from_unit_id, "from_unit_id")?;
        let to = self.unit(input.to_unit_id, "to_unit_id")?;
        let kind_error = || Error::new("QUANTITY_KIND_MISMATCH", "quantity_kind");
        let roles = self.kinds.get(input.quantity_kind).ok_or_else(kind_error)?;
        if ![from, to]
            .iter()
            .all(|unit| unit.quantity_kinds.iter().any(|k| k == input.quantity_kind))
        {
            return Err(kind_error());
        }
        if ![roles, &from.roles, &to.roles]
            .iter()
            .all(|list| list.iter().any(|r| r == input.role))
        {
            return Err(Error::new("UNIT_ROLE_MISMATCH", "role"));
        }
        let a = &from.normalized_transform;
        let b = &to.normalized_transform;
        if a.reference_unit != b.reference_unit {
            return Err(Error::new("UNSUPPORTED_CONVERSION", "to_unit_id"));
        }
        let value = number::decimal_input(input.value)
            .ok_or_else(|| Error::new("INVALID_INPUT", "value"))?;
        let mut reference = value * a.scale.rational();
        if input.role == "point" {
            reference += a.offset.rational();
            if input.quantity_kind == "temperature" && reference.is_negative() {
                return Err(Error::new("VALUE_OUT_OF_RANGE", "value"));
            }
            reference -= b.offset.rational();
        }
        let coefficient = reference / b.scale.rational();
        let pi_power = if coefficient.is_zero() {
            0
        } else {
            a.scale.pi_power - b.scale.pi_power
        };
        let approximation = &coefficient * self.pi.pow(pi_power);
        let float = approximation
            .to_f64()
            .expect("big rational supports conversion to binary64");
        let (binary64, binary64_status) = if float.is_infinite() {
            (None, "overflow")
        } else if float == 0.0 && !approximation.is_zero() {
            (None, "underflow")
        } else {
            (Some(float), "finite")
        };
        Ok(Conversion {
            exact: Exact {
                numerator: coefficient.numer().to_string(),
                denominator: coefficient.denom().to_string(),
                pi_power,
            },
            decimal: number::decimal34(&approximation),
            binary64,
            binary64_status,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn unknown_registry_bytes_are_rejected_before_deserialization() {
        let result = Registry::from_bytes(b"{}");
        assert_eq!(result.err().unwrap().code, "REGISTRY_DIGEST_MISMATCH");
    }
}
