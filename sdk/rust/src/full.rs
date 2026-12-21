//! Offline, exact conversion between registered stable IDs in the full snapshot.
use crate::{number, Error};
use num_rational::BigRational as Rational;
use num_traits::{One, Signed, ToPrimitive, Zero};
use serde::{Deserialize, Serialize};
use std::{collections::HashMap, sync::OnceLock};

pub const SNAPSHOT: &str = "0.3.0-preview.486";
pub const REGISTRY_SHA256: &str =
    "c83700e5753038e3796ee03176a7d30ea100b205909c2b0ff90aadcdbf39257e";

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Input<'a> {
    pub snapshot: &'a str,
    pub from: &'a str,
    pub to: &'a str,
    pub quantity_kind: &'a str,
    pub role: &'a str,
    pub value: &'a str,
    pub iu_reference: Option<&'a str>,
    pub arbitrary_unit_reference: Option<&'a str>,
}

#[derive(Serialize, Debug)]
pub struct Fraction {
    pub numerator: String,
    pub denominator: String,
}
impl From<&Rational> for Fraction {
    fn from(value: &Rational) -> Self {
        Self {
            numerator: value.numer().to_string(),
            denominator: value.denom().to_string(),
        }
    }
}
fn zero(power: &i32) -> bool {
    *power == 0
}
#[derive(Serialize, Debug)]
pub struct Exact {
    #[serde(flatten)]
    pub coefficient: Fraction,
    pub pi_power: i32,
    #[serde(skip_serializing_if = "zero")]
    pub ln2_power: i32,
    #[serde(skip_serializing_if = "zero")]
    pub ln3_power: i32,
    #[serde(skip_serializing_if = "zero")]
    pub ln10_power: i32,
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    pub square_root: bool,
    #[serde(skip_serializing_if = "zero")]
    pub radicand_pi_power: i32,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub offset: Option<Fraction>,
}

// Borrow strings directly from the embedded table. Only the numeric factors used
// by a conversion are parsed as big integers.
#[derive(Deserialize)]
struct Transform<'a> {
    reference: &'a str,
    numerator: &'a str,
    denominator: &'a str,
    offset_n: &'a str,
    offset_d: &'a str,
    twice_pi: i32,
    ln2: i32,
    ln3: i32,
    ln10: i32,
    rooted: bool,
}
impl Transform<'_> {
    fn scale(&self) -> Rational {
        fraction(self.numerator, self.denominator)
    }
    fn offset(&self) -> Rational {
        fraction(self.offset_n, self.offset_d)
    }
}
fn fraction(n: &str, d: &str) -> Rational {
    // The generator checks these integers against the authenticated source registry.
    Rational::new(n.parse().unwrap(), d.parse().unwrap())
}
#[derive(Deserialize)]
struct Table<'a> {
    version: &'a str,
    registry_sha256: &'a str,
    units: Vec<(&'a str, usize, usize)>,
    classes: Vec<(Vec<&'a str>, Vec<&'a str>)>,
    transforms: Vec<Transform<'a>>,
    kinds: HashMap<&'a str, Vec<&'a str>>,
    iu: Vec<&'a str>,
    arbitrary: Vec<&'a str>,
}
pub struct Registry(Table<'static>);

impl Registry {
    /// Load the bundled, immutable snapshot once in each process or WASM instance.
    pub fn bundled() -> &'static Self {
        static INSTANCE: OnceLock<Registry> = OnceLock::new();
        INSTANCE.get_or_init(|| {
            let table: Table = serde_json::from_slice(include_bytes!("../data/registered-v1.json"))
                .expect("valid bundled registered-unit table");
            assert_eq!(table.version, SNAPSHOT);
            assert_eq!(table.registry_sha256, REGISTRY_SHA256);
            Registry(table)
        })
    }
    pub fn unit_count(&self) -> usize {
        self.0.units.len()
    }
    fn resolve(
        &self,
        id: &str,
        field: &'static str,
        input: &Input<'_>,
    ) -> Result<&Transform<'_>, Error> {
        let i = self
            .0
            .units
            .binary_search_by(|row| row.0.cmp(id))
            .map_err(|_| Error::new("UNIT_NOT_FOUND", field))?;
        let (_, class, t) = self.0.units[i];
        let (kinds, roles) = &self.0.classes[class];
        if !kinds.contains(&input.quantity_kind) {
            return Err(Error::new("QUANTITY_KIND_MISMATCH", "quantity_kind"));
        }
        if !roles.contains(&input.role) {
            return Err(Error::new("UNIT_ROLE_MISMATCH", "role"));
        }
        Ok(&self.0.transforms[t])
    }
    /// Resolve a homogeneous batch once. The template's value is ignored.
    pub fn prepare<'a>(&'a self, input: &Input<'a>) -> Result<Prepared<'a>, Error> {
        if input.snapshot != SNAPSHOT {
            return Err(Error::new("SNAPSHOT_MISMATCH", "snapshot"));
        }
        let roles = self
            .0
            .kinds
            .get(input.quantity_kind)
            .ok_or(Error::new("QUANTITY_KIND_MISMATCH", "quantity_kind"))?;
        if !roles.contains(&input.role) {
            return Err(Error::new("UNIT_ROLE_MISMATCH", "role"));
        }
        let a = self.resolve(input.from, "from", input)?;
        let b = self.resolve(input.to, "to", input)?;
        if a.reference != b.reference {
            return Err(Error::new("UNSUPPORTED_CONVERSION", "to"));
        }
        let iu = self.0.iu.contains(&input.quantity_kind);
        validate_reference(iu, input.iu_reference, "iu_reference")?;
        validate_reference(
            self.0.arbitrary.contains(&input.quantity_kind),
            input.arbitrary_unit_reference,
            "arbitrary_unit_reference",
        )?;
        Ok(Prepared {
            a,
            b,
            kind: input.quantity_kind,
            role: input.role,
            iu,
            src: a.scale(),
            dst: b.scale(),
        })
    }
    pub fn convert_exact(&self, input: &Input<'_>) -> Result<Exact, Error> {
        self.prepare(input)?.exact(input.value)
    }
    pub fn convert_exact_json(&self, request: &str) -> Result<String, serde_json::Error> {
        let value: serde_json::Value = serde_json::from_str(request)?;
        let input = Input::deserialize(&value)?;
        for field in ["iu_reference", "arbitrary_unit_reference"] {
            if value.get(field).is_some_and(serde_json::Value::is_null) {
                return serde_json::to_string(
                    &serde_json::json!({"error":Error::new("INVALID_INPUT",field)}),
                );
            }
        }
        let envelope = match self.convert_exact(&input) {
            Ok(exact) => serde_json::json!({"result":{"exact":exact}}),
            Err(error) => serde_json::json!({"error":error}),
        };
        serde_json::to_string(&envelope)
    }
}

fn validate_reference(
    required: bool,
    supplied: Option<&str>,
    field: &'static str,
) -> Result<(), Error> {
    // The reference profile counts UTF-16 code units and uses ECMAScript whitespace.
    let whitespace = |c: char| c.is_whitespace() || c == '\u{feff}';
    match (required, supplied) {
        (false, None) => Ok(()),
        (true, Some(id))
            if !id.is_empty()
                && id.encode_utf16().count() <= 128
                && !id.starts_with(whitespace)
                && !id.ends_with(whitespace)
                && !id.chars().any(char::is_control) =>
        {
            Ok(())
        }
        _ => Err(Error::new("INVALID_INPUT", field)),
    }
}
fn validate_domain(
    kind: &str,
    iu: bool,
    value: &Rational,
    scale: &Rational,
    role: &str,
) -> Result<(), Error> {
    let valid = match kind {
        "temperature" | "dew_point_temperature" | "cereal_daily_mean_temperature"
            if role == "point" =>
        {
            !(value * scale).is_negative()
        }
        "sun_protection_factor"
        | "protected_minimal_erythema_dose"
        | "unprotected_minimal_erythema_dose" => value.is_positive(),
        "atomic_number" => {
            let n = value * scale;
            n.is_integer() && n.is_positive()
        }
        "spin_quantum_number" => {
            let n = value * scale;
            !n.is_negative() && (&n + &n).is_integer()
        }
        "cloud_cover_fraction" => {
            let n = value * scale;
            !n.is_negative() && n <= Rational::one()
        }
        "beaufort_wind_force" => {
            value.is_integer() && !value.is_negative() && value <= &fraction("12", "1")
        }
        "american_wire_gauge" => {
            value.is_integer() && value >= &fraction("-3", "1") && value <= &fraction("56", "1")
        }
        "absolute_pressure"
        | "wind_speed"
        | "practical_salinity"
        | "reference_salinity"
        | "psychoacoustic_loudness"
        | "erythemal_radiant_exposure"
        | "cereal_growing_temperature_excess"
        | "cereal_growing_degree_time"
        | "sequencing_read_count"
        | "sequencing_fragment_count"
        | "reference_sequence_base_count"
        | "sequencing_reads_per_reference_base"
        | "sequencing_fragments_per_reference_base"
        | "relative_flow_permeability" => !value.is_negative(),
        _ => !iu || !value.is_negative(),
    };
    if valid {
        Ok(())
    } else {
        Err(Error::new("VALUE_OUT_OF_RANGE", "value"))
    }
}

/// Checked unit pair with reusable parsed coefficients. Values are still
/// validated independently, including absolute zero and integer domains.
pub struct Prepared<'a> {
    a: &'a Transform<'a>,
    b: &'a Transform<'a>,
    kind: &'a str,
    role: &'a str,
    iu: bool,
    src: Rational,
    dst: Rational,
}
impl Prepared<'_> {
    pub fn exact(&self, text: &str) -> Result<Exact, Error> {
        let mut value = number::decimal_input(text).ok_or(Error::new("INVALID_INPUT", "value"))?;
        if self.kind == "american_wire_gauge" {
            value = match text {
                "00" => fraction("-1", "1"),
                "000" => fraction("-2", "1"),
                "0000" => fraction("-3", "1"),
                _ => value,
            };
        }
        let (a, b, src, dst) = (self.a, self.b, &self.src, &self.dst);
        if self.role == "point" && a.offset_n != "0" {
            value += a.offset() / src;
        }
        validate_domain(self.kind, self.iu, &value, src, self.role)?;
        let offset = if self.role == "point" && b.offset_n != "0" {
            -b.offset() / dst
        } else {
            Rational::zero()
        };
        let mut rooted = a.rooted || b.rooted;
        let mut coefficient = if rooted {
            let n = if a.rooted {
                src.clone()
            } else {
                src * src.abs()
            };
            let d = if b.rooted {
                dst.clone()
            } else {
                dst * dst.abs()
            };
            let radicand = &value * value.abs() * n / d;
            let rn = radicand.numer().abs().sqrt();
            let rd = radicand.denom().sqrt();
            if &rn * &rn == radicand.numer().abs() && &rd * &rd == *radicand.denom() {
                rooted = false;
                Rational::new(if radicand.is_negative() { -rn } else { rn }, rd)
            } else {
                radicand
            }
        } else {
            value * src / dst
        };
        let powers = if coefficient.is_zero() {
            [0; 4]
        } else {
            [
                a.twice_pi - b.twice_pi,
                a.ln2 - b.ln2,
                a.ln3 - b.ln3,
                a.ln10 - b.ln10,
            ]
        };
        let radicand_pi_power = powers[0] % 2;
        if radicand_pi_power != 0 && !rooted {
            coefficient *= coefficient.abs();
            rooted = true;
        }
        // The pinned expression engine retains an affine offset when the
        // unprojected unit ratio contains a symbolic power, even at zero.
        let symbolic_ratio =
            (a.twice_pi, a.ln2, a.ln3, a.ln10) != (b.twice_pi, b.ln2, b.ln3, b.ln10);
        let offset = if rooted || symbolic_ratio {
            (!offset.is_zero()).then(|| Fraction::from(&offset))
        } else {
            coefficient += offset;
            None
        };
        Ok(Exact {
            coefficient: Fraction::from(&coefficient),
            pi_power: powers[0] / 2,
            ln2_power: powers[1],
            ln3_power: powers[2],
            ln10_power: powers[3],
            square_root: rooted,
            radicand_pi_power,
            offset,
        })
    }

    /// Opt-in rounded scale for ordinary linear scalar quantities only.
    /// Domain-constrained and symbolic transforms must use exact().
    pub fn linear_scale(&self) -> Result<f64, Error> {
        let allowed = matches!(
            self.kind,
            "length"
                | "mass"
                | "duration"
                | "area"
                | "volume"
                | "speed"
                | "energy"
                | "power"
                | "pressure"
                | "frequency"
                | "information"
        );
        if !allowed
            || self.role != "scalar"
            || [self.a, self.b].iter().any(|t| {
                t.rooted || t.offset_n != "0" || [t.twice_pi, t.ln2, t.ln3, t.ln10] != [0; 4]
            })
        {
            return Err(Error::new("EXACT_REQUIRED", "quantity_kind"));
        }
        (&self.src / &self.dst)
            .to_f64()
            .filter(|n| n.is_normal())
            .ok_or(Error::new("NUMERICAL_RANGE_ERROR", "value"))
    }
}
