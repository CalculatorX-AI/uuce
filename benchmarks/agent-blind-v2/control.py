"""Run the original application on a separate prompt file. No gold data."""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import sys
import run

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def batch(prompts, output, function):
    items = json.loads(Path(prompts).read_text())
    if (len(items) != len({q['id'] for q in items}) or
            any(set(q) != {'id', 'language', 'prompt'} for q in items)):
        raise ValueError("Bad prompts")
    with Path(output).open("x") as f, concurrent.futures.ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(function, q) for q in items]
        for i, job in enumerate(concurrent.futures.as_completed(jobs), 1):
            row = job.result()
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            print(i, row['id'], row['end'], flush=True)

if __name__ == "__main__":
    pins = json.loads(Path('plan.json').read_text())
    for name in ('prompts.json','run.py','control.py'):
        if digest(name) != pins[name]:
            raise ValueError(name)
    if run.__version__ != '0.6.1':
        raise ValueError("client version")
    batch("prompts.json", sys.argv[1], run.run)
