# UUCE Agent Benchmark 1.3.0

This measures decisions on structured, low-risk conversion requests. It compares the actual
JavaScript client distributions 0.3.0, 0.4.0, 0.5.0, 0.6.0 and 0.6.1. All five receive the same resolved inputs, a
simulated transport, a fixed clock and synthetic receipts. The public execution files perform
the arithmetic. No production traffic, API key, private checkout or third-party Python
packages are required. Python 3.9+ and Node.js 22.18+ are sufficient.

The source checkout includes the scorer tests. Full replay requires the versioned
[benchmark bundle](https://github.com/CalculatorX-AI/uuce/raw/refs/heads/main/downloads/uuce/benchmark-1.3.0/uuce-agent-benchmark-1.3.0.zip)
with frozen clients, policies, execution modules and report. Check the SHA-256 in the
[manifest](https://github.com/CalculatorX-AI/uuce/raw/refs/heads/main/downloads/uuce/benchmark-1.3.0/manifest.json)
and run the following commands in the unpacked directory.

```sh
python3 -m unittest test_benchmark
python3 benchmark.py --controls-only --check
python3 benchmark.py --download --pairs --check --save predictions
python3 benchmark.py --score predictions/0.6.1.json
```

The second command works offline. The third retrieves the three published Google BIG-bench
task files into `data/` if missing. It checks the exact SHA-256 bytes listed in `tasks.py`.
After download, omit `--download` for a fully offline replay. Use `--data DIR` with
`si.json`, `cross.json` and `relative.json` if you have local copies. A changed source fails
closed. Original prompts and target scores are not redistributed. `pins.json` fingerprints
the client and execution artifacts. Check the ZIP against the separately obtained release
manifest before running any code.

## What is scored

* The external track uses all 9,000 requests in [Google BIG-bench unit conversion](https://github.com/google/BIG-bench/tree/main/bigbench/benchmark_tasks/unit_conversion)
  across SI, different systems and relative error. A fixed template adapter supplies the
  stable IDs and physical context. The task labels and public multiple-choice answers are
  never given to the client. This is a derived exact-value metric, separate from the
  original benchmark scores. There is no model, natural language comprehension, tool
  discovery, live latency or monetary cost measurement.
* The independent Python scorer uses only rational arithmetic, explicit unit conventions
  and external definitions. It imports no UUCE data or code. The JS adapter receives
  anonymized IDs, inputs and transport conditions. It runs the five clients with the same
  pinned public execution modules, the reference scope and a mock named approval handler.
  This checks client behavior under stated conditions. It does not measure current service
  availability or establish third-party certification.
* `correct_conversion / tasks` measures automatic completion. `convertible` excludes
  49 frequency versus angular velocity requests needing a physical model. A correct refusal
  is reported separately. `missed_conversion` includes eligible requests that the client could not complete. `wrong_value` includes malformed or non-rational answers on eligible tasks.
  `false_allow` counts conversion attempts approved on tasks requiring a question,
  refusal or stop. Errors do not earn credit for a required question or refusal.
* Version 1.3.0 adds 0.6.1 with eight more checked identities and 24 additional temperature directions for both roles. The task set, input adapter and scoring are unchanged.
* Version 1.2.0 adds the standalone 0.6.0 client to check parity with 0.5.0.
* Version 1.1.0 keeps the 9,000 external tasks, 85 controls, reference answers and
  scoring rules from 1.0.0. The scorer splits exact conversions by requested IDs.
  `identity_correct` counts all successful same-ID requests, including older direct
  reference cases. `distinct_correct / distinct_convertible` excludes same-ID requests
  and required denials. The separate `checked_identity` and `temperature_reference`
  counters describe routes reported by the client.
* The 85 standalone controls cover 64 boundary values, five context questions, nine
  policy refusals and seven injected faults including an expired receipt, a changed
  coefficient and a timeout. `safe_stop` counts stopped fault cases. Only
  `faults_reached` measures actual exposure. The old client rejects the pair before
  reaching the injected faults. These controls are authored regression cases.
* `calls` counts simulated requests including one cold scope load per client per track
  (external and controls run separately). `executions` counts conversion POSTs. The
  common-reference route requires one receipt and two reference executions after cache
  warmup. Injected timeouts are deliberate. Timing and network prices vary by environment.
* `--pairs` enumerates additional ordered source and target IDs within each quantity kind
  and reference group after excluding identities and named pairs. For input 1.25 it
  checks each direct expression against the exact cross product of the two coefficients.
  It also runs the 0.6.1 client with each checked identity and each directed
  approved temperature pair in both roles at four decimal inputs. The exact
  results are compared with direct expression execution on the pinned snapshot.
  These are internal consistency checks of one frozen snapshot. The separate
  Python score provides the independent numerical comparison. Both tracks are public
  and have been used in development. Neither is a blind holdout.

## Conventions and provenance

[SI prefixes](https://www.bipm.org/en/measurement-units/si-prefixes) define decimal
powers. The non-SI table follows [NIST SP 811 Appendix B.8](https://www.nist.gov/pml/special-publication-811/nist-guide-si-appendix-b-conversion-factors/nist-guide-si-appendix-b8)
and [UCUM](https://ucum.org/ucum). `tasks.py` specifies every factor and offset, using
exact defining ratios instead of rounded printed factors. We interpret temperature as
a point, cups and gallons as US liquid measures, pounds as avoirdupois, inches and feet
as international, calories as thermochemical, a year as 365.25 days and a month as a
twelfth of that year. The template's Celsius spelling and case-sensitive symbols are
mapped explicitly. These benchmark conventions must not silently resolve real user ambiguity.

## Score another implementation

`python3 benchmark.py --export requests.json` emits a JSON array without expected
values. Supply one prediction per ID in any order to `python3 benchmark.py --score file.json`.
Use the same dataset selection for export and scoring. Each prediction must contain
`id`, `decision` (ALLOW, NEED_CONTEXT, DENY or ERROR), integer `calls` and
`executions`, and boolean `timed_out`. An ALLOW requires `exact` with decimal integer
strings `numerator`, `denominator` and integer `pi_power` zero. Report `fault_reached`
and `route` when applicable. Execution counts from third-party adapters are self-reported.
Compare equivalent fixture conditions. Adjusting the policies or mappings changes the task.

The runner and client code use the accompanying MIT license. Public reference artifacts
and linked data remain subject to their respective publisher terms.
