# Pacemaker Requirements

This document defines the functional, non-functional, security, and platform requirements for `pacemaker` v0.1.0, reflecting both shipped behaviour (commit `d7c87ff`) and open Carbon review requirements.

Status legend:
- **Implemented** — present and enforced in HEAD (`d7c87ff`).
- **Partial** — core feature exists; specific hardening or unification gaps remain.
- **Planned** — accepted target requirement not yet implemented in code.

## Functional Requirements

| ID | Requirement | Status | Source / Ref |
| --- | --- | --- | --- |
| `FR-01` | Collect host telemetry (CPU cores, load 1m/5m/15m, CPU busy %, memory total/available/free %, swap used %, Linux PSI memory avg10, mounted filesystems, watched directory budgets, matched process prefixes) in `--once` and continuous `--watch` (`pacemakerd`) modes. | Implemented | `src/probe.blood`, `src/daemon.blood` |
| `FR-02` | Collect platform-specific probes: Linux cgroup v2 (`memory.current`/`max`, `cpu.stat`, `pids.current`/`max`) and non-root macOS Apple Silicon GPU (`ioreg -r -d 1 -w 0 -c AGXAccelerator` `PerformanceStatistics`), `memory_pressure`, and `pmset -g therm` thermal warning/CPU speed limit. | Implemented | `src/probe_platform.blood`, `src/probe.blood` |
| `FR-03` | Detect anomalies using online Welford z-score (evaluate before update, warmup, signed direction, cooldown hysteresis), linear directory growth drift slope, and hard emergency backstops. Provide EWMA, robust MAD, least-squares slope, percentiles, and Schmitt-trigger hysteresis primitives. | Implemented | `src/stats.blood`, `src/anomaly.blood` |
| `FR-04` | Support silent Learning Mode (`--learn <duration>`, `POST /v1/learning`) that builds Welford/EWMA/MAD baselines via an O(1) circular window (`LEARN_WINDOW_CAP = 64`), suppresses statistical/drift alerts while keeping emergency backstops active (unless `--learn-mute-backstops`), persists progress atomically, and transitions automatically on maturity. | Implemented | `src/learning.blood`, `src/daemon.blood` |
| `FR-05` | Maintain a pluggable `MetricRegistry` with per-series bounded `SeriesRing` buffers, O(1) fast-path updates for existing series, strict metric/label validation, canonical escaped keys, and automatic schema discovery. | Implemented | `src/registry*.blood` |
| `FR-06` | Expose Local API v1 over `0700` UDS and optional `127.0.0.1` TCP for `/v1/metrics`, `/v1/query`, `/v1/subscriptions`, `/v1/alarms`, `/v1/alarms/rules`, `/v1/snooze`, `/v1/ingest`, `/v1/status`, `/v1/anomalies`, `/v1/learning`, and SSE `/v1/events`. | Partial | `src/api.blood`, `src/api_http.blood`, `docs/api-schema.json` |
| `FR-07` | Support advanced alarm rules: predictive linear runway (`runway` / `runway_lt` with `horizon_s > 0`), sustained anti-flap duration (`for_s`), composite `and`/`or` conditions (1..8), and fingerprint snooze/mute TTL windows (1..2592000 s). | Implemented | `src/alarms_advanced.blood` |
| `FR-08` | Accept external custom gauges and counters via `POST /v1/ingest` and `pacemaker.client` helpers (`client_ingest`, `client_push_gauge`, `client_push_counter`), feeding `MetricRegistry`, Welford/EWMA/MAD anomaly scoring, SSE events, and Prometheus exposition. Omitted `ts` shall default to `Clock.now()` ns (currently `0u64`). | Partial | `src/ingest.blood`, `src/api.blood`, [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `FR-09` | Serve unified Prometheus `/metrics` (and `/healthz`) combining host gauges, GPU/cgroup v2/thermal series, `pacemaker_scrapes_total` (incremented only on 200 OK `GET /metrics`), `pacemaker_ingest_*`, and pushed custom metrics — and record platform series into `ApiState.registry`. | Partial | `src/metrics_http.blood`, [`ADR-001`](adr/ADR-001-zero-alloc-idle-tick-and-unified-metrics.md) |
| `FR-10` | Parse declarative `pacemaker.toml` configuration using 1P Blood `pkg/toml` with CLI flag overrides; atomically persist and reload runtime alarms, subscriptions, and `AdvRule` entries across restarts. Snooze persistence is out of scope for v0.1.0. | Implemented | `src/config.blood`, [`ADR-002`](adr/ADR-002-1p-toml-and-compact-mcp-payloads.md) |
| `FR-11` | Serve a stdio MCP server (`pacemaker mcp`) using 1P Blood `pkg/mcp` + `pkg/mcp/stdio` exposing 11 tools and 7 matching CLI verbs (`status`, `query`, `ingest`, `alarms`, `snooze`, `learn`, `mcp`) sharing `plan_tool`. | Implemented | `src/mcp_server.blood`, `src/mcp_tools.blood`, `src/cli_cmds.blood` |
| `FR-12` | Emit compact MCP tool responses achieving **>50% token reduction** relative to duplicated `content[].text` + `structuredContent` JSON payloads, without losing schema validity or actionability. | Planned | `src/mcp_tools.blood`, [`ADR-002`](adr/ADR-002-1p-toml-and-compact-mcp-payloads.md) |
| `FR-13` | Support opt-in AI harness collectors (`agy`, `opencode`, local Claude JSONL) computing token, cost, and quota-bucket burn rates with zero OAuth/credential access. | Implemented | `src/harness_usage.blood` |

## Non-Functional Requirements

| ID | Requirement | Target / Bound | Status | Ref |
| --- | --- | --- | --- | --- |
| `NFR-01` | Bounded memory across all buffers, registries, rules, queues, and request payloads. | Fixed caps (`3600` history, `10000` registry series, `256` ingest series, `64` entries/anomalies, `16 KiB` API req, `4 MiB` client reply) | Implemented | `ARCHITECTURE.md` |
| `NFR-02` | Zero-allocation idle daemon ticks: do not allocate transient registries, run platform probe subprocesses, encode unchanged `runtime.state`, or allocate event buffers when no client/event/change is pending. | 0 steady-state probe spawns & 0 redundant encodes/allocations per idle slice | Planned | [`ADR-001`](adr/ADR-001-zero-alloc-idle-tick-and-unified-metrics.md) |
| `NFR-03` | Deterministic, wall-clock-sleep-free unit tests using injected `now_ns` and swappable `ProbeBackend`/`EventSink`. | 0 sleeps in `*_tests.blood` | Implemented | `src/*_tests.blood` |
| `NFR-04` | Modular file size and complexity governance. | `<=600` non-blank LOC/file (preferred `<=450`), complexity `<=30`, `bandage audit` clean | Implemented | `bandage.toml` |
| `NFR-05` | Standalone zero-external-coupling distribution. | Blood `0.0.25+`, 1P Blood deps only (`mcp`, `mcp.stdio`, `toml`, transitive `jsonrpc`) | Implemented | `package.blood` |
| `NFR-06` | Schema parity between `src/api.blood`, `src/ingest.blood`, and `docs/api-schema.json` (including `/v1/status`, `/v1/anomalies`, `/v1/learning`, and canonical `ingest_anomaly` shape). | 100% route & payload parity | Partial | `docs/api-schema.json` |

## Security Requirements

| ID | Requirement | Status | Ref |
| --- | --- | --- | --- |
| `SR-01` | Fail-closed UID authentication: UDS listener verifies `peer.uid() == my_uid`; self-UID lookup must fail closed (never fall back to `0u32`); `ApiServer.start` rejects symlinks explicitly; `daemon_call` verifies non-symlink socket and server `peer.uid()`. | Partial | `src/api_http.blood`, `src/mcp_client.blood`, [`SDR-001`](sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) |
| `SR-02` | Hardened durable state persistence: `state_dir` must be a non-symlink directory with exact mode `0700`; state files written via `0600` `AtomicFile` with `abort()` on error and `SyncMode.Ordered`. Reads shall verify regular non-symlink files and enforce a finite byte cap. | Partial | `src/config.blood`, `src/learning.blood`, [`SDR-001`](sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) |
| `SR-03` | Loopback CSRF & DNS-rebinding protection: validate `Host`, reject cross-origin `Origin`, and reject `Sec-Fetch-Site: cross-site` on loopback HTTP endpoints (`api_http.blood` and `metrics_http.blood`); require explicit opt-in for non-loopback `PACEMAKER_METRICS_ADDR`. | Planned | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `SR-04` | Bounded ingest & label cardinality: enforce caps on metric-name length, label count per series, label key/value byte length, form-parameter count, finite floats on all thresholds/values, and `max_series`. | Partial | `src/ingest.blood`, `src/registry_schema.blood`, `src/api.blood`, [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `SR-05` | Bounded OS probes & harness subprocesses: enforce end-to-end finite deadline, stdout byte cap, `own_group: true`, abort-on-timeout, `--` option separator, and bounded file reads across both `src/probe.blood` and `src/harness_usage.blood`. | Partial | `src/probe.blood`, `src/harness_usage.blood`, [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `SR-06` | Bounded HTTP I/O on all TCP/UDS listeners: header/body read loop with deadline and size cap plus full-response `WouldBlock` retry write loop on both `metrics_http.blood` and `api_http.blood`. | Partial | `src/metrics_http.blood`, `src/api_http.blood`, [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `SR-07` | Zero OAuth/credential access in all code paths, including opt-in AI harness collectors. | Implemented | `src/harness_usage.blood` |

## Platform & Compatibility Requirements

| ID | Requirement | Status | Notes |
| --- | --- | --- | --- |
| `PR-01` | Linux parity via direct `/proc` reads (`/proc/loadavg`, `/proc/meminfo`, `/proc/stat`, `/proc/pressure/memory`) and `/sys/fs/cgroup/*` v2 probes. | Implemented | Graceful `None` when cgroup v2 files are absent |
| `PR-02` | macOS parity via non-root `sysctl`, `vm_stat`, `ioreg -c AGXAccelerator`, `memory_pressure`, and `pmset -g therm` (static `hw.ncpu`/`hw.memsize` cached once). | Implemented | Degrades missing GPU/thermal fields cleanly |
| `PR-03` | POSIX disk/process utilities (`df -k --`, `du -sk --`, `ps -eo pid,pcpu,rss,comm`). | Implemented | `--` prevents option injection |
| `PR-04` | Documentation and user-facing prose use Australian English spelling. | Implemented | Applies across all governance docs, ADRs, SDRs, and README |

## Traceability Summary

| Concern | Requirements | Threat Model | Decision Record |
| --- | --- | --- | --- |
| Idle ticks & unified metrics | `FR-09`, `NFR-02` | `T-10`, `T-12` | [`ADR-001`](adr/ADR-001-zero-alloc-idle-tick-and-unified-metrics.md) |
| 1P `pkg/toml` & compact MCP | `FR-10`, `FR-11`, `FR-12`, `NFR-05`, `NFR-06` | `T-12` | [`ADR-002`](adr/ADR-002-1p-toml-and-compact-mcp-payloads.md) |
| UID auth & `0700`/`0600` state | `SR-01`, `SR-02` | `T-01`, `T-02`, `T-04`, `T-07` | [`SDR-001`](sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) |
| CSRF, ingest bounds, bounded I/O/probes | `FR-08`, `SR-03`, `SR-04`, `SR-05`, `SR-06` | `T-03`, `T-05`, `T-06`, `T-09`, `T-10`, `T-11` | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
