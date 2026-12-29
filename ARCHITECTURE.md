# Pacemaker Architecture

`pacemaker` v0.1.0 is a standalone Blood-native (`0.0.25+`) system monitor, bounded metric registry, statistical anomaly detector, and local observability daemon for macOS and Linux. It has zero Jugular or external orchestrator coupling and uses only first-party Blood packages pinned in [`package.blood`](package.blood) and [`package.lock`](package.lock) (`pkg/toml`, `pkg/mcp`, `pkg/mcp/stdio`, `pkg/jsonrpc`).

> [!NOTE]
> `README.md` still mentions `deps: []` from before `#19` (`mcp`/`mcp.stdio`/`jsonrpc`) and `#25` (`toml`). [`package.blood`](package.blood) and [`package.lock`](package.lock) are the authoritative dependency manifests.

## High-Level Data Flow

```mermaid
flowchart LR
    Probes["OS Probes (probe.blood)\nLinux /proc · macOS sysctl/vm_stat\n(5 s timeout, 256 KiB cap)"] --> Engine["PacemakerEngine (daemon.blood)\nHistoryRing (3600 ticks)"]
    Platform["Platform Probes (probe_platform.blood)\nApple AGX GPU · thermal · cgroup v2"] --> MetricsSrv["MetricsServer (metrics_http.blood)\n/metrics · /healthz"]
    Harness["Opt-in Harness Collectors (harness_usage.blood)\nagy · opencode · claude JSONL"] --> Engine
    Engine --> Learn["LearningState (learning.blood)\nO(1) circular Baseline · 0600 AtomicFile"]
    Engine --> Anomaly["AnomalyDetector (anomaly.blood)\nWelford z-score · Drift slope · Backstops"]
    Engine --> Exporter["MetricsExporter (metrics_http.blood)\nBounded cardinality + stale-label reset"]
    Exporter --> MetricsSrv
    Anomaly --> Out["EventSink (stdout · --notify-uds)"]
    Engine --> ApiState["ApiState (api.blood)\nMetricRegistry · IngestEngine · AdvEngine"]
    ApiState --> ApiHttp["ApiServer (api_http.blood)\n0700 UDS · 127.0.0.1 HTTP · SSE /v1/events"]
    ApiHttp --> Clients["CLI verbs · pacemaker mcp (11 tools)\npacemaker.client · SDK callers"]
    Config["pacemaker.toml (pkg/toml)\n+ 0700/0600 runtime.state"] --> ApiState
    Config --> Engine
```

## Module Layout (`src/`)

| Domain | Modules | Responsibility |
| --- | --- | --- |
| Entrypoint & CLI | `main.blood`, `daemon.blood`, `cli_cmds.blood`, `types.blood` | Argument parsing, `PacemakerEngine` tick loop, `--once` / `--watch` (`pacemakerd`), 7 CLI verbs (`status`, `query`, `ingest`, `alarms`, `snooze`, `learn`, `mcp`) |
| Config & persistence | `config.blood` | Declarative `pacemaker.toml` parsing via 1P Blood `pkg/toml`, `0700` non-symlink directory checks, `0600` `AtomicFile` persistence of runtime alarms, subscriptions, and `AdvRule` entries |
| Host & platform probes | `probe.blood`, `probe_platform.blood`, `parse_linux.blood`, `parse_macos.blood` | Swappable `ProbeBackend` / `EventSink`, bounded subprocess execution, cached static macOS facts (`hw.ncpu`, `hw.memsize`), Linux `/proc` and cgroup v2 parsers, macOS `sysctl`/`vm_stat`/`ioreg` AGX GPU/`memory_pressure`/`pmset` parsers |
| Statistics & learning | `stats.blood`, `ring.blood`, `anomaly.blood`, `learning.blood` | Welford z-score, EWMA, robust MAD, least-squares slope, percentiles, Schmitt-trigger hysteresis, fixed `HistoryRing`, silent Learning Mode with O(1) circular `Baseline` window and durable `0600` persistence |
| Metric registry & ingest | `registry.blood`, `registry_ring.blood`, `registry_schema.blood`, `ingest.blood` | Pluggable dynamic `MetricRegistry` with O(1) existing-key inserts, canonical escaped keys, schema discovery, and `IngestEngine` (`POST /v1/ingest`, bounded series, online Welford/EWMA/MAD anomaly tracking) |
| Local API & alarms | `api.blood`, `api_http.blood`, `alarms.blood`, `alarms_advanced.blood`, `notify.blood` | Transport-independent router, `0700` UDS + loopback TCP server, SSE `/v1/events`, threshold alarms, predictive runway / composite AND-OR / `for_s` / fingerprint snooze rules, multi-transport outbox rendering |
| Prometheus exporter | `metrics_http.blood` | Native HTTP/1.1 `/metrics` and `/healthz` server with bounded non-blocking header read and full-response write loops, cardinality caps, stale-label resets, and `pacemaker_scrapes_total` |
| Client SDK & MCP | `client.blood`, `mcp_client.blood`, `mcp_tools.blood`, `mcp_server.blood` | Transport-agnostic `pacemaker.client` builders/parsers, one-shot UDS client, shared `plan_tool` mapping for 11 MCP tools and 7 CLI verbs, stdio MCP server (`pkg/mcp` + `pkg/mcp/stdio`) |
| AI harness collectors | `harness_usage.blood` | Opt-in `agy usage --json`, `opencode stats --json`, and local Claude JSONL usage/burn-rate polling (zero OAuth or credential access) |

## Architectural Invariants

1. **Bounded memory everywhere:** Fixed-capacity circular buffers govern all retained data:
   - `HistoryRing`: default `3600` snapshots (`--history`).
   - `SeriesRing`: `(retention_secs * 1000) / sample_interval_ms` (default `3600` points/series, `RegistryConfig.max_series = 10000`).
   - `Baseline.window`: `LEARN_WINDOW_CAP = 64` (O(1) circular overwrite).
   - `IngestEngine`: `INGEST_MAX_SERIES = 256`, `INGEST_MAX_EVENTS = 64`, `INGEST_MAD_WINDOW = 32`.
   - `ApiState`: `API_MAX_ENTRIES = 64` (each for subs, alarms, rules), `API_MAX_POINTS = 3600`, `API_MAX_ANOMALIES = 64`, `API_MAX_SSE = 16`, `API_MAX_REQUEST = 16384` bytes.
   - `AdvEngine`: `ADV_MAX_CONDS = 8`, `ADV_MAX_SNOOZES = 256`, `RUNWAY_FIT_POINTS = 64`.
   - `MetricsExporter`: default caps `64` mounts, `64` dirs, `64` procs; `Notifier`: `NOTIFY_MAX_QUEUE = 256`.
   - `AlarmEngine`: `ALARM_MAX_RULES = 256`, `ALARM_MAX_FINGERPRINTS = 1024`.
2. **O(1) hot path:** `MetricRegistry.record` performs a map lookup and ring write for existing series, invoking `record_series_discovery` only on unseen canonical keys.
3. **Deterministic, sleep-free testing:** `ProbeBackend`, `EventSink`, and explicit `now_ns` injection across `PacemakerEngine.step`, `LearningState`, `AdvEngine`, `AlarmEngine`, and `HarnessTracker` enable deterministic unit tests with zero wall-clock sleeps.
4. **Fail-safe state persistence:** `runtime.state` and `learning.state` are written via `state_write_atomic` (`0600` `std.sys.AtomicFile`, `abort()` on error, `commit_durable(SyncMode.Ordered)`) inside a verified non-symlink `0700` directory (`src/config.blood`).
5. **Least-privilege Blood capabilities:** Explicit capabilities declared in [`package.blood`](package.blood): `[.Clock, .Env, .Fs, .Net, .Process, .Stdio]`.

## Known Architectural Gaps (Carbon Review Roadmap)

These gaps are tracked in the ADRs and SDRs; they represent **proposed target architecture**, not yet shipped in `d7c87ff`:

- **Split-brain metrics & idle-tick allocations ([`ADR-001`](docs/adr/ADR-001-zero-alloc-idle-tick-and-unified-metrics.md)):**
  - `MetricsServer.poll_once` allocates a transient `MetricRegistry` on every call and caches only rendered platform text (`srv.platform`), so GPU, cgroup v2, and thermal series do not appear in `ApiState.registry` (`GET /v1/metrics`, `GET /v1/query`, alarms, MCP).
  - `GET /metrics` on the local API (`src/api.blood`) renders only `IngestEngine` series, while `GET /metrics` on `MetricsServer` (`src/metrics_http.blood`) renders only host + platform + `scrapes_total` series — omitting `pacemaker_ingest_*` and pushed custom metrics.
  - The daemon loop (`src/main.blood`) calls `persist_runtime` (full `runtime_encode`) and `api.pump` (`collect_events`) on every `100 ms` sleep slice even when nothing changed and no SSE clients are connected.
- **MCP payload duplication ([`ADR-002`](docs/adr/ADR-002-1p-toml-and-compact-mcp-payloads.md)):** `to_tool_result` in `src/mcp_tools.blood` emits identical JSON in both `content[].text` and `structuredContent`, roughly doubling token cost per call. Eliminating duplication and compacting responses targets **>50% MCP token reduction**.
- **Security hardening ([`SDR-001`](docs/sdr/SDR-001-uds-uid-failclosed-and-0600-state.md), [`SDR-002`](docs/sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md)):** Fail-closed `current_uid()` (currently falls back to `0u32` on error), explicit symlink check on `ApiServer.start`, peer-UID verification in `daemon_call`, loopback `Origin`/`Host`/`Sec-Fetch-Site` CSRF validation, label/parameter cardinality and length bounds, `Clock.now()` default `ts_ns` on `POST /v1/ingest`, bounded `run_harness_cmd` / Claude JSONL reads, and bounded I/O loops in `api_http.blood`.

## Runtime Surfaces & Configuration Precedence

1. Defaults from `PacemakerConfig.defaults()` (`1000 ms` interval, `3600` history, `warmup_samples: 30`, `z_threshold: 3.5`, `drift_slope_mib_per_min: 10.0`, `cooldown_samples: 5`, backstops `min_mem_free_pct: 12.0`, `min_disk_free_pct: 10.0`, `max_load_per_core: 3.0`, `max_swap_used_pct: 85.0`).
2. Declarative TOML file loaded via `--config <path>` (`pkg/toml`).
3. CLI flags parsed by `parse_cli_args_with` override file values.
4. Runtime environment variables: `PACEMAKER_API_UDS`, `PACEMAKER_API_HTTP_PORT` (loopback only), and `PACEMAKER_METRICS_ADDR`.

## MCP & CLI Verb Surface

Both `pacemaker mcp` (stdio MCP server) and the 7 CLI verbs route through `plan_tool` in `src/mcp_tools.blood` over the local UDS API (`src/mcp_client.blood`, `DAEMON_MAX_RESPONSE_BYTES = 4 MiB`):

| CLI Verb | MCP Tool(s) | Local API Route(s) |
| --- | --- | --- |
| `status` | `pacemaker_status` | `GET /v1/status` |
| — | `pacemaker_list_metrics` | `GET /v1/metrics` |
| `query` | `pacemaker_query_series` | `GET /v1/query` |
| `ingest` | `pacemaker_ingest_metric` | `POST /v1/ingest` |
| — | `pacemaker_list_anomalies` | `GET /v1/anomalies` |
| `alarms` | `pacemaker_list_alarms`, `pacemaker_create_alarm`, `pacemaker_delete_alarm` | `GET/POST/DELETE /v1/alarms`, `/v1/alarms/rules` |
| `snooze` | `pacemaker_snooze_alarm` | `POST /v1/snooze` |
| `learn` | `pacemaker_learning_status`, `pacemaker_start_learning` | `GET/POST /v1/learning` |
| `mcp` | Serves all 11 tools over stdin/stdout | Bridges each `tools/call` to UDS |

## Governance & Quality Gates

Mechanical checks are defined in [`bandage.toml`](bandage.toml):

- Errors: `unused-variant`, `duplicate-function`, `new-access`
- Warnings: `untested-change`, `unused-file`, `unused-function`, `unused-type`, `unused-const`, `test-only-definition`
- Maximum cognitive complexity: `30`
- Verification commands: `blood check`, `blood test`, `bandage audit`

## Related Documents

- [`SECURITY.md`](SECURITY.md) — security posture, implemented controls, and open Carbon review findings
- [`docs/REQUIREMENTS.md`](docs/REQUIREMENTS.md) — functional, non-functional, security, and platform requirements
- [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md) — trust boundaries and STRIDE threat analysis
- [`docs/api-schema.json`](docs/api-schema.json) — JSON Schema 2020-12 contract for Local API v1
- [`ADR-001`](docs/adr/ADR-001-zero-alloc-idle-tick-and-unified-metrics.md) — zero-allocation idle tick and unified GPU/cgroup/ingest metrics
- [`ADR-002`](docs/adr/ADR-002-1p-toml-and-compact-mcp-payloads.md) — 1P `pkg/toml` parser and compact MCP payloads (>50% token reduction)
- [`SDR-001`](docs/sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) — fail-closed UDS UID authentication and `0700`/`0600` state persistence
- [`SDR-002`](docs/sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) — loopback CSRF protection, ingest/label bounds, `Clock.now()` default, and bounded probes
