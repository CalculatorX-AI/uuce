# UUCE bilingual MCP discovery check

Run from the repository root with Node.js 22.18 or later. The check uses the public CalculatorX MCP endpoint and requires no API key or model.

```sh
node benchmarks/mcp-discovery-v1/check.mjs > discovery.json
```

Each run makes four read-only inspections and 48 searches. The two capabilities are inspected at both summary and full detail. The script checks that the two views agree on preflight, require current CVP status and refuse conflicts. It also checks that the expression extensions advertise a consistent client version.

Each query counts once. A hit means the first result is either `units.convert` or `units.expressions` with `verification_status=VERIFIED`, `production_freshness=CURRENT` and `limit=5`. The check exits with status 1 if either group scores below 22/24. HTTP, protocol and inspection errors abort the run. Run it again later if a rate limit interrupts a check.

| Set | Before update | After update |
| --- | ---: | ---: |
| Original 24 | 15/24 | 23/24 |
| Additional 24 | 17/24 | 24/24 |

The recorded results are from 2026-12-13. The remaining miss was `N*m to J`. The intended physical quantity matters when interpreting this expression. See [results.json](results.json) for the first result on every query, including misses.

The maintainers wrote the additional set before implementing the search changes. It has 12 Chinese and 12 English queries distinct from the original prompts. Both sets were visible during development. The score measures retrieval only. It gives no credit for execution and cannot establish whether an LLM will call a tool, ask for context or convert safely. The separate [structured benchmark](../uuce-agent-v1) measures exact conversions.
