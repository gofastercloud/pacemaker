# Telltale Architecture

**Telltale** (`telltale.bordersquirrel.io`, `gofastercloud/telltale`) is a standalone Blood-native (`0.0.25+`) system monitor, bounded metric registry, statistical anomaly detector, lightweight WebUI, and local observability daemon for macOS and Linux. It has **zero third-party dependencies** and **zero external orchestrator coupling**.

Authoritative manifests: [`package.blood`](package.blood) (`bordersquirrel_telltale`), [`package.lock`](package.lock) (first-party BLAKE3-pinned `mcp`, `mcp.stdio`, `toml`, and transitive `jsonrpc`). Read-only OS probe FFI symbols: `statvfs`, `sysctlbyname`, `mach_host_self`, `host_statistics64`, `getloadavg`.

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
    Engine --> ApiState["ApiState (api.blood · api_routes.blood)\nUnified MetricRegistry · IngestEngine · AdvEngine"]
    Ingest["POST /v1/ingest + IngestAuth\nSO_PEERCRED · SHA-256 Bearer · Namespaces"] --> ApiState
    ApiState --> MetricsSrv["MetricsServer (metrics_http.blood)\n/metrics · /healthz via http_wire"]
    ApiState --> ApiHttp["ApiServer (api_http.blood · api_http_guard.blood)\n0700 UDS · 127.0.0.1 CSRF Guard · SSE · WebUI"]
    ApiHttp --> WebUI["Embedded WebUI (webui.blood · webui_custom.blood)\n<28 KiB Zero-CDN · Host + Namespace SVG Panel"]
    ApiHttp --> Clients["CLI Verbs · telltale mcp (11 tools)\nPython / TS / Go / Rust / Blood SDKs"]
    Spec["OpenAPI 3.1.0\ndocs/openapi.{yaml,json}"] --> Gen["scripts/gen_sdk.py"]
    Gen --> Clients
```

## Module Layout (`src/`)

| Domain | Modules | Responsibility |
| --- | --- | --- |
| Entrypoint, loop & CLI | `main.blood`, `daemon.blood`, `cli_cmds.blood`, `types.blood` | CLI parsing, `TelltaleEngine` tick loop, `DaemonLoopGate` 10 Hz idle gating, platform metric unification into `ApiState.registry`, `--once` / `--watch` (`telltaled`), CLI verbs |
| Config & persistence | `config.blood` | First-party `pkg/toml` config parser, `[[ingest.namespaces]]` grant parsing, `0700` non-symlink directory checks, `0600` durable `AtomicFile` persistence |
| Host & platform probes | `probe.blood`, `probe_native.blood`, `probe_cmd.blood`, `probe_du.blood`, `probe_platform.blood`, `parse_linux.blood`, `parse_macos.blood` | Zero-fork native OS probes (fail-closed `.None`), `host_load_per_core` / `host_proc_count` / `host_proc_limit` / `host_proc_pressure_pct` capacity telemetry, bounded subprocess runner (`5 s` / `256 KiB`), transient `ENOENT`/`du` exit-1 handling, Linux `/proc` & cgroup v2, Apple AGX GPU & thermal |
| Statistics & learning | `stats.blood`, `ring.blood`, `anomaly.blood`, `learning.blood` | Online Welford z-score, EWMA, robust MAD, least-squares slope (u64 underflow guarded), percentiles, Schmitt-trigger hysteresis, fixed `HistoryRing`, silent Learning Mode with O(1) circular `Baseline` window (`0600` persistence) |
| Metric registry & ingest | `registry.blood`, `registry_ring.blood`, `registry_schema.blood`, `ingest.blood`, `ingest_auth.blood`, `ingest_auth_crypto.blood` | O(1) steady-state `MetricRegistry`, bounded name/label lengths, `IngestEngine` (Welford/EWMA/MAD, monotonic counters, `labels` on SSE `ingest_anomaly`), mandatory `<namespace>_<name>` isolation, reserved built-in prefixes, `SO_PEERCRED` & constant-time SHA-256 Bearer auth, `telltale_ingest_auth_denied_total{reason}` |
| Local API, transport & alarms | `api.blood`, `api_routes.blood`, `api_http.blood`, `api_http_guard.blood`, `http_wire.blood`, `alarms.blood`, `alarms_advanced.blood`, `notify.blood` | Split pure API router (`api_routes.blood`), `std.url.decode_component`, `0700` UDS owner/mode/symlink verification, fail-closed `current_uid_checked()`, loopback `Host`/`Origin`/`Sec-Fetch-Site` CSRF guard, byte-accurate `api_read_request`, shared non-blocking `http_wire` (`http_reason`, deadlines, retries), SSE `/v1/events`, threshold/runway/composite/snooze alarms |
| Embedded WebUI | `webui.blood`, `webui_custom.blood` | Zero-CDN `<28 KiB` single-page HTML/CSS/SVG dashboard (`GET /`, `GET /ui`) with strict CSP, read-only host vitals KPI strip, live trend charts, and auto-discovered custom namespace filter pills, quota bars, sparklines, EWMA baselines, and crimson anomaly badges |
| Prometheus exporter | `metrics_http.blood` | HTTP/1.1 `/metrics` and `/healthz` over shared `http_wire`, single `HELP`/`TYPE` per family, bounded cardinality, stale-label resets, namespace filtering, `telltale_scrapes_total` |
| Client SDK & MCP | `client.blood`, `mcp_client.blood`, `mcp_tools.blood`, `mcp_server.blood` | Transport-agnostic Blood SDK, peer-UID-verified UDS bridge (`4 MiB` cap), compact `plan_tool` responses (no duplicated `structuredContent`, default `n=20`) serving 11 stdio MCP tools and 7 CLI verbs |
| Harness collectors | `harness_usage.blood` | Opt-in bounded CLI/JSONL usage collectors (zero OAuth or credential access) |
| Benchmarks | `bench.blood`, `bench_e2e.blood` | Reproducible `telltale bench` CLI, RSS high-water samplers, separated microbenchmarks and live `0700` UDS / host-probe scrape runners |

## Architectural Invariants

1. **Bounded memory everywhere:**
   - `HistoryRing`: default `3600` ticks (`--history`).
   - `SeriesRing`: default `3600` points/series (`RegistryConfig.max_series = 10000`).
   - `Baseline.window`: `LEARN_WINDOW_CAP = 64` (O(1) circular overwrite).
   - `IngestEngine`: `INGEST_MAX_SERIES = 256` global, `INGEST_DEFAULT_NS_MAX_SERIES = 64` per namespace, `INGEST_MAX_NAMESPACES = 64`, `INGEST_MAX_EVENTS = 64`, `INGEST_MAD_WINDOW = 32`.
   - `registry_schema`: `MAX_METRIC_NAME_LEN = 128`, `MAX_LABEL_KEY_LEN = 64`, `MAX_LABEL_VALUE_LEN = 256`, `MAX_LABELS_PER_SERIES = 16`.
   - `ApiState` / `ApiServer`: `API_MAX_ENTRIES = 64`, `API_MAX_POINTS = 3600`, `API_MAX_ANOMALIES = 64`, `API_MAX_PARAMS = 64`, `API_MAX_SSE = 16`, `API_MAX_REQUEST = 16384` bytes.
   - `http_wire`: `METRICS_MAX_HEADER_BYTES = 8192`, `50 ms` read/write deadlines, `128` poll/retry cap.
   - `AdvEngine`: `ADV_MAX_CONDS = 8`, `ADV_MAX_SNOOZES = 256`, `RUNWAY_FIT_POINTS = 64`.
   - `WebUI`: `WEBUI_MAX_BYTES = 28672` (28 KiB total budget, zero CDN).
   - `MetricsExporter`: default caps `64` mounts, `64` dirs, `64` procs; `Notifier`: `256`; `AlarmEngine`: `256` rules / `1024` fingerprints.
2. **O(1) hot path & gated idle loop:** `MetricRegistry.record` performs a single map lookup and ring write for steady-state keys. `DaemonLoopGate` (`should_flush_events`) gates 10 Hz SSE event collection on dirty/sample generation changes while keeping UDS accepts responsive.
3. **Zero-fork fast path with fail-closed fallback:** Native OS calls handle load, memory, swap, `statvfs`, and per-UID proc capacity without spawning shells, falling back safely to bounded subprocess probes where needed.
4. **Unified metrics pipeline:** `record_platform_and_unify_prom` records host, GPU, cgroup v2, thermal, and custom ingest metrics into `ApiState.registry` and exposes consistent Prometheus output across both `/metrics` surfaces.
5. **Deterministic, sleep-free testing:** `ProbeBackend`, `EventSink`, and explicit `now_ns` injection enable fast deterministic tests with zero wall-clock sleeps.
6. **Least-privilege capabilities & fail-closed security:** Explicit `[.Clock, .Env, .Fs, .Net, .Process, .Stdio]`, verified `0700` dirs / `0600` atomic state, fail-closed `current_uid_checked()`, loopback CSRF checks, and per-namespace AuthN/AuthZ.

## OpenAPI 3.1 & Multi-Language SDK Pipeline

[`docs/openapi.yaml`](docs/openapi.yaml) and [`docs/openapi.json`](docs/openapi.json) define the canonical OpenAPI 3.1.0 contract (summarised in [`docs/API.md`](docs/API.md)). [`scripts/gen_sdk.py`](scripts/gen_sdk.py) validates `operationId` and `info.version` parity and dispatches to four stdlib-only renderers (`scripts/sdk_render_{python,ts,go,rust}.py`) producing deterministic, zero-dependency clients under [`sdk/`](sdk/). All generated clients enforce transport-level Bearer/TLS guards. Blood callers use [`src/client.blood`](src/client.blood) directly.

## Configuration Precedence & Surfaces

1. Built-in defaults (`1000 ms` interval, `3600` history, `warmup_samples: 30`, `z_threshold: 3.5`, `drift_slope_mib_per_min: 10.0`, `cooldown_samples: 5`, backstops `min_mem_free_pct: 12.0`, `min_disk_free_pct: 10.0`, `max_load_per_core: 3.0`, `max_swap_used_pct: 85.0`).
2. Declarative TOML file loaded via `--config <path>` (`pkg/toml`).
3. CLI flags override file values.
4. Environment variables: `TELLTALE_API_UDS`, `TELLTALE_API_HTTP_PORT` (loopback only + WebUI), and `TELLTALE_METRICS_ADDR`.

## MCP & CLI Verb Surface

Both `telltale mcp` (11 stdio MCP tools with compact payloads) and the 7 CLI verbs share `plan_tool` in `src/mcp_tools.blood` over the peer-verified UDS client (`src/mcp_client.blood`):

| CLI Verb | MCP Tool(s) | Local API Route(s) |
| --- | --- | --- |
| `status` | `telltale_status` | `GET /v1/status` |
| — | `telltale_list_metrics` | `GET /v1/metrics` |
| `query` | `telltale_query_series` (default `n=20`) | `GET /v1/query` |
| `ingest` | `telltale_ingest_metric` | `POST /v1/ingest` |
| — | `telltale_list_anomalies` | `GET /v1/anomalies` |
| `alarms` | `telltale_list_alarms`, `telltale_create_alarm`, `telltale_delete_alarm` | `GET/POST/DELETE /v1/alarms`, `/v1/alarms/rules` |
| `snooze` | `telltale_snooze_alarm` | `POST /v1/snooze` |
| `learn` | `telltale_learning_status`, `telltale_start_learning` | `GET/POST /v1/learning` |
| `mcp` | Serves all 11 tools over stdin/stdout | Bridges `tools/call` to UDS |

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
- Historical ADRs/SDRs: [`ADR-001`](docs/adr/ADR-001-zero-alloc-idle-tick-and-unified-metrics.md), [`ADR-002`](docs/adr/ADR-002-1p-toml-and-compact-mcp-payloads.md), [`SDR-001`](docs/sdr/SDR-001-uds-uid-failclosed-and-0600-state.md), [`SDR-002`](docs/sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md)
