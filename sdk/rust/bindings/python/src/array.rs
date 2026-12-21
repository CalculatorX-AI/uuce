//! NumPy binary64 batches. Borrow arrays only while holding the GIL.
use numpy::{PyArrayDyn, PyArrayMethods, PyUntypedArrayMethods};
use pyo3::{exceptions::PyValueError, prelude::*};

/// Only constructed from a registry-checked linear conversion.
#[pyclass(frozen)]
pub struct ArrayPlan {
    scale: f64,
}

#[pyfunction]
pub fn prepare_array_json(template: &str) -> PyResult<ArrayPlan> {
    Ok(ArrayPlan {
        scale: super::linear_scale(template)?,
    })
}

pub fn range_error(index: usize) -> PyErr {
    PyValueError::new_err(format!("NUMERICAL_RANGE_ERROR at index {index}"))
}

fn check_layout(a: &Bound<'_, PyArrayDyn<f64>>) -> PyResult<()> {
    if !a.is_c_contiguous() || !a.data().is_aligned() {
        return Err(PyValueError::new_err("Expected aligned C-contiguous data"));
    }
    Ok(())
}

// Reduce flags without early exits to allow SIMD. Locate the first invalid
// value only on the error path. The public out= path must never partially write.
fn check_result(input: &[f64], scale: f64, failed: bool) -> PyResult<()> {
    if failed {
        let i = input
            .iter()
            .position(|&x| invalid(x, x * scale, scale.abs() < 1.0))
            .unwrap_or(0);
        return Err(range_error(i));
    }
    Ok(())
}

// A normal factor of magnitude >= 1 cannot turn a nonzero float into zero.
// Keep that decision outside the hot loop.
#[inline]
pub fn invalid(x: f64, y: f64, shrink: bool) -> bool {
    if shrink {
        !x.is_finite() | ((y == 0.0) & (x != 0.0))
    } else {
        !y.is_finite()
    }
}

fn validate(input: &[f64], scale: f64) -> PyResult<()> {
    let mut bad = false;
    let shrink = scale.abs() < 1.0;
    for &x in input {
        bad |= invalid(x, x * scale, shrink);
    }
    check_result(input, scale, bad)
}

#[pymethods]
impl ArrayPlan {
    fn apply(
        &self,
        values: &Bound<'_, PyArrayDyn<f64>>,
        dest: &Bound<'_, PyArrayDyn<f64>>,
        fresh: bool,
    ) -> PyResult<()> {
        check_layout(values)?;
        check_layout(dest)?;
        if dest.shape() != values.shape() {
            return Err(PyValueError::new_err("Output shape must match input"));
        }
        let scale = self.scale;
        if dest.is(values) {
            let mut dst = dest.try_readwrite()?;
            let xs = dst.as_slice_mut()?;
            validate(xs, scale)?;
            for x in xs {
                *x *= scale;
            }
            return Ok(());
        }
        // Block overlapping views, including views with different owners.
        if dest.data().addr().abs_diff(values.data().addr()) < values.len() * size_of::<f64>() {
            return Err(PyValueError::new_err(
                "Overlapping arrays require out=values",
            ));
        }
        let src = values.try_readonly()?;
        let input = src.as_slice()?;
        let mut dst = dest.try_readwrite()?;
        let output = dst.as_slice_mut()?;
        if fresh {
            // Only a fresh, unobservable result can be checked during the write.
            let mut bad = false;
            let shrink = scale.abs() < 1.0;
            for (&x, y) in input.iter().zip(output) {
                *y = x * scale;
                bad |= invalid(x, *y, shrink);
            }
            check_result(input, scale, bad)?;
        } else {
            validate(input, scale)?;
            for (&x, y) in input.iter().zip(output) {
                *y = x * scale;
            }
        }
        Ok(())
    }
}
