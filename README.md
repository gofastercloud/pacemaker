# pacemaker

Standalone, zero-dependency **Blood-native** system monitor, metric registry, and statistical anomaly detector for AI agent runtimes and autonomous workloads — supporting **macOS** and **Linux**.

`pacemaker` v0.1.0 has **zero external dependencies** (`deps: []`) and **zero Jugular or orchestrator coupling**. It compiles directly with Blood `0.0.25+` and exposes clean, decoupled interfaces (NDJSON streams, a UID-scoped local API, SSE events, and native Prometheus `/metrics`).

## Highlights

- **Statistical anomaly detection first, hard limits as backstops:** online **Welford** z-score, **EWMA**, robust **MAD** primitives, and linear **drift-slope** detection catch slow leaks (runaway caches, worktrees, memory growth) and sudden regime shifts *before* static thresholds trip.
- **Bounded memory:** fixed-size history ring (`--history`, default `3600` ticks at 1 Hz) and bounded per-series rings in `MetricRegistry`.
- **Pluggable `MetricRegistry`:** dynamic, named, labelled time-series with strict metric/label validation (`[a-zA-Z_:][a-zA-Z0-9_:]*`), collision-safe canonical keys, O(1) fast-path inserts, and automatic schema discovery.
- **UID-scoped local API & SSE:** minimal HTTP/1.1 API over a `0700` Unix domain socket (`PACEMAKER_API_UDS`) and/or loopback-only TCP (`PACEMAKER_API_HTTP_PORT`) supporting metric queries, subscriptions, edge-triggered threshold alarms, and live Server-Sent Events (`/v1/events`).
- **Native Prometheus `/metrics` & `/healthz`:** optional exposition server (`PACEMAKER_METRICS_ADDR`) with bounded series cardinality (default caps: 64 mounts, 64 dirs, 64 procs), label escaping, and stale-label resets.
- **Transport-agnostic Blood SDK:** `pacemaker.client` builds HTTP/1.1 requests and parses responses/points/SSE payloads with no socket assumptions.
- **Opt-in AI harness collectors:** tracks token usage, cost, and burn rates via public CLI stats (`agy`, `opencode`) or local Claude JSONL logs — **zero OAuth or credential access**.
- **macOS + Linux parity:** direct zero-subprocess `/proc` reads on Linux (`/proc/loadavg`, `/proc/stat`, `/proc/meminfo`, `/proc/pressure/*`) and lightweight native probes on macOS (`sysctl`, `vm_stat`, `df -k`, `du -sk`, `ps`).

## Architecture

```mermaid
flowchart LR
    Probes["OS Probes<br/>Linux /proc · macOS sysctl/vm_stat"] --> Engine["PacemakerEngine<br/>HistoryRing (3600 ticks)"]
    Harness["Opt-in Harness Collectors<br/>agy · opencode · claude JSONL"] --> Engine
    Engine --> Anomaly["AnomalyDetector<br/>Welford z-score · Drift slope · Backstops"]
    Engine --> Prom["MetricsExporter<br/>/metrics · /healthz"]
    Engine --> Reg["MetricRegistry<br/>Bounded SeriesRings + Schema"]
    Anomaly --> Out["stdout (compact/JSON/NDJSON)<br/>--notify-uds SOCK"]
    Reg --> Api["Local API v1<br/>0700 UDS · 127.0.0.1 TCP"]
    Api --> Clients["Clients & pacemaker.client<br/>GET/POST/DELETE · SSE /v1/events"]
```

### Module Layout (`src/`)

| Area | Modules | Responsibility |
| --- | --- | --- |
| CLI & daemon | `main.blood`, `daemon.blood`, `types.blood` | Argument parsing, `PacemakerEngine`, `--once` & `--watch` (`pacemakerd`) loop, output formatting |
| Probes & parsers | `probe.blood`, `parse_linux.blood`, `parse_macos.blood` | Cross-platform CPU, load, memory, swap, PSI, disk, dir-budget, and process collection |
| Statistics & anomalies | `stats.blood`, `ring.blood`, `anomaly.blood` | Online Welford, EWMA, MAD, least-squares slope, hysteresis cooldown, emergency backstops |
| Metric registry | `registry.blood`, `registry_ring.blood`, `registry_schema.blood` | Dynamic per-series rings, strict validation, canonical keys, schema discovery |
| Local API & delivery | `api.blood`, `api_http.blood`, `alarms.blood`, `notify.blood` | Transport-independent router, `0700` UDS / loopback HTTP server, SSE, webhook rendering |
| Client SDK | `client.blood` | `pacemaker.client` request builders and response/SSE/point parsers |
| Prometheus exposition | `metrics_http.blood` | Native `/metrics` and `/healthz` HTTP/1.1 exporter with bounded cardinality |
| AI harness collectors | `harness_usage.blood` | Opt-in `agy`, `opencode`, and Claude JSONL usage/burn-rate polling |

## Quick Start

### Standalone CLI

```sh
# Single compact human-readable snapshot
pacemaker --once

# Single JSON snapshot
pacemaker --once --json

# Continuous 1 Hz watch mode with a 3600-sample ring, emitting NDJSON anomalies only
pacemaker --watch --interval-ms 1000 --history 3600 --ndjson --anomalies-only

# Watch directory byte budgets and process prefixes, waking a listener over UDS
pacemaker --watch \
  --watch-dir "$HOME/worktrees:2048" \
  --watch-proc "worker" \
  --notify-uds /tmp/pacemaker-notify.sock
```

### CLI Flags

| Flag | Default | Description |
| --- | --- | --- |
| `--once` | default | Collect one snapshot, print it, and exit |
| `--watch` | off | Run continuously as the `pacemakerd` loop |
| `--json` / `--ndjson` | compact | Output structured JSON or NDJSON |
| `--anomalies-only` | off | Suppress routine snapshots; emit anomaly events only |
| `--interval-ms MS` | `1000` | Sampling interval in milliseconds (minimum `100`) |
| `--history N` | `3600` | Fixed history ring capacity in samples (minimum `1`) |
| `--z-threshold Z` | `3.5` | Statistical z-score threshold for anomaly alerts |
| `--watch-dir PATH:MAX_MIB` | none | Track directory utilisation and emergency MiB ceiling |
| `--watch-proc PREFIX` | none | Track processes matching `PREFIX` |
| `--notify-uds SOCK` | none | Emit anomaly event JSON lines to a Unix domain socket |
| `--harness agy\|opencode\|claude\|all` | off | Enable opt-in AI harness usage collectors |
| `--claude-dir PATH` | none | Override local Claude JSONL directory (implies `--harness claude`) |
| `--harness-interval-ms MS` | `60000` | Harness polling interval in milliseconds (minimum `100`) |
| `--opencode-days N` | default | Lookback window in days for `opencode stats` |
| `--version` / `-V` | — | Print `pacemaker 0.1.0` |
| `--help` / `-h` | — | Print concise usage text |

### Environment Variables

| Variable | Effect |
| --- | --- |
| `PACEMAKER_API_UDS` | Enable the local API on a Unix domain socket created with mode `0700` (stale socket files are replaced safely; non-sockets fail) |
| `PACEMAKER_API_HTTP_PORT` | Enable the local API on `127.0.0.1:<port>` (loopback only, `1..65535`) |
| `PACEMAKER_METRICS_ADDR` | Enable native Prometheus `/metrics` and `/healthz` HTTP/1.1 exposition (e.g. `127.0.0.1:9408`) |

## Anomaly Detection

`AnomalyDetector` evaluates every tick against three layers (defaults in `PacemakerConfig.defaults()`):

1. **Statistical z-score (`StatisticalZScore`, Warning):** Welford online mean/variance tracking (`OnlineSeries`) over load/core, CPU busy %, and memory free %. Evaluates before updating, requires `warmup_samples: 30`, triggers when `|z| >= 3.5` (signed by direction), and enforces `cooldown_samples: 5` hysteresis. The `stats.blood` toolkit also provides `Ewma` and robust MAD helpers.
2. **Linear drift slope (`DriftSlope`):** computes MiB/min growth over recent directory snapshots in the history ring (default trigger: `10.0 MiB/min`) to catch leaks well before ceilings hit.
3. **Hard emergency backstops (`EmergencyBackstop`, Critical):** conservative circuit breakers (`min_mem_free_pct: 12.0`, `min_disk_free_pct: 10.0`, `max_load_per_core: 3.0`, `max_swap_used_pct: 85.0`).

## Local API v1 (UID-scoped `0700` UDS / Loopback HTTP)

The full JSON Schema lives in [`docs/api-schema.json`](docs/api-schema.json). All request parameters are form-encoded (query string or body), with labels passed as `l.<key>=<value>`. In `--watch` mode, the daemon automatically feeds `host_load_1m`, `host_load_5m`, `host_load_15m`, `host_cpu_busy_pct`, `host_mem_free_pct`, and `host_swap_used_pct` into the registry.

| Method & Route | Parameters | Responses |
| --- | --- | --- |
| `GET /v1/metrics` | — | `200` discovered metrics (`name`, `series`, `label_keys`) |
| `GET /v1/query` | `name` (required), `n` (default `60`, max `3600`), `l.<key>` | `200` `points` (`[ts_ns, value]` pairs), `400`, `404` |
| `GET /v1/subscriptions` | — | `200` active subscriptions (max `64`) |
| `POST /v1/subscriptions` | `name`, `l.<key>` | `201` `{"id": N}`, `400`, `429` |
| `DELETE /v1/subscriptions/{id}` | — | `200` `{"deleted": N}`, `400`, `404` |
| `GET /v1/alarms` | — | `200` alarms with `op` (`gt`\|`lt`), `threshold`, `firing` (max `64`) |
| `POST /v1/alarms` | `name`, `op=gt\|lt`, `threshold`, `l.<key>` | `201` `{"id": N}`, `400`, `429` |
| `DELETE /v1/alarms/{id}` | — | `200` `{"deleted": N}`, `400`, `404` |
| `GET /v1/events` | — | `200` `text/event-stream` (`sample`, `alarm_fired`, `alarm_cleared`) |

See [`examples/README.md`](examples/README.md) for concise Python, TypeScript, Go, and Blood (`pacemaker.client`) examples.

## Native Prometheus `/metrics`

Set `PACEMAKER_METRICS_ADDR=127.0.0.1:9408` to expose Prometheus text exposition on `/metrics` and a health check on `/healthz`.

- Core gauges: `pacemaker_cpu_cores`, `pacemaker_load_1m`, `pacemaker_load_5m`, `pacemaker_load_15m`, `pacemaker_cpu_busy_pct`, `pacemaker_mem_total_mib`, `pacemaker_mem_avail_mib`, `pacemaker_mem_free_pct`, `pacemaker_swap_used_pct`, `pacemaker_psi_mem_some_avg10` (Linux PSI).
- Labelled gauges with bounded cardinality and stale-label resets: `pacemaker_disk_free_pct`, `pacemaker_disk_avail_kib`, plus directory and process RSS series.

## `pacemaker.client` Blood SDK

`src/client.blood` is transport-agnostic so callers can plug in any UDS or loopback socket:

- Build requests: `client_metrics()`, `client_query(name, labels, n)`, `client_subscribe(name, labels)`, `client_unsubscribe(id)`, `client_alarm(name, labels, gt, threshold)`, `client_delete_alarm(id)`.
- Serialise to HTTP/1.1: `ClientRequest.to_http(req)`.
- Parse replies: `parse_response(raw)`, `parse_points(body)`, `parse_sse_events(text)`.

## Opt-in AI Harness Collectors

All harness collectors are **disabled by default** and never access OAuth tokens or credentials:

- `--harness agy`: parses `agy usage --json` quota buckets and burn rates.
- `--harness opencode`: reads `opencode stats` over `--opencode-days`.
- `--harness claude` / `--claude-dir PATH`: reads local Claude JSONL session logs.
- `--harness all`: enables all three collectors on `--harness-interval-ms` (default `60000`).

## Build & Test

Requires Blood `0.0.25+` (pinned in [`package.blood`](package.blood)).

```sh
# Run the test suite
blood test

# Build a release binary
blood build --release
```

## Licence

MIT — see [`LICENSE`](LICENSE).
