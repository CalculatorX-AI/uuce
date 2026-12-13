//! Convert stable-ID requests from standard input, one JSON object per line.
use std::io::{self, BufRead, Write};
use std::time::Instant;
use uuce_core::full::Registry;
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let started = Instant::now();
    let registry = Registry::bundled();
    eprintln!(
        "{} units loaded in {:.2} ms",
        registry.unit_count(),
        started.elapsed().as_secs_f64() * 1000.0
    );
    let measure = std::env::args().any(|arg| arg == "--timings");
    let mut durations = Vec::new();
    let mut output = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let line = line?;
        let start = measure.then(Instant::now);
        let result = registry.convert_exact_json(&line)?;
        if let Some(t) = start {
            durations.push(t.elapsed().as_nanos() as u64);
        }
        writeln!(output, "{result}")?;
    }
    output.flush()?;
    if !durations.is_empty() {
        durations.sort_unstable();
        let n = durations.len();
        let per_second = n as f64 * 1e9 / durations.iter().sum::<u64>() as f64;
        eprintln!(
            "{n} exact JSON requests, {:.0}/s, P95 {:.3} ms (excludes pipe I/O)",
            per_second,
            durations[(n * 95).div_ceil(100) - 1] as f64 / 1e6
        );
    }
    Ok(())
}
