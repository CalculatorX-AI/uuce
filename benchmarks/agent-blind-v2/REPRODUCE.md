# Reproduction

The preserved [original application](../agent-blind-v1/run.py) and [grading functions](../agent-blind-v1/score.py) are imported from the adjacent benchmark directory. Keep the repository layout intact.

## Offline

Run from this directory with Python 3.9+.

```sh
python3 -B reproduce.py > reproduced.json
cmp report.json reproduced.json
```

The wrapper checks the frozen 0.1.0 host wheel and gives its three source files to the unchanged compare.py in a temporary directory. This keeps the original pins independent of subsequent host releases. The comparison validates the pre-run pins, requires one trace per question and applies the original grader to both arms. The two corrected reference values from the previous trial are used only for the old public questions. The new key was frozen before implementation. Check the recorded output hashes against report.json at the published commit when reproducing results from an untrusted copy.

Each line of control.jsonl, guarded.jsonl or regression.jsonl gives the original prompt ID, model turns, actual calls and final reply. The guarded runs also include native proposals and a host code. Calls dispatched to the SDK contain host-resolved arguments. A refused proposal without an SDK dispatch is visible under turns. No tool reply or model-provided quantity is published directly to the user. These logs and their scores are evidence of a recorded run, not authentication of future production calls.

## Live public regression

The test cases became public after the recorded run. Follow the [same-model setup](../agent-blind-v1/REPRODUCE.md) for llama.cpp b13171 with Qwen3-4B-Instruct-2507 Q4_K_M. Use the same local server flags and set UUCE_LOCAL_KEY_FILE in the runner terminal. The original application needs the original Python wheel. For the guarded runs also install the [host component](../../integrations/verified-host). All runs call the public CalculatorX service. Live outputs may change.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --no-index ../../downloads/uuce/0.6.1/uuce_agent-0.6.1-py3-none-any.whl ../../integrations/verified-host/uuce_verified_host-0.1.0-py3-none-any.whl
py="$PWD/.venv/bin/python"
work=$(mktemp -d)
cp plan.json lock.json control.py treatment.py prompts.json ../agent-blind-v1/run.py "$work/"
cp ../agent-blind-v1/prompts.json "$work/regression.json"
cd "$work"
"$py" -B control.py control.jsonl
"$py" -B treatment.py prompts.json guarded.jsonl
"$py" -B treatment.py regression.json regression.jsonl
```

These commands place only user prompts, commitments and runner files in the inference directory. Keep the keys and grader separate. Use the analyze function in compare.py for a new output file. The main comparison intentionally checks the digest of the original baseline. It will reject attempts to silently substitute a different baseline for the published one. Stop the inference service when finished.
