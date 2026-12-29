# ADR-002: First-Party `pkg/toml` Configuration and Compact MCP Payloads

- **Status:** Partially Accepted (1P `pkg/toml` **Implemented** in `d7c87ff`; compact MCP payloads & anomaly alignment **Proposed**)
- **Date:** 2026-12-29
- **Related:** [`ARCHITECTURE.md`](../../ARCHITECTURE.md), [`docs/REQUIREMENTS.md`](../REQUIREMENTS.md) (`FR-10`, `FR-11`, `FR-12`, `NFR-05`, `NFR-06`), [`docs/THREAT_MODEL.md`](../THREAT_MODEL.md) (`T-12`)

## Context

1. **Configuration parsing (resolved in `d7c87ff`):** `pacemaker` previously shipped a hand-rolled TOML parser in `src/config.blood`. Maintaining a bespoke parser risked edge-case divergence (escaping, array-of-tables, numeric syntax, duplicate keys) and duplicated standard functionality already available in first-party Blood `0.0.25`.
2. **MCP token bloat (open Carbon review finding):** `src/mcp_tools.blood` serves 11 MCP tools and 7 CLI verbs via `plan_tool`. Currently:
   - `to_tool_result` (lines 275–282) returns **both** `content: [.Text { text: o.body.clone() }]` **and** `structured: .Some(obj)` containing the **exact same JSON payload**, imposing ~**2× token duplication** on every single MCP tool call.
   - Tool catalogue schemas contain verbose prose descriptions sent on every `tools/list` turn.
   - `pacemaker_query_series` defaults to `n = 60` (max `3600`) full `[19-digit-ts_ns, unrounded-float]` pairs; `pacemaker_list_alarms` joins full verbose `alarms` and `rules` payloads.
   - `README.md` still reports `deps: []`, out of sync with `package.blood` / `package.lock`.
3. **Anomaly schema divergence:** `src/api.blood` (`ingest_request`) pushes `{"type":"ingest_anomaly","name":...,"labels":...,"ts":...,"value":...}` into `st.anomalies`, omitting `welford_z`, `ewma_mean`, and `mad_z`, whereas `src/ingest.blood` (`format_anomaly_event`) and [`docs/api-schema.json`](../api-schema.json) emit those statistical fields.

## Decision

1. **Standardise on 1P Blood `pkg/toml` (Implemented):**
   - Use `toml.parse(text)` from Blood `0.0.25` `pkg/toml` (BLAKE3-pinned in [`package.lock`](../../package.lock)) as the sole parser for `pacemaker.toml`.
   - Enforce strict key allow-lists (`check_entries`), typed extractors (`as_str`, `as_u64`, `as_f64`, `as_bool`, `as_str_list`), `is_finite` float checks, metric-name validation, `API_MAX_ENTRIES` caps, and `line:col` parse errors.
   - Update `README.md` in a follow-up docs task to reflect the actual 1P Blood deps (`mcp`, `mcp.stdio`, `toml`, transitive `jsonrpc`).
2. **Compact MCP payloads targeting >50% token reduction (Proposed):**
   - **Eliminate 2× duplication in `to_tool_result`:** Return either `structuredContent` with a terse one-line text summary (e.g. `"ok: 12 metrics"`, `"ok: 60 pts"`, `"ok: id=3"`) **or** compact JSON in `content[].text` only — never repeat the full JSON object in both fields. Eliminating duplication alone cuts response tokens by ~**45–50%**.
   - **Compact response shapes for high-volume tools:**
     - `pacemaker_query_series`: add an optional `compact` mode (default `true` on MCP, preserving raw JSON on CLI/HTTP) returning delta-encoded timestamps from `t0` (`{"n":...,"t0":...,"dt":[...],"v":[...]}`) and rounded floats, plus a tighter default `n` (`30` or downsampled summary `min`/`max`/`p50`/`p95`/`last`).
     - `pacemaker_list_metrics` / `pacemaker_list_alarms` / `pacemaker_list_anomalies`: omit redundant default fields (`labels: {}`, `firing: false`, `snoozed: false`, `horizon_s: 0`, `for_s: 0`) in compact MCP view while keeping full canonical objects on Local API v1.
     - Trim `pacemaker_tools()` tool descriptions to crisp single-clause hints without losing parameter constraints or enum documentation.
   - **Keep `plan_tool` shared:** Preserve a single request-planning layer across MCP tools and CLI verbs so semantics never drift.
3. **Align `ingest_anomaly` payload shape (Proposed):**
   - Reuse `IngestEngine`'s formatted `ingest_anomaly` JSON (including `welford_z`, `ewma_mean`, `mad_z`, and optional `labels`) when pushing into `ApiState.anomalies`, matching [`docs/api-schema.json`](../api-schema.json).

### Estimated Token Impact (Illustrative, Structure-Based)

*Estimates compare typical tool responses in `src/mcp_tools.blood` before vs after removing `content` + `structuredContent` duplication and applying compact projection (no fabricated benchmark run claimed).*

| Surface | Current (`d7c87ff`) | Target (Compact MCP) | Expected Reduction |
| --- | --- | --- | --- |
| `pacemaker_status` / `pacemaker_learning_status` | Full JSON in `content` + identical `structuredContent` (2×) | Terse summary text + `structuredContent` (1×) | ~45–50% |
| `pacemaker_list_alarms` | Full verbose `alarms` + `rules` duplicated (2×) | Summary text + omitted false/zero defaults (1×) | ~55–65% |
| `pacemaker_query_series` (`n=60`) | Full 19-digit `ts_ns` array duplicated (2×) | Delta `dt` + rounded values, single payload (1×) | ~65–75% |
| `tools/list` catalog (11 tools) | Verbose multi-sentence descriptions | Crisp single-clause descriptions | ~25–35% |

## Alternatives Considered

- **Retain hand-rolled TOML parser:** Rejected — unnecessary maintenance burden when 1P `pkg/toml` is already part of the pinned Blood `0.0.25` toolchain.
- **Keep both full JSON text and `structuredContent` for legacy MCP clients:** Rejected — doubles token expenditure for every modern MCP client; a short human summary line satisfies text-only readers at negligible token cost.
- **Change Local API v1 wire format to compact keys:** Rejected — breaks existing `pacemaker.client`, `docs/api-schema.json`, and external Python/TypeScript/Go callers. Compact projection belongs at the MCP adapter boundary.

## Consequences

- **Positive:** Strict standards-compliant TOML config parsing with minimal code (`src/config.blood` <=400 LOC); **>50% MCP response token reduction** across common agent monitoring loops; single canonical `ingest_anomaly` shape.
- **Trade-offs:** Slight adapter logic inside `src/mcp_tools.blood` to produce compact summaries while leaving Local API v1 and CLI JSON unchanged. Note: if a text-only MCP client ignores `structuredContent`, provide an opt-in `--raw-text` / `raw: true` fallback.

## Verification Plan

- Deterministic unit test measuring serialised byte length of `to_tool_result` (and `pacemaker_tools()` schema JSON) for representative fixtures (`status`, `list_alarms`, `query_series`), asserting >50% reduction relative to the duplicated baseline.
- Test asserting `ApiState.anomalies` contains `welford_z`, `ewma_mean`, and `mad_z` matching `docs/api-schema.json`.
- Zero wall-clock sleeps; keep all files `<=600` non-blank LOC and pass `blood check && blood test && bandage audit`.
