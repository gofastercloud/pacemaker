# Telltale Requirements

This document defines the functional, non-functional, security, and platform requirements for **Telltale** (`telltale --version`: `0.1.2` per `src/main.blood:39`; Blood `0.0.28`, commit `1836977`). Earlier drafts used the legacy name `pacemaker` (`d7c87ff`).

Status legend:
- **Shipped (wired)** — enforced in active `telltale` daemon, CLI, MCP, API, or SDK execution paths.
- **Partial** — core feature is shipped and wired; specific hardening or parity gaps remain.
- **Staged (unwired)** — implemented and unit-tested as a standalone library module in `src/`, not yet wired into `src/main.blood` / `src/api_routes.blood`.
- **Planned** — accepted target requirement not yet implemented in code.

## Functional Requirements

| ID | Requirement | Status | Source / Ref |
| --- | --- | --- | --- |
| `FR-01` | Collect host telemetry (CPU cores, load 1m/5m/15m, CPU busy %, memory total/available/free %, swap used %, Linux PSI memory avg10, mounted filesystems, watched directory budgets, matched process prefixes, and per-UID proc capacity) in `--once` and continuous `--watch` modes. | Shipped (wired) | `src/probe.blood`, `src/probe_native.blood`, `src/daemon.blood` |
| `FR-02` | Collect platform-specific probes: Linux cgroup v2 (`memory.current`/`max`, `cpu.stat`, `pids.current`/`max`) and non-root macOS Apple Silicon GPU (`ioreg -r -d 1 -w 0 -c AGXAccelerator` `PerformanceStatistics`), `memory_pressure`, and `pmset -g therm` thermal warning/CPU speed limit. | Shipped (wired) | `src/probe_platform.blood`, `src/probe.blood` |
| `FR-03` | Detect anomalies using online Welford z-score (evaluate before update, warmup, signed direction, cooldown hysteresis), linear directory growth drift slope, and hard emergency backstops. Provide EWMA, robust MAD, least-squares slope, percentiles, and Schmitt-trigger hysteresis primitives. | Shipped (wired) | `src/stats.blood`, `src/anomaly.blood` |
| `FR-04` | Support silent Learning Mode (`--learn <duration>`, `POST /v1/learning`) that builds Welford/EWMA/MAD baselines via an O(1) circular window (`LEARN_WINDOW_CAP = 64`), suppresses statistical/drift alerts while keeping emergency backstops active (unless `--learn-mute-backstops`), persists progress atomically, and transitions automatically on maturity. | Shipped (wired) | `src/learning.blood`, `src/daemon.blood` |
| `FR-05` | Maintain a pluggable `MetricRegistry` with per-series bounded `SeriesRing` buffers, O(1) fast-path updates for existing series, strict metric/label validation, canonical escaped keys, and automatic schema discovery. | Shipped (wired) | `src/registry*.blood` |
| `FR-06` | Expose Local API v1 over `0700` UDS and optional `127.0.0.1` TCP for `/v1/capsule`, `/v1/metrics`, `/v1/query`, `/v1/subscriptions`, `/v1/alarms`, `/v1/alarms/rules`, `/v1/snooze`, `/v1/ingest`, `/v1/status`, `/v1/anomalies`, `/v1/learning`, embedded WebUI (`/`, `/ui`), and SSE `/v1/events`. | Shipped (wired) | `src/api.blood`, `src/api_routes.blood`, `src/api_http.blood`, `docs/openapi.yaml` |
| `FR-07` | Support advanced alarm rules: predictive linear runway (`runway` / `runway_lt` with `horizon_s > 0`), sustained anti-flap duration (`for_s`), composite `and`/`or` conditions (1..8), and fingerprint snooze/mute TTL windows (1..2592000 s). | Shipped (wired) | `src/alarms_advanced.blood` |
| `FR-08` | Accept external custom gauges and counters via `POST /v1/ingest` and `src/client.blood`, feeding `MetricRegistry`, Welford/EWMA/MAD anomaly scoring, SSE events, and Prometheus exposition. Omitted `ts` resolves via `resolve_ingest_ts` using `default_ts_ns` (populated by `pump_daemon_api_with_hosts` in `src/main.blood:287`). | Partial | `src/ingest.blood`, `src/api_routes.blood`, `src/main.blood` (response JSON still echoes raw `ts_ns = 0`) |
| `FR-09` | Serve unified Prometheus `/metrics` (and `/healthz`) combining host gauges, GPU/cgroup v2/thermal series, `telltale_scrapes_total` (incremented only on 200 OK `GET /metrics`), `telltale_ingest_*`, and pushed custom metrics — and record platform series into `ApiState.registry`. | Shipped (wired) | `src/metrics_http.blood`, `src/main.blood:320`, [`ADR-001`](adr/ADR-001-zero-alloc-idle-tick-and-unified-metrics.md) |
| `FR-10` | Parse declarative `telltale.toml` configuration using 1P Blood `pkg/toml` with CLI flag overrides; atomically persist and reload runtime alarms, subscriptions, and `AdvRule` entries across restarts. Snooze persistence remains out of scope. | Shipped (wired) | `src/config.blood`, [`ADR-002`](adr/ADR-002-1p-toml-and-compact-mcp-payloads.md) |
| `FR-11` | Serve a stdio MCP server (`telltale mcp`) using 1P Blood `pkg/mcp` + `pkg/mcp/stdio`: consolidated 5-verb `serve_mcp_compact` catalogue plus legacy 11-tool aliases (`telltale_tools()` at `src/mcp_tools.blood:47`), sharing `plan_tool` with 8 CLI verbs (`capsule`, `status`, `query`, `ingest`, `alarms`, `snooze`, `learn`, `mcp`) plus `bench`. | Shipped (wired) | `src/mcp_tools.blood`, `src/mcp_server.blood`, `src/cli_cmds.blood` |
| `FR-12` | Emit compact MCP tool schemas/responses and `<150`-token `GET /v1/capsule` digest (`CAPSULE_MAX_BYTES = 512`) without losing schema validity or actionability. | Shipped (wired) | `src/mcp_tools.blood`, `src/capsule.blood`, [`ADR-002`](adr/ADR-002-1p-toml-and-compact-mcp-payloads.md) |
| `FR-13` | Support opt-in AI harness collectors (`agy`, `opencode`, local Claude JSONL) computing token, cost, and quota-bucket burn rates with zero OAuth/credential access. | Shipped (wired) | `src/harness_usage.blood` |
| `FR-14` | Provide pure-Blood OTLP/HTTP JSON `gen_ai.*` receiver (`OtlpReceiver`), bounded dedup LRU, 64-bucket `LogHistogram`, `ActiveRunTable`, and FIFO-spooled `OtlpRollupExporter`. | Staged (unwired) | `src/otlp_json.blood`, `src/otlp_dedup.blood`, `src/histogram.blood`, `src/run_table.blood`, `src/otlp_transport.blood` |
| `FR-15` | Provide numeric/hash-only FinOps & safety vitals (`ContextThrashState`, `BudgetEnvelope`, `RetryLoopDetector`, `DeadmanTripwire`), write-only sandbox `telltale-ingest.sock`, CRC-32 `DiskFlightRing`, and edge-only `RollupPushConfig`. | Staged (unwired) | `src/finops.blood`, `src/deadman.blood`, `src/ingest_socket.blood`, `src/ring_disk.blood`, `src/rollup_push.blood` |

## Non-Functional Requirements

| ID | Requirement | Target / Bound | Status | Ref |
| --- | --- | --- | --- | --- |
| `NFR-01` | Bounded memory across all buffers, registries, rules, queues, and request payloads. | Fixed caps (`3600` history, `10000` registry series, `256` ingest series, `64`/ns, `64` entries/anomalies, `16 KiB` API req, `4 MiB` client reply) | Shipped (wired) | `ARCHITECTURE.md` |
| `NFR-02` | Gated idle daemon ticks: skip `collect_events` and SSE flushes when no mutation, sample generation bump, or queued anomaly is pending; cache platform probes. | `DaemonLoopGate` + `PlatformProbeCache` | Shipped (wired) | `src/main.blood`, [`ADR-001`](adr/ADR-001-zero-alloc-idle-tick-and-unified-metrics.md) |
| `NFR-03` | Deterministic, wall-clock-sleep-free unit tests using injected `now_ns` and swappable `ProbeBackend`/`EventSink`. | 0 sleeps in `*_tests.blood` | Shipped (wired) | `src/*_tests.blood` |
| `NFR-04` | Modular file size and complexity governance. | `<=600` non-blank LOC/file, complexity `<=30`, `bandage audit` clean | Shipped (wired) | `bandage.toml` |
| `NFR-05` | Standalone zero-external-coupling distribution. | Blood `0.0.28`, 1P Blood deps only (`mcp`, `mcp.stdio`, `toml`, transitive `jsonrpc`) | Shipped (wired) | `package.blood` |
| `NFR-06` | Schema parity between `src/api_routes.blood`, `src/ingest.blood`, `docs/openapi.{yaml,json}`, and generated SDKs. | `GET /v1/capsule` & version alignment still pending in `openapi.{yaml,json}` (`0.2.0`) | Partial | `docs/openapi.yaml`, `docs/API.md` |

## Security Requirements

| ID | Requirement | Status | Ref |
| --- | --- | --- | --- |
| `SR-01` | Fail-closed UID authentication: UDS listener verifies `peer.uid() == my_uid`; `current_uid_checked()` fails closed (legacy `current_uid()` returns `API_INVALID_UID`, never `0u32`); `ApiServer.start` rejects symlinks explicitly; `daemon_call` verifies non-symlink socket and server `peer.uid()`. | Shipped (wired) | `src/api_http.blood`, `src/api_http_guard.blood`, `src/mcp_client.blood`, [`SDR-001`](sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) |
| `SR-02` | Hardened durable state persistence: `state_dir` must be a non-symlink directory with exact mode `0700`; state files written via `0600` `AtomicFile` with `abort()` on error and `SyncMode.Ordered`. Reads verify regular non-symlink files, though `Fs.read_text` lacks an explicit byte cap. | Partial | `src/config.blood`, `src/learning.blood`, [`SDR-001`](sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) |
| `SR-03` | Loopback CSRF & DNS-rebinding protection: validate `Host`, `Origin`, and `Sec-Fetch-Site` on `ApiServer` (plus opt-in `TELLTALE_API_ALLOWED_HOSTS` / `TELLTALE_API_TAILNET_READONLY_WEBUI`, default off/fail-closed). `MetricsServer.bind` still permits non-loopback `TELLTALE_METRICS_ADDR` without an explicit opt-in guard. | Partial | `src/api_http_guard.blood`, `src/api_http.blood`, `src/metrics_http.blood`, [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `SR-04` | Bounded ingest & label cardinality: enforce caps on metric-name length, label count per series, label key/value byte length, form-parameter count, finite floats on all thresholds/values, `<namespace>_<name>` isolation, reserved prefix protection, and per-namespace `max_series` (`64` default within `256` global). | Shipped (wired) | `src/ingest.blood`, `src/ingest_auth.blood`, `src/registry_schema.blood`, `src/api_routes.blood`, [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `SR-05` | Bounded OS probes & harness subprocesses: enforce end-to-end finite deadline (`5 s`), stdout byte cap (`256 KiB`), `own_group: true`, `reset_sigpipe: true`, `--` option separator, and bounded JSONL reads (`64` files / `1 MiB` file / `4 MiB` total). | Shipped (wired) | `src/probe_cmd.blood`, `src/probe_du.blood`, `src/harness_usage.blood`, [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `SR-06` | Bounded HTTP I/O on all TCP/UDS listeners: byte-accurate `api_read_request` (`16 KiB` cap) and shared `http_wire` (`8 KiB` head, `50 ms` deadlines, `128` poll/retry cap) across both `MetricsServer` and `ApiServer`. | Shipped (wired) | `src/http_wire.blood`, `src/metrics_http.blood`, `src/api_http_guard.blood`, [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
| `SR-07` | Zero OAuth/credential access in all code paths, including opt-in AI harness collectors. | Shipped (wired) | `src/harness_usage.blood` |

## Platform & Compatibility Requirements

| ID | Requirement | Status | Notes |
| --- | --- | --- | --- |
| `PR-01` | Linux parity via direct `/proc` reads (`/proc/loadavg`, `/proc/meminfo`, `/proc/stat`, `/proc/pressure/memory`) and `/sys/fs/cgroup/*` v2 probes. | Shipped (wired) | Graceful `None` when cgroup v2 files are absent |
| `PR-02` | macOS parity via zero-fork native probes (`statvfs`, `sysctlbyname`, `mach_host_self`, `host_statistics64`, `getloadavg`) plus non-root `ioreg -c AGXAccelerator`, `memory_pressure`, and `pmset -g therm`. | Shipped (wired) | Degrades missing GPU/thermal fields cleanly |
| `PR-03` | POSIX disk/process utilities (`df -k --`, `du -sk --`, `ps -eo pid,pcpu,rss,comm`). | Shipped (wired) | `--` prevents option injection |
| `PR-04` | Documentation and user-facing prose use Australian English spelling. | Shipped (wired) | Applies across governance docs, ADRs, SDRs, and README |

## Traceability Summary

| Concern | Requirements | Threat Model | Decision Record |
| --- | --- | --- | --- |
| Idle ticks & unified metrics | `FR-09`, `NFR-02` | `T-10`, `T-12` | [`ADR-001`](adr/ADR-001-zero-alloc-idle-tick-and-unified-metrics.md) |
| 1P `pkg/toml` & compact MCP | `FR-10`, `FR-11`, `FR-12`, `NFR-05`, `NFR-06` | `T-12` | [`ADR-002`](adr/ADR-002-1p-toml-and-compact-mcp-payloads.md) |
| UID auth & `0700`/`0600` state | `SR-01`, `SR-02` | `T-01`, `T-02`, `T-04`, `T-07` | [`SDR-001`](sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) |
| CSRF, ingest bounds, bounded I/O/probes | `FR-08`, `SR-03`, `SR-04`, `SR-05`, `SR-06` | `T-03`, `T-05`, `T-06`, `T-09`, `T-10`, `T-11` | [`SDR-002`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) |
