//! Read one versioned JSON request per line, keeping the pinned registry loaded.
use std::io::{self, BufRead, Write};
use uuce_core::Registry;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let path = std::env::args_os()
        .nth(1)
        .ok_or("supply the pinned registry.json path")?;
    let registry = Registry::from_bytes(&std::fs::read(path)?)?;
    let mut stdout = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let response = registry.convert_json(&line?)?;
        writeln!(stdout, "{response}")?;
        stdout.flush()?;
    }
    Ok(())
}
