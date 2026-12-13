use num_bigint::BigInt;
use num_rational::BigRational;
use num_traits::{One, Signed, Zero};

fn ten_pow(n: u32) -> BigInt {
    BigInt::from(10).pow(n)
}

pub(crate) fn decimal_input(text: &str) -> Option<BigRational> {
    if text.is_empty() || text.len() > 128 {
        return None;
    }
    let unsigned = text.strip_prefix(['-', '+']).unwrap_or(text);
    let (mantissa, exponent) = match unsigned.split_once(['e', 'E']) {
        Some((mantissa, power)) => {
            let digits = power.strip_prefix(['-', '+']).unwrap_or(power);
            if digits.len() > 3 || digits.is_empty() || !digits.bytes().all(|b| b.is_ascii_digit())
            {
                return None;
            }
            let exponent = power.parse::<i32>().ok()?;
            if exponent.abs() > 308 {
                return None;
            }
            (mantissa, exponent)
        }
        None => (unsigned, 0),
    };
    let (whole, fraction) = match mantissa.split_once('.') {
        Some((_, "")) => return None,
        Some(parts) => parts,
        None => (mantissa, ""),
    };
    if whole.is_empty()
        || !whole
            .bytes()
            .chain(fraction.bytes())
            .all(|b| b.is_ascii_digit())
    {
        return None;
    }
    let mut coefficient: BigInt = format!("{whole}{fraction}").parse().ok()?;
    if text.starts_with('-') {
        coefficient = -coefficient;
    }
    let shift = exponent - fraction.len() as i32;
    Some(if shift < 0 {
        BigRational::new(coefficient, ten_pow(shift.unsigned_abs()))
    } else {
        BigRational::from_integer(coefficient * ten_pow(shift as u32))
    })
}

/// Round once to 34 significant decimal digits, nearest with ties to even.
pub(crate) fn decimal34(value: &BigRational) -> String {
    if value.is_zero() {
        return "0".into();
    }
    let numerator = value.numer().abs();
    let denominator = value.denom();
    let mut exponent = numerator.to_string().len() as i32 - denominator.to_string().len() as i32;
    let below_power = if exponent < 0 {
        &numerator * ten_pow(exponent.unsigned_abs()) < *denominator
    } else {
        numerator < denominator * ten_pow(exponent as u32)
    };
    if below_power {
        exponent -= 1;
    }
    let shift = 33 - exponent;
    let (scaled, divisor) = if shift < 0 {
        (numerator, denominator * ten_pow(shift.unsigned_abs()))
    } else {
        (numerator * ten_pow(shift as u32), denominator.clone())
    };
    let mut digits = &scaled / &divisor;
    let twice_remainder = (scaled % &divisor) * 2;
    if twice_remainder > divisor || (twice_remainder == divisor && digits.bit(0)) {
        digits += BigInt::one();
    }
    if digits == ten_pow(34) {
        digits /= 10;
        exponent += 1;
    }
    let text = digits.to_string();
    let trimmed = text.trim_end_matches('0');
    let (first, rest) = trimmed.split_at(1);
    let sign = if value.is_negative() { "-" } else { "" };
    let point = if rest.is_empty() { "" } else { "." };
    format!("{sign}{first}{point}{rest}e{exponent}")
}
