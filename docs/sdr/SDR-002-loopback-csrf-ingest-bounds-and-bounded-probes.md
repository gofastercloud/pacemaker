# SDR-002: Loopback CSRF Protection, Ingest Bounds, `Clock.now()` Default, and Bounded Probes

- **Status:** Partially Implemented (OS probe timeouts/caps, `--` separators, `INGEST_MAX_SERIES`, and Prometheus HTTP I/O bounds **Implemented** in `d7c87ff`; CSRF headers, label/param bounds, `Clock.now()` default `ts_ns`, bounded harness subprocesses/JSONL, and bounded `api_http.blood` I/O **Proposed**)
- **Date:** 2026-12-29
- **Related:** [`SECURITY.md`](../../SECURITY.md) (`SEC-02`, `SEC-03`, `SEC-04`, `SEC-05`, `SEC-06`), [`docs/THREAT_MODEL.md`](../THREAT_MODEL.md) (`T-03`, `T-05`, `T-06`, `T-08`, `T-09`, `T-10`, `T-11`), [`docs/REQUIREMENTS.md`](../REQUIREMENTS.md) (`FR-08`, `SR-03`, `SR-04`, `SR-05`, `SR-06`), [`docs/api-schema.json`](../api-schema.json)

## Context

`pacemakerd` accepts local HTTP/1.1 traffic (optional `127.0.0.1` API TCP and optional Prometheus `MetricsServer`), ingests external custom metrics via `POST /v1/ingest`, and spawns OS/AI-harness child processes. While core probe and Prometheus I/O bounds are implemented, Carbon review identified four cohesive gaps:

1. **Loopback CSRF & DNS rebinding (`src/api_http.blood`, `src/metrics_http.blood`):** Neither server validates `Host`, `Origin`, or `Sec-Fetch-Site`. A hostile web page can attempt DNS rebinding or cross-origin requests to `127.0.0.1:<port>` (mutating alarms, rules, snoozes, Learning Mode, or pushing spoofed metrics; reading `/v1/*` or `/v1/events`). Additionally, `MetricsServer.bind` accepts non-loopback `PACEMAKER_METRICS_ADDR` (e.g. `0.0.0.0:9408`) without an explicit opt-in guard.
2. **Ingest/label bounds & `ts_ns = 0` default (`src/registry_schema.blood`, `src/api.blood`, `src/ingest.blood`):**
   - `validate_metric_name` / `validate_label_key` validate character sets and duplicate keys, and `IngestEngine` caps distinct series (`INGEST_MAX_SERIES = 256`), events (`64`), and MAD window (`32`). However, there are no explicit caps on metric-name length, labels per series, label key/value byte length, or form-parameter count in `parse_params`.
   - `create_alarm` and `parse_cond` in `src/api.blood` do not call `is_finite_f64` on parsed thresholds (unlike `src/config.blood`).
   - Omitted `ts` in `POST /v1/ingest` defaults to `0u64` (`src/api.blood`, `src/client.blood`, `src/mcp_tools.blood`), corrupting chronological ordering, subscription `last_ts` cursors, and runway linear fits.
3. **Unbounded harness subprocesses & JSONL reads (`src/harness_usage.blood`):** While `src/probe.blood` uses `run_cmd_stdout_bounded` (`5 s`, `256 KiB`, `own_group: true`, `child.abort()`) and `read_text_bounded`, `run_harness_cmd` in `src/harness_usage.blood` still calls unbounded `std.sys.Process.run(cmd)`, and `collect_claude_jsonl` uses unbounded `walk_dir` and `std.sys.Fs.read_text`.
4. **Single-read / unretried write on Local API (`src/api_http.blood`):** Unlike `metrics_http.blood` (`recv_http_head_fd` and `send_all_fd`), `api_http.blood` `serve_conn` issues a single `Fs.read_some` without a header/body loop or deadline and discards partial/`WouldBlock` write errors.

## Decision

### 1. Loopback `Origin` / `Host` / `Sec-Fetch-Site` CSRF Protection (Proposed)

- Apply a shared `validate_loopback_headers(headers, expected_port)` check to all TCP requests on `api_http.blood` (and `Host` / `Origin` check on `metrics_http.blood`):
  - **`Host` header:** Require authority to match loopback (`127.0.0.1`, `localhost`, or `[::1]`, optionally with `:<expected_port>`). Reject missing/foreign `Host` with `403 Forbidden` (blocks DNS rebinding).
  - **`Origin` header:** If present, reject any value that does not match `http://127.0.0.1:<port>`, `http://localhost:<port>`, or `http://[::1]:<port>` with `403 Forbidden`. Non-browser CLI/SDK callers omit `Origin` and remain unaffected.
  - **`Sec-Fetch-Site` header:** If present and equal to `cross-site`, reject with `403 Forbidden`.
- **UDS requests** bypass `Origin`/`Host` checks (already gated by `0700` socket mode and fail-closed peer UID per [`SDR-001`](SDR-001-uds-uid-failclosed-and-0600-state.md)), though malformed headers remain `400 Bad Request`.
- **Non-loopback Prometheus bind guard:** Refuse non-loopback `PACEMAKER_METRICS_ADDR` / `prometheus_bind` unless the operator explicitly sets an opt-in acknowledgement (e.g. `PACEMAKER_METRICS_ALLOW_NON_LOOPBACK=1`).

### 2. Bounded Ingest, Label Cardinality & `Clock.now()` `ts_ns` Default (Proposed)

- Add explicit constants and enforcement in `src/registry_schema.blood` and `src/api.blood`:
  - `MAX_METRIC_NAME_LEN = 128` bytes
  - `MAX_LABEL_KEY_LEN = 64` bytes
  - `MAX_LABEL_VALUE_LEN = 256` bytes
  - `MAX_LABELS_PER_SERIES = 16` labels
  - `API_MAX_PARAMS = 64` form parameters per request
- Reject violations with `400 Bad Request` before inserting into `MetricRegistry` or `IngestEngine`.
- Call `is_finite_f64` on `create_alarm` and `parse_cond` thresholds in `src/api.blood` (reject `NaN` / `±Inf` with `400`).
- **Default `ts` to `Clock.now()` ns:** When `ts` is omitted on `POST /v1/ingest`, populate `ts_ns = std.sys.Clock.now()` (keeping `handle_request_at(..., now_ns)` pure/injectable for deterministic tests). Explicit caller-supplied `ts` continues to be accepted for historical backfills and deterministic tests.
- Update `parse_params` to split on the *first* `=` only (preserving values containing `=`) and percent-decode safely without double-decoding.

### 3. Bounded Probe & Harness Subprocesses (Partial -> Proposed)

- **Retain (Implemented):** `src/probe.blood` `run_cmd_stdout_bounded` (`DEFAULT_PROBE_TIMEOUT_MS = 5000`, `DEFAULT_PROBE_MAX_BYTES = 262144`, `own_group: true`, `reset_sigpipe: true`, single end-to-end deadline, `child.abort()`), `read_text_bounded`, and `--` separators on `df`/`du`.
- **Migrate `src/harness_usage.blood` (Proposed):** Replace `std.sys.Process.run` inside `run_harness_cmd` with `run_cmd_stdout_bounded` (using a dedicated harness timeout/cap, e.g. `10 s` / `1 MiB`), ensuring hung `agy` or `opencode` CLIs are aborted cleanly without stalling `pacemakerd`.
- **Bound Claude JSONL scanning (Proposed):** Cap `collect_claude_jsonl` by max file count (e.g. `256` `.jsonl` files) and replace unbounded `Fs.read_text` with `read_text_bounded` (e.g. `4 MiB` per file), skipping oversized entries gracefully.

### 4. Bounded Local API HTTP I/O (Proposed)

- Reuse `HeadReaderState` / `recv_http_head_fd` and `WriteLoopState` / `send_all_fd` patterns from `src/metrics_http.blood` in `src/api_http.blood` `serve_conn` (with `API_MAX_REQUEST = 16384` total cap, bounded header+body read deadline, and bounded `WouldBlock` write retry loop failing closed on error).
- Return `403` cleanly in `reason_of` (`"Forbidden"`) alongside existing `200`, `201`, `400`, `404`, `405`, `429`.

## Verification Plan

- Deterministic unit tests for `validate_loopback_headers`: accepts `127.0.0.1:<port>` with no `Origin`, rejects foreign `Host: evil.example` (`403`), cross-origin `Origin: https://evil.example` (`403`), and `Sec-Fetch-Site: cross-site` (`403`).
- Unit tests verifying metric-name length, label count, label key/value length, param count, and non-finite threshold rejection (`400`).
- Unit test verifying omitted `ts` on `POST /v1/ingest` populates injected `now_ns` (and explicit `ts` is preserved).
- Unit test verifying `run_harness_cmd` enforces timeout/output cap and `collect_claude_jsonl` skips oversized files.
- Unit test verifying `api_http.blood` handles partial/silent reads and `WouldBlock` writes deterministically via `HeadReaderState`/`WriteLoopState`.
- Zero wall-clock sleeps; verify with `blood check && blood test && bandage audit`.
