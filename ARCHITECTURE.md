# Telltale Architecture

**Telltale** (`telltale.bordersquirrel.io`, `gofastercloud/telltale`) is a standalone Blood-native (`0.0.28`) system monitor, bounded metric registry, statistical anomaly detector, lightweight WebUI, and local observability daemon for macOS and Linux. It has **zero third-party dependencies** and **zero external orchestrator coupling**.

Authoritative manifests: [`package.blood`](package.blood) (`bordersquirrel_telltale`, package version `0.1.0`, toolchain `0.0.28`, `entry: "telltale.main"`), [`package.lock`](package.lock) (first-party BLAKE3-pinned `mcp`, `mcp.stdio`, `toml`, and transitive `jsonrpc`). Read-only OS probe FFI symbols: `statvfs`, `sysctlbyname`, `mach_host_self`, `host_statistics64`, `getloadavg`.

> **Version alignment note:** The authoritative CLI `--version` string is `telltale 0.1.2` (`src/main.blood:39`). Residual version drift exists in [`package.blood`](package.blood) (`0.1.0`), `usage_text()` (`src/daemon.blood:323`, `0.1.0`), `new_session()` (`src/mcp_server.blood:8`, `0.1.0`), `serve_mcp_compact()` (`src/mcp_tools.blood:87`, `0.3.0`), and [`docs/openapi.yaml`](docs/openapi.yaml)/[`docs/openapi.json`](docs/openapi.json) (`0.2.0`). All internal Blood modules declare `namespace telltale`.

## High-Level Data Flow

```mermaid
flowchart LR
    Native["Native OS Probes (probe_native.blood)\nstatvfs · sysctlbyname · mach_host_self · getloadavg"] --> Engine["TelltaleEngine (daemon.blood)\nHistoryRing · Proc Capacity"]
    Fallback["Bounded Fallback & du Probes\nprobe.blood · probe_cmd.blood · probe_du.blood"] --> Engine
    Platform["Platform Probes (probe_platform.blood)\nApple AGX GPU · thermal · cgroup v2"] --> Engine
    Harness["Opt-in Harness Collectors\nharness_usage.blood"] --> Engine
    Engine --> Learn["LearningState (learning.blood)\nO(1) Baseline · 0600 AtomicFile"]
    Engine --> Anomaly["AnomalyDetector (anomaly.blood)\nWelford z-score · Drift · Backstops"]
    Anomaly --> Out["EventSink (stdout · --notify-uds)"]
    Engine --> ApiState["ApiState (api.blood · api_routes.blood)\nMetricRegistry · IngestEngine · AdvEngine · PressureTracker"]
    Ingest["POST /v1/ingest + IngestAuth\nSO_PEERCRED · SHA-256 Bearer · Namespaces"] --> ApiState
    ApiState --> MetricsSrv["MetricsServer (metrics_http.blood)\n/metrics · /healthz via http_wire"]
    ApiState --> ApiHttp["ApiServer (api_http.blood · api_http_guard.blood)\n0700 UDS · 127.0.0.1 CSRF · SSE · /v1/capsule · WebUI"]
    ApiHttp --> WebUI["Embedded WebUI (webui.blood · webui_custom.blood)\n<28 KiB Zero-CDN · Host + Namespace SVG Panel"]
    ApiHttp --> Clients["CLI Verbs (9) · telltale mcp (5-verb compact / 11-tool compat)\nPython / TS / Go / Rust / Blood SDKs"]
    Spec["OpenAPI 3.1.0\ndocs/openapi.{yaml,json}"] --> Gen["scripts/gen_sdk.py"]
    Gen --> Clients

    subgraph LibV03V05["Staged (Unwired) Library Modules — Tested, Pending Daemon Wiring"]
        Otlp["OtlpReceiver (otlp_json.blood)\nResponseDedup · ActiveRunTable · LogHistogram"] --> RollupExp["OtlpRollupExporter (otlp_transport.blood)\nFIFO Spool · Loopback/TLS Guard"]
        FinOps["FinOps & Safety\nfinops.blood · deadman.blood"]
        Sandbox["IngestSocketServer (ingest_socket.blood)\ntelltale-ingest.sock · 0600 Write-Only"]
        DiskRing["DiskFlightRing (ring_disk.blood)\n4–16 MiB Circular CRC32 Ring"]
        EdgePush["RollupPushConfig (rollup_push.blood)\n60s Edge/CI OTLP Push"]
    end
```

## Module Layout (`src/`)

| Domain | Modules | Responsibility |
| --- | --- | --- |
| Entrypoint, loop & CLI | `main.blood`, `daemon.blood`, `cli_cmds.blood`, `types.blood` | CLI parsing, `TelltaleEngine` tick loop, `DaemonLoopGate` 10 Hz idle gating, platform metric unification into `ApiState.registry`, `--once` / `--watch`, 8 CLI verbs (`capsule`, `status`, `query`, `ingest`, `alarms`, `snooze`, `learn`, `mcp`) plus `bench` (9 subcommands) |
| Config & persistence | `config.blood` | First-party `pkg/toml` config parser, `[[ingest.namespaces]]` grant parsing, `0700` non-symlink directory checks, `0600` durable `AtomicFile` persistence (`telltale-runtime-v1`, `telltale-learning-v1`) |
| Host & platform probes | `probe.blood`, `probe_native.blood`, `probe_cmd.blood`, `probe_du.blood`, `probe_platform.blood`, `parse_linux.blood`, `parse_macos.blood` | Zero-fork native OS probes (fail-closed `.None`), `host_load_per_core` / `host_proc_count` / `host_proc_limit` / `host_proc_pressure_pct` capacity telemetry, bounded subprocess runner (`5 s` / `256 KiB`), transient `ENOENT`/`du` exit-1 handling, Linux `/proc` & cgroup v2 (`telltale_cgroup_*`), Apple AGX GPU (`telltale_gpu_*`) & thermal |
| Statistics & learning | `stats.blood`, `ring.blood`, `anomaly.blood`, `learning.blood` | Online Welford z-score, EWMA, robust MAD, least-squares slope (u64 underflow guarded), percentiles, Schmitt-trigger hysteresis, fixed `HistoryRing`, silent Learning Mode with O(1) circular `Baseline` window (`0600` persistence) |
| Metric registry & ingest | `registry.blood`, `registry_ring.blood`, `registry_schema.blood`, `ingest.blood`, `ingest_auth.blood`, `ingest_auth_crypto.blood` | O(1) steady-state `MetricRegistry`, bounded name/label lengths, `IngestEngine` (Welford/EWMA/MAD, monotonic counters, `labels` on SSE `ingest_anomaly`), mandatory `<namespace>_<name>` isolation, reserved built-in prefixes, `SO_PEERCRED` & constant-time SHA-256 Bearer auth, `telltale_ingest_auth_denied_total{reason}` |
| Local API, transport & alarms | `api.blood`, `api_routes.blood`, `api_http.blood`, `api_http_guard.blood`, `http_wire.blood`, `alarms.blood`, `alarms_advanced.blood`, `notify.blood` | Split pure API router (`api_routes.blood`), `std.url.decode_component`, `0700` UDS owner/mode/symlink verification, fail-closed `current_uid_checked()` (legacy `current_uid()` returns `API_INVALID_UID`), loopback `Host`/`Origin`/`Sec-Fetch-Site` CSRF guard with optional `TELLTALE_API_ALLOWED_HOSTS` & `TELLTALE_API_TAILNET_READONLY_WEBUI` (default off/fail-closed), byte-accurate `api_read_request`, shared non-blocking `http_wire` (`http_reason`, deadlines, retries), SSE `/v1/events`, threshold/runway/composite/snooze alarms |
| Situational capsule & pressure (v0.3) | `capsule.blood`, `pressure.blood` | `<150`-token `GET /v1/capsule` & `telltale capsule` digest (`build_capsule` / `build_capsule_for`), domain-neutral `PressureTracker` (`NOMINAL \| ELEVATED \| SATURATED \| HALT_DEADMAN`, `runway_s`, `bottleneck`, `reason_code`) emitted on SSE `/v1/events` |
| OTLP/HTTP JSON & GenAI rollup (v0.3) | `otlp_json.blood`, `otlp_dedup.blood`, `histogram.blood`, `run_table.blood`, `otlp_transport.blood` | Zero-SDK OTLP/HTTP JSON `gen_ai.*` receiver (`OtlpReceiver`, `POST /v1/metrics`, JSON-only), bounded LRU `provider_response_id` dedup (`cachedContentTokenCount -> 0`, `partial_usage`), fixed 64-bucket `LogHistogram` (`p50`/`p95`/`p99`), bounded LRU `ActiveRunTable` with lossless cumulative rollup, optional pure-Blood `OtlpRollupExporter` mirroring `otel.http` semantics with bounded FIFO retry spool (`flush_spool` / `drain_spool`) |
| Agent FinOps & safety vitals (v0.4) | `finops.blood`, `deadman.blood` | Pure numeric/hash behavioural vitals (zero raw logs or prompts): `context_rebuild_ratio` thrash alarm (`ContextThrashState`), self-calibrating rolling-window `BudgetEnvelope` (`cost_usd_micros/min` spend-velocity breaker), validated 64-hex `output_sha256` `RetryLoopDetector`, latched fail-closed `DeadmanTripwire` (maps `.Tripped -> HALT_DEADMAN`) |
| Sandbox ingest, disk ring & edge push (v0.5) | `ingest_socket.blood`, `ring_disk.blood`, `rollup_push.blood` | Write-only `0600` `telltale-ingest.sock` with SHA-256 per-worktree capability tokens (`Seatbelt`/`Landlock`/`Firecracker`), non-blocking client reads, optional `4–16 MiB` circular CRC32 `DiskFlightRing` surviving OOM/kernel panics, optional `60 s` edge/CI `RollupPushConfig` (Prometheus pull remains Cloud default) |
| Embedded WebUI | `webui.blood`, `webui_custom.blood` | Zero-CDN `<28 KiB` single-page HTML/CSS/SVG dashboard (`GET /`, `GET /ui`) with strict CSP, read-only host vitals KPI strip, live trend charts, and auto-discovered custom namespace filter pills, quota bars, sparklines, EWMA baselines, and crimson anomaly badges |
| Prometheus exporter | `metrics_http.blood` | HTTP/1.1 `/metrics` and `/healthz` over shared `http_wire`, single `HELP`/`TYPE` per family, bounded cardinality, stale-label resets, namespace filtering, `telltale_scrapes_total` |
| Client SDK & MCP | `client.blood`, `mcp_client.blood`, `mcp_tools.blood`, `mcp_server.blood` | Transport-agnostic Blood SDK, peer-UID-verified UDS bridge (`4 MiB` cap), consolidated 5-verb `telltale mcp` (`serve_mcp_compact`) plus legacy 11-tool `telltale_tools()` (`src/mcp_tools.blood:47`) / `plan_tool` aliases (default `n=20`), 8 CLI verbs + `bench` |
| Harness collectors | `harness_usage.blood` | Opt-in bounded CLI/JSONL usage collectors (`5 s` / `256 KiB` CLI, `64` files / `1 MiB` file / `4 MiB` total JSONL; zero OAuth or credential access) |
| Benchmarks | `bench.blood`, `bench_e2e.blood` | Reproducible `telltale bench` CLI, RSS high-water samplers, separated microbenchmarks and live `0700` UDS / host-probe scrape runners |

## Wiring Status (`1836977`)

- **Shipped (wired in `telltale --watch`):** Host/native/GPU/cgroup v2/thermal probes, `LearningState`, `AnomalyDetector`, unified `ApiState.registry` & Prometheus `/metrics`, `IngestAuth`, `ApiServer` (`0700` UDS + loopback CSRF + opt-in `TELLTALE_API_ALLOWED_HOSTS` / `TELLTALE_API_TAILNET_READONLY_WEBUI`), `GET /v1/capsule`, `PressureTracker` SSE events, embedded WebUI, `telltale capsule` CLI, and consolidated 5-verb `telltale mcp` (`serve_mcp_compact`).
- **Staged (unwired library modules, unit-tested):** `OtlpReceiver` (`POST /v1/metrics`), `OtlpRollupExporter`, `ContextThrashState`, `BudgetEnvelope`, `RetryLoopDetector`, `DeadmanTripwire`, `IngestSocketServer` (`telltale-ingest.sock`), `DiskFlightRing`, and `RollupPushConfig`.

## Architectural Invariants

1. **Bounded memory everywhere:**
   - `HistoryRing`: default `3600` ticks (`--history`); `SeriesRing`: default `3600` points/series (`max_series = 10000`).
   - `Baseline.window`: `LEARN_WINDOW_CAP = 64` (O(1) circular overwrite).
   - `IngestEngine`: `INGEST_MAX_SERIES = 256` global, `INGEST_DEFAULT_NS_MAX_SERIES = 64` per namespace, `INGEST_MAX_NAMESPACES = 64`, `INGEST_MAX_EVENTS = 64`, `INGEST_MAD_WINDOW = 32`.
   - `registry_schema`: `MAX_METRIC_NAME_LEN = 128`, `MAX_LABEL_KEY_LEN = 64`, `MAX_LABEL_VALUE_LEN = 256`, `MAX_LABELS_PER_SERIES = 16`.
   - `ApiState` / `ApiServer`: `API_MAX_ENTRIES = 64`, `API_MAX_POINTS = 3600`, `API_MAX_ANOMALIES = 64`, `API_MAX_PARAMS = 64`, `API_MAX_SSE = 16`, `API_MAX_REQUEST = 16384` bytes.
   - `http_wire`: `METRICS_MAX_HEADER_BYTES = 8192`, `50 ms` read/write deadlines, `128` poll/retry cap.
   - `AdvEngine`: `ADV_MAX_CONDS = 8`, `ADV_MAX_SNOOZES = 256`, `RUNWAY_FIT_POINTS = 64`.
   - `Capsule`: `CAPSULE_MAX_BYTES = 512`, `CAPSULE_MAX_TOP = 3`, `CAPSULE_NAME_MAX = 24`.
   - `OTLP receiver / rollup`: `OTLP_MAX_BODY_BYTES = 1 MiB`, `OTLP_MAX_POINTS_PER_REQ = 1024`, `DEDUP_DEFAULT_CAPACITY = 512` (hard `4096`), `RUN_TABLE_DEFAULT_MAX = 128` (hard `1024`), `HIST_BUCKET_COUNT = 64` (`512 B` per histogram), `OTLP_TRANSPORT_DEFAULT_SPOOL_CAP = 16` (hard `32`, `256 KiB` default / `512 KiB` hard), `max_attempts = 3` (hard `8`).
   - `FinOps & safety`: `BudgetEnvelope` max `1024` window events / `256` baseline samples; `RetryLoopDetector` max window `128`; `DeadmanTripwire` max reason length `48` bytes.
   - `Sandbox / disk ring / edge push`: `INGEST_SOCK_MAX_FRAME_BYTES = 4096`, `INGEST_SOCK_MAX_TOKENS = 64`, `INGEST_SOCK_MAX_LABELS = 16`, `5 ms` read deadline / `8` polls; `DiskFlightRing` `4–16 MiB` (`slot_bytes` `64..=4096`); `RollupPushConfig` `ROLLUP_MAX_SERIES = 256`, `ROLLUP_MAX_BODY_BYTES = 128 KiB`, `2 s` connect / `100 ms` write deadline.
   - `Harness collectors`: `5 s` / `256 KiB` CLI, `64` files / `1 MiB` file / `4 MiB` total JSONL.
   - `WebUI`: `WEBUI_MAX_BYTES = 28672` (28 KiB total budget, zero CDN).
   - `MetricsExporter`: default caps `64` mounts, `64` dirs, `64` procs; `Notifier`: `256`; `AlarmEngine`: `256` rules / `1024` fingerprints.
2. **O(1) hot path & gated idle loop:** `MetricRegistry.record` performs a single map lookup and ring write for steady-state keys. `DaemonLoopGate` (`should_flush_events`) gates 10 Hz SSE event collection on dirty/sample generation changes while keeping UDS accepts responsive.
3. **Zero-fork fast path with fail-closed fallback:** Native OS calls handle load, memory, swap, `statvfs`, and per-UID proc capacity without spawning shells, falling back safely to bounded subprocess probes where needed.
4. **Unified metrics pipeline:** `record_platform_and_unify_prom` records host, GPU, cgroup v2, thermal, and custom ingest metrics into `ApiState.registry` and exposes consistent Prometheus output across both `/metrics` surfaces.
5. **Deterministic, sleep-free testing:** `ProbeBackend`, `EventSink`, and explicit `now_ns` injection enable deterministic tests with zero wall-clock sleeps.
6. **Least-privilege capabilities & fail-closed security:** Explicit `[.Clock, .Env, .Fs, .Net, .Process, .Stdio]`, verified `0700` dirs / `0600` atomic state, fail-closed `current_uid_checked()`, loopback CSRF checks, per-namespace AuthN/AuthZ, write-only sandbox ingest capabilities, and pure-numeric FinOps telemetry.

## OpenAPI 3.1 & Multi-Language SDK Pipeline

[`docs/openapi.yaml`](docs/openapi.yaml) and [`docs/openapi.json`](docs/openapi.json) define the canonical OpenAPI 3.1.0 contract (summarised in [`docs/API.md`](docs/API.md)). [`scripts/gen_sdk.py`](scripts/gen_sdk.py) validates `operationId` and `info.version` parity and dispatches to four stdlib-only renderers (`scripts/sdk_render_{python,ts,go,rust}.py`) producing deterministic, zero-dependency clients under [`sdk/`](sdk/). All generated clients enforce transport-level Bearer/TLS guards. Blood callers use [`src/client.blood`](src/client.blood) directly.

## Configuration Precedence & Surfaces

1. Built-in defaults (`1000 ms` interval, `3600` history, `warmup_samples: 30`, `z_threshold: 3.5`, `drift_slope_mib_per_min: 10.0`, `cooldown_samples: 5`, backstops `min_mem_free_pct: 12.0`, `min_disk_free_pct: 10.0`, `max_load_per_core: 3.0`, `max_swap_used_pct: 85.0`).
2. Declarative TOML file loaded via `--config <path>` (`pkg/toml`).
3. CLI flags override file values.
4. Environment variables: `TELLTALE_API_UDS`, `TELLTALE_API_HTTP_PORT` (loopback only + WebUI), `TELLTALE_API_ALLOWED_HOSTS` (comma-separated exact-match `host:port`, requires auth grants), `TELLTALE_API_TAILNET_READONLY_WEBUI` (`"1"`/`"true"` opt-in, default off), `TELLTALE_METRICS_ADDR`, and `OTEL_EXPORTER_OTLP_ENDPOINT` (parsed by staged `otlp_json.blood`).

## MCP & CLI Verb Surface

`cli_main` starts the consolidated 5-verb `serve_mcp_compact` server (`telltale mcp`) to minimise per-turn schema tokens; `plan_tool` in `src/mcp_tools.blood` also accepts all 11 legacy `telltale_*` tool names (defined in `telltale_tools()` at `src/mcp_tools.blood:47`, wrapped by `src/mcp_server.blood`):

| CLI Verb | Compact MCP Tool (5-verb) | Legacy MCP Alias(es) (11-tool) | Local API Route(s) |
| --- | --- | --- | --- |
| `capsule` | `telltale_capsule` | — | `GET /v1/capsule` |
| `status` | `telltale_metrics` (`action="status"`) | `telltale_status` | `GET /v1/status` |
| — | `telltale_metrics` (`action="list"`) | `telltale_list_metrics` | `GET /v1/metrics` |
| `query` | `telltale_metrics` (`action="query"`, `n=20`) | `telltale_query_series` | `GET /v1/query` |
| — | `telltale_metrics` (`action="anomalies"`) | `telltale_list_anomalies` | `GET /v1/anomalies` |
| `ingest` | `telltale_ingest` | `telltale_ingest_metric` | `POST /v1/ingest` |
| `alarms` | `telltale_alarm` (`list\|create\|delete`) | `telltale_list_alarms`, `telltale_create_alarm`, `telltale_delete_alarm` | `GET/POST/DELETE /v1/alarms`, `/v1/alarms/rules` |
| `snooze` | `telltale_alarm` (`action="snooze"`) | `telltale_snooze_alarm` | `POST /v1/snooze` |
| `learn` | `telltale_learn` (`status\|start`) | `telltale_learning_status`, `telltale_start_learning` | `GET/POST /v1/learning` |
| `mcp` | Serves compact 5-verb catalogue over stdio | `telltale_tools()` (`src/mcp_tools.blood:47`) defines the 11-tool catalogue; `src/mcp_server.blood` wraps it | Bridges `tools/call` to UDS |

## Governance & Quality Gates

Defined in [`bandage.toml`](bandage.toml):

- Errors: `unused-variant`, `duplicate-function`, `new-access`
- Warnings: `untested-change`, `unused-file`, `unused-function`, `unused-type`, `unused-const`, `test-only-definition`
- Maximum cognitive complexity: `30`
- Verification commands: `blood check`, `blood test`, `bandage audit`, `PYTHONDONTWRITEBYTECODE=1 python3 scripts/gen_sdk.py --self-test --check`

## Related Documents

- [`QUICKSTART.md`](QUICKSTART.md) — 1-prompt agent setup, custom metrics, WebUI, and SDK quickstart
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — contributor workflow, zero-3P-deps policy, and pre-push hook
- [`SECURITY.md`](SECURITY.md) — shipped security controls, caveats, and vulnerability reporting
- [`docs/API.md`](docs/API.md), [`docs/openapi.yaml`](docs/openapi.yaml), [`docs/openapi.json`](docs/openapi.json), [`docs/api-schema.json`](docs/api-schema.json) — API contracts
- [`sdk/README.md`](sdk/README.md) — Python, TypeScript, Go, and Rust generated SDK docs
- [`benchmarks/README.md`](benchmarks/README.md) — methodology, caveats, and reproducible benchmark snapshots
- [`docs/REQUIREMENTS.md`](docs/REQUIREMENTS.md), [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md)
- ADR/SDR indexes: [`docs/adr/INDEX.md`](docs/adr/INDEX.md), [`docs/sdr/INDEX.md`](docs/sdr/INDEX.md)
- Historical ADRs/SDRs: [`ADR-001`](docs/adr/ADR-001-zero-alloc-idle-tick-and-unified-metrics.md), [`ADR-002`](docs/adr/ADR-002-1p-toml-and-compact-mcp-payloads.md), [`SDR-001`](docs/sdr/SDR-001-uds-uid-failclosed-and-0600-state.md), [`SDR-002`](docs/sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md)
