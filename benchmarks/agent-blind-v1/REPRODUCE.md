# Reproduce the recorded scores

The recorded results can be scored offline from this directory using Python 3.9+. The grader uses only the standard library.

```sh
python3 -B test_score.py
python3 -B score.py traces.jsonl > rescored.json
cmp rescored.json scores.json
```

The [pre-inference commit](https://github.com/CalculatorX-AI/uuce/commit/a97146d19fea4cd93eb853bf2c5b6e737bdaa25c) records the file digests. Compare its lock.json with this directory before grading. The scorer checks five inputs against this lock and requires exactly one trace per prompt. It never calls the model or the service. Each trace contains a prompt ID, timestamps, tool arguments, compact tool results, generated responses and token counts. Join the ID to prompts.json for the original question and key.json for the reference. Tool call counts refer to requests at the model interface. An SDK action can make multiple HTTPS calls.

## Run a new public regression

The following uses a cloned UUCE repository. Use an isolated environment and install the pinned wheel. A new run makes live requests to CalculatorX. No model API key is required. The production catalog, receipts, execution environment and model output can change. Future runs use public questions and cannot recreate the first blind exposure.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --no-index --no-deps ../../downloads/uuce/0.6.1/uuce_agent-0.6.1-py3-none-any.whl
```

Download the [model weights](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/blob/a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q4_K_M.gguf) and [llama.cpp b13171](https://github.com/ggml-org/llama.cpp/releases/tag/b13171) from the recorded sources. Check their SHA-256 digests against lock.json. Place llama-server on PATH and the model in this working directory. The original run used macOS 26.6.2 on Apple silicon, Python 3.9.6 and three server slots.

Run in a temporary directory or keep the key file out of version control. In the first terminal, start the localhost server with a new temporary key.

```sh
umask 077
keydir=$(mktemp -d)
python3 -c 'import secrets; print(secrets.token_hex(32))' > "$keydir/session.key"
echo "$keydir/session.key"
llama-server --api-key-file "$keydir/session.key" --offline \
  -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf \
  --host 127.0.0.1 --port 18467 --parallel 3 --ctx-size 24576 \
  --alias qwen3-4b-instruct-2507 --no-webui --no-slots --no-mmproj --jinja --reasoning off
```

In another terminal in the same benchmark directory, set UUCE_LOCAL_KEY_FILE to the path printed above. Only the path is required. Copy the runner, questions and hash commitments into a fresh directory, leaving the answers and scorer behind.

```sh
work=$(mktemp -d)
cp run.py prompts.json lock.json "$work/"
.venv/bin/python -I -B "$work/run.py" "$work/new.jsonl"
python3 -B score.py "$work/new.jsonl" > "$work/scores.json"
```

Stop the server with Ctrl-C when finished. Never replace the archived original traces. The runner opens its output in exclusive mode.

## Reproduce the post-run erratum

```sh
python3 -B audit.py > checked.json
cmp checked.json corrected.json
```

The separate audit reconstructs 40 expected exact values using per-unit scales and offsets. It recomputes the original published score before applying the original grading rules to the same traces with two corrected reference fractions in memory. It does not modify the pre-registered files or run inference.
