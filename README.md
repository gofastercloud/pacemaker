<p align="center">
  <img src="docs/assets/pacemaker-logo.png" alt="Official BorderSquirrel Pacemaker mascot logo: a black-and-white squirrel wearing amber-lit headphones and holding a glowing emerald acorn" width="128" height="128" />
</p>

# pacemaker

Standalone **Blood-native** system monitor, metric registry, and statistical anomaly detector for AI agent runtimes and autonomous workloads — supporting **macOS** and **Linux**.

> [!NOTE]
> **Not ClusterLabs HA Pacemaker.** This project is a lightweight telemetry daemon, anomaly detector, and MCP server for AI agents and developer workstations. It is **not** affiliated with ClusterLabs' Corosync/Pacemaker high-availability cluster resource manager.

`pacemaker` v0.2.0 has **zero external third-party dependencies** and **zero Jugular or orchestrator coupling**. It compiles directly with Blood `0.0.25+` using only first-party Blood packages (`mcp`, `mcp.stdio`, `toml`, and transitive `jsonrpc` — pinned in [`package.lock`](package.lock)).

## Tell Your Agent to Set Up Pacemaker

Paste this into Claude Code, OpenCode, Agy (Antigravity), or Cursor:

```text
Set up pacemaker (the standalone Blood-native telemetry monitor — NOT ClusterLabs HA Pacemaker):
build from this repo with `blood build --release -o ~/.local/bin/pacemaker` (Blood 0.0.25+),
create a non-symlink 0700 state dir at ~/.local/state/pacemaker (never /tmp) and place
PACEMAKER_API_UDS at ~/.local/state/pacemaker/api.sock, copy examples/pacemaker.toml to
~/.config/pacemaker/pacemaker.toml (setting absolute state_dir, learn = "24h", and
prometheus_bind = "127.0.0.1:9408"), install and start a launchd (macOS) or systemd --user
(Linux) daemon running `pacemaker --watch --config ~/.config/pacemaker/pacemaker.toml --anomalies-only`,
register `pacemaker mcp` (stdio) with PACEMAKER_API_UDS for Claude Code/OpenCode/Agy/Cursor,
verify `pacemaker status`, `pacemaker learn`, and `http://127.0.0.1:9408/healthz`, and create
a predictive runway alarm (memory free % < 10% within 30m) plus a composite alarm (CPU > 85%
and load > 8 for 60s). Query small windows (n=10..20) and use event alarms instead of polling loops.
```

Full walkthrough, launchd/systemd units, and per-agent MCP configs: [`docs/agent-setup.md`](docs/agent-setup.md) · Bundled agent skill (<=120 lines / <900 tokens): [`skills/pacemaker/SKILL.md`](skills/pacemaker/SKILL.md).

## Live WebUI & Website

Enable the built-in single-page WebUI (zero CDN, pure Blood HTML/CSS/SVG served at `GET /` and `GET /ui`, styled with BorderSquirrel's obsidian, crimson, and Cherenkov palette) by setting `PACEMAKER_API_HTTP_PORT` on `--watch` (for example `PACEMAKER_API_HTTP_PORT=9410`, then opening `http://127.0.0.1:9410/`).

![Pacemaker lightweight WebUI dashboard showing live host telemetry KPI cards (CPU Busy 100.0%, Load Avg 10.57, RAM Free 56.6%, Swap Used 69.1%, 2 alarms firing of 6 armed, and 10m 47s uptime across 6 series and 3408 samples), four SVG trend charts (CPU Busy %, Load 1m, RAM Free %, Swap Used %), Learning and SSE Live status pills, and active threshold and composite alarm rules](docs/assets/pacemaker-webui.png)

*Live capture of `pacemaker --watch` serving the embedded WebUI (`GET /`) over loopback HTTP with Learning Mode active, SSE connected, real host telemetry series, and armed/firing threshold and composite rules.*

![BorderSquirrel Pacemaker landing page at pacemaker.bordersquirrel.io reading "Catch real service drift without running a heavy metrics cluster." with benchmark receipts and agent setup prompt actions](docs/assets/pacemaker-site.png)

*Landing page preview from `pacemaker.bordersquirrel.io`.*

## Highlights

- **Statistical anomaly detection first, hard limits as backstops:** online **Welford** z-score, **EWMA**, robust **MAD** primitives, and linear **drift-slope** detection catch slow leaks (runaway caches, worktrees, memory growth) and sudden regime shifts *before* static thresholds trip.
- **Silent Learning Mode:** `--learn 24h` (or `learn = "24h"` in `pacemaker.toml`) builds Welford/EWMA/MAD baselines via an O(1) circular window (`LEARN_WINDOW_CAP = 64`), suppresses statistical/drift noise while keeping emergency backstops active, and persists atomically to `0600` `learning.state`.
- **Runway, composite, and snooze alarms:** predictive linear time-to-limit (`runway` / `runway_lt` with `horizon_s`), multi-condition `and`/`or` rules with `for_s` anti-flap debounce, and fingerprint snooze TTLs — persisted atomically in `runtime.state`.
- **MCP server & crisp CLI verbs:** `pacemaker mcp` serves 11 stdio MCP tools via first-party Blood `pkg/mcp` + `pkg/mcp/stdio`, sharing `plan_tool` with 7 CLI verbs (`status`, `query`, `ingest`, `alarms`, `snooze`, `learn`, `mcp`).
- **Custom metric push ingestion:** `POST /v1/ingest` and `pacemaker.client` push gauges and counters into `MetricRegistry` with Welford/EWMA/MAD anomaly scoring and bounded cardinality.
- **Declarative `pacemaker.toml`:** strict key-validated TOML config via first-party Blood `pkg/toml` with CLI flag overrides and atomic `0600` state files in a verified non-symlink `0700` `state_dir`.
- **Bounded memory:** fixed-size history ring (`--history`, default `3600` ticks at 1 Hz) and bounded per-series rings in `MetricRegistry`.
- **macOS + Linux + GPU/container parity:** direct `/proc` reads and Linux cgroups v2 (`memory.current`/`max`, `cpu.stat`, `pids.current`/`max`), plus non-root macOS probes (`sysctl`, `vm_stat`, Apple Silicon `ioreg -c AGXAccelerator` GPU stats, `memory_pressure`, `pmset -g therm`).
- **Native Prometheus `/metrics` & `/healthz`:** bounded cardinality (default caps: 64 mounts, 64 dirs, 64 procs), label escaping, and stale-label resets.
- **Opt-in AI harness collectors:** token usage, cost, and quota burn rates via public CLI stats (`agy`, `opencode`) or local Claude JSONL logs — **zero OAuth or credential access**.
- **Reproducible benchmarks:** built-in `pacemaker bench` suite separating memory-only microbenchmarks from live `0700` UDS HTTP/1.1 and host-probe scrape benchmarks.

## Architecture

```mermaid
flowchart LR
    Probes["OS, GPU & cgroup v2 Probes<br/>Linux /proc + cgroup · macOS ioreg/sysctl"] --> Engine["PacemakerEngine<br/>HistoryRing · LearningState"]
    Harness["Opt-in Harness Collectors<br/>agy · opencode · claude JSONL"] --> Engine
    Engine --> Anomaly["AnomalyDetector<br/>Welford z-score · Drift · Backstops"]
    Engine --> Prom["MetricsServer<br/>/metrics · /healthz"]
    Engine --> Reg["MetricRegistry<br/>Bounded SeriesRings + Schema"]
    Ingest["POST /v1/ingest<br/>Gauges & Counters + MAD"] --> Reg
    Reg --> Api["Local API v1<br/>0700 UDS · 127.0.0.1 TCP · SSE"]
    Api --> Mcp["pacemaker mcp & CLI Verbs<br/>11 Tools · 7 Verbs"]
    Api --> Clients["Clients & pacemaker.client"]
```

### Module Layout (`src/`)

| Area | Modules | Responsibility |
| --- | --- | --- |
| CLI, daemon & verbs | `main.blood`, `daemon.blood`, `cli_cmds.blood`, `types.blood` | Argument parsing, `PacemakerEngine`, `--watch` (`pacemakerd`) loop, CLI verbs |
| Config & state | `config.blood`, `learning.blood` | First-party `pkg/toml` config, silent Learning Mode, `0700`/`0600` atomic state |
| Probes & parsers | `probe.blood`, `probe_platform.blood`, `parse_linux.blood`, `parse_macos.blood` | CPU, load, memory, swap, PSI, disk, dir, proc, cgroup v2, Apple GPU, thermal |
| Statistics & anomalies | `stats.blood`, `ring.blood`, `anomaly.blood` | Online Welford, EWMA, MAD, least-squares slope, cooldown, emergency backstops |
| Registry & ingest | `registry.blood`, `registry_ring.blood`, `registry_schema.blood`, `ingest.blood` | Dynamic per-series rings, validation, schema discovery, external push ingestion |
| Local API & alarms | `api.blood`, `api_http.blood`, `alarms.blood`, `alarms_advanced.blood`, `notify.blood` | HTTP/1.1 router, `0700` UDS / loopback server, SSE, threshold/runway/composite/snooze |
| MCP & client SDK | `mcp_server.blood`, `mcp_tools.blood`, `mcp_client.blood`, `client.blood` | Stdio MCP server (11 tools), UDS bridge, transport-agnostic `pacemaker.client` |
| Prometheus & harness | `metrics_http.blood`, `harness_usage.blood` | `/metrics` + `/healthz` exporter, opt-in `agy`/`opencode`/Claude JSONL collectors |
| Benchmarks | `bench.blood`, `bench_e2e.blood` | Reproducible `pacemaker bench` micro + live UDS/host scrape runners |

## Quick Start

### 1. Standalone Snapshot & Daemon

```sh
# Single compact or JSON snapshot
pacemaker --once
pacemaker --once --json

# Hardened private state dir (never use /tmp for PACEMAKER_API_UDS)
STATE_DIR="$HOME/.local/state/pacemaker"
mkdir -p -m 0700 "$STATE_DIR"

# Continuous 1 Hz watch mode with Learning Mode, local UDS API, and Prometheus /metrics
PACEMAKER_API_UDS="$STATE_DIR/api.sock" \
PACEMAKER_METRICS_ADDR="127.0.0.1:9408" \
pacemaker --watch --state-dir "$STATE_DIR" --learn 24h --anomalies-only

# Or drive everything from a declarative TOML file (see examples/pacemaker.toml)
PACEMAKER_API_UDS="$STATE_DIR/api.sock" \
pacemaker --watch --config examples/pacemaker.toml --anomalies-only
```

### 2. CLI Verbs (share `plan_tool` with `pacemaker mcp`)

All verbs except `mcp` accept `--uds PATH` or read `PACEMAKER_API_UDS`:

```sh
export PACEMAKER_API_UDS="$HOME/.local/state/pacemaker/api.sock"
pacemaker status
pacemaker query host_load_1m 10            # keep windows lean (n=10..20)
pacemaker ingest queue_depth 42 env=prod
pacemaker alarms
pacemaker alarms rm 3 --rule
pacemaker snooze 30m --id 2
pacemaker learn                            # status (or `pacemaker learn 2h` to restart)
pacemaker mcp                              # stdio MCP server
```

### 3. Daemon Flags

| Flag | Default | Description |
| --- | --- | --- |
| `--once` | default | Collect one snapshot, print it, and exit |
| `--watch` | off | Run continuously as the `pacemakerd` loop |
| `--config PATH` | none | Load declarative `pacemaker.toml` (CLI flags override file values) |
| `--state-dir PATH` | none | Non-symlink `0700` dir for atomic `0600` `learning.state` and `runtime.state` |
| `--learn DURATION` | off | Silent Learning Mode window (e.g. `30m`, `2h`, `24h`, `1d`) |
| `--learn-mute-backstops` | off | Also suppress emergency backstops during Learning Mode |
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
| `--version` / `-V` | — | Print version string (`pacemaker 0.1.0` until release bump) |
| `--help` / `-h` | — | Print concise usage text |

### Environment Variables

| Variable | Effect |
| --- | --- |
| `PACEMAKER_API_UDS` | Enable Local API v1 on a Unix domain socket created with mode `0700` (place inside a `0700` `state_dir`, never `/tmp`) |
| `PACEMAKER_API_HTTP_PORT` | Enable Local API v1 on `127.0.0.1:<port>` (loopback only, `1..65535`) |
| `PACEMAKER_METRICS_ADDR` | Enable native Prometheus `/metrics` and `/healthz` HTTP/1.1 exposition (e.g. `127.0.0.1:9408`) |

## Anomaly Detection & Learning Mode

`AnomalyDetector` evaluates every tick against three layers (`PacemakerConfig.defaults()`):

1. **Statistical z-score (`StatisticalZScore`, Warning):** Welford online mean/variance (`OnlineSeries`) over load/core, CPU busy %, and memory free %. Evaluates before updating, requires `warmup_samples: 30`, triggers when `|z| >= 3.5`, and enforces `cooldown_samples: 5` hysteresis.
2. **Linear drift slope (`DriftSlope`):** computes MiB/min growth over recent directory snapshots (default trigger: `10.0 MiB/min`).
3. **Hard emergency backstops (`EmergencyBackstop`, Critical):** conservative circuit breakers (`min_mem_free_pct: 12.0`, `min_disk_free_pct: 10.0`, `max_load_per_core: 3.0`, `max_swap_used_pct: 85.0`).

During **Learning Mode** (`--learn`), layers 1 and 2 are suppressed while Welford, EWMA, and MAD baselines warm up; layer 3 stays active unless `--learn-mute-backstops` is set.

## Local API v1

Full JSON Schema: [`docs/api-schema.json`](docs/api-schema.json). Parameters are form-encoded with labels as `l.<key>=<value>`. Built-in host series in `--watch` mode: `host_load_1m`, `host_load_5m`, `host_load_15m`, `host_cpu_busy_pct`, `host_mem_free_pct`, and `host_swap_used_pct`.

| Method & Route | Parameters | Responses |
| --- | --- | --- |
| `GET /v1/status` | — | `200` counts + Learning Mode status |
| `GET /v1/anomalies` | — | `200` recent anomaly buffer (max `64`) |
| `GET /v1/learning` / `POST /v1/learning` | `secs` (`1..2592000`) | `200` status / `202` accepted |
| `GET /v1/metrics` | — | `200` discovered metrics (`name`, `series`, `label_keys`) |
| `GET /v1/query` | `name`, `n` (default `60`, max `3600`; recommend `10..20`), `l.<key>` | `200` `points`, `400`, `404` |
| `POST /v1/ingest` | `name`, `value`, `type=gauge\|counter`, `ts`, `l.<key>` | `200` `ingest_result`, `400`, `429` |
| `GET/POST/DELETE /v1/subscriptions` | `name`, `l.<key>` / `{id}` | `200` / `201` / `400` / `404` / `429` |
| `GET/POST/DELETE /v1/alarms` | `name`, `op=gt\|lt`, `threshold`, `l.<key>` / `{id}` | `200` / `201` / `400` / `404` / `429` |
| `GET/POST/DELETE /v1/alarms/rules` | `name`, `c0..c7`, `combine=and\|or`, `for_s`, `l.<key>` / `{id}` | `200` / `201` / `400` / `404` / `429` |
| `GET/POST/DELETE /v1/snooze` | `fingerprint`\|`id`, `ttl_s` / `{fingerprint}` | `200` / `201` / `400` / `404` |
| `GET /v1/events` | — | `200` `text/event-stream` (`sample`, `alarm_*`, `rule_*`, `ingest_anomaly`) |
| `GET /metrics` | — | `200` Prometheus 0.0.4 (ingest series on API; host/GPU/cgroup on `MetricsServer` — unification tracked in `ADR-001`) |

See [`examples/README.md`](examples/README.md) for Python, TypeScript, Go, and Blood (`pacemaker.client`) snippets.

## `pacemaker.client` Blood SDK

`src/client.blood` is transport-agnostic for any UDS or loopback socket:

- Build requests: `client_metrics()`, `client_query(name, labels, n)`, `client_subscribe(name, labels)`, `client_unsubscribe(id)`, `client_alarm(name, labels, gt, threshold)`, `client_delete_alarm(id)`, `client_ingest(name, labels, value, is_counter, ts_ns)`, `client_push_gauge(...)`, `client_push_counter(...)`.
- Serialise to HTTP/1.1: `ClientRequest.to_http(req)`.
- Parse replies: `parse_response(raw)`, `parse_points(body)`, `parse_sse_events(text)`.

## Benchmarks

Reproduce locally with the built-in benchmark subcommand (see [`benchmarks/README.md`](benchmarks/README.md) for flags and JSON output):

```sh
blood build --release -o ./pacemaker
./pacemaker bench
```

`pacemaker bench` **strictly separates** memory-only microbenchmarks from live I/O end-to-end benchmarks so in-process timings are never conflated with socket IPC or OS probe subprocess latency.

Reference run — macOS 27.3.0 (arm64, Apple Silicon), `blood 0.0.25 (store vintage #e480e909)`, `--release`, `peak_rss_kib=3920` (`macos:ps_rss_highwater`):

### In-Process Microbenchmarks (memory-only; NO UDS/HTTP/IPC/probe I/O)

| Benchmark | OK / Attempted | Throughput | p50 | p95 | p99 | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ring_push` (cap=256 wrap-around) | `1024/1024` | `22,100,401 ops/s` | `0.0 µs` | `0.0 µs` | `0.0 µs` | `1.9 µs` |
| `welford_ewma` (`observe` + `update`) | `1024/1024` | `24,699,696 ops/s` | `0.0 µs` | `0.0 µs` | `0.0 µs` | `0.1 µs` |
| `registry_record_256` (256 pre-warmed series) | `1024/1024` | `5,425,165 ops/s` | `0.1 µs` | `0.2 µs` | `0.2 µs` | `0.3 µs` |
| `ingest_mad_256` (`IngestEngine` + Welford/EWMA/MAD) | `1024/1024` | `1,178,592 ops/s` | `0.7 µs` | `0.8 µs` | `1.0 µs` | `3.0 µs` |

### End-to-End Benchmarks (live `0700` UDS HTTP/1.1 & host probe + `/metrics` scrape)

| Benchmark | OK / Attempted | Throughput | p50 | p95 | p99 | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `uds_post_ingest_256` (`POST /v1/ingest`, 256 series) | `200/200` | `54,225 ops/s` | `17.7 µs` | `19.5 µs` | `25.0 µs` | `123.1 µs` |
| `host_step_metrics_scrape` (host probe + `GET /metrics`) | `5/5` | `6 ops/s` | `160.4 ms` | `211.7 ms` | `211.7 ms` | `211.7 ms` |

**Caveats:**
- **Only HTTP `200 OK` validated responses count:** any `ok < attempted` flags `[INCOMPLETE]` and exits with status `1`.
- **Same-process `pump()`:** `uds_post_ingest_256` uses a live `0700` socket with peer-UID checks, `Connection: close`, and synchronous same-process `pump()`, excluding cross-process OS scheduler wake-up.
- **Timer granularity & host probes:** ARM64 macOS monotonic ticks (~41.7 ns) round sub-100 ns samples to `0.0 µs` (`ops/s` uses outer-loop `total_ns`). `host_step_metrics_scrape` is dominated by macOS subprocess probes (`sysctl`, `vm_stat`, `df`, `ioreg`, `memory_pressure`, `pmset`).

## Documentation & Governance

- [`docs/agent-setup.md`](docs/agent-setup.md) — daemon setup (`launchd`/`systemd`), MCP registration, Learning Mode, alarms
- [`skills/pacemaker/SKILL.md`](skills/pacemaker/SKILL.md) — bundled agent skill (<=120 lines / <900 tokens)
- [`examples/pacemaker.toml`](examples/pacemaker.toml) & [`examples/README.md`](examples/README.md) — config and client examples
- [`benchmarks/README.md`](benchmarks/README.md) — reproducible benchmark methodology & raw output
- [`ARCHITECTURE.md`](ARCHITECTURE.md), [`SECURITY.md`](SECURITY.md), [`docs/REQUIREMENTS.md`](docs/REQUIREMENTS.md), [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md), [`docs/api-schema.json`](docs/api-schema.json)
- ADRs/SDRs: [`ADR-001`](docs/adr/ADR-001-zero-alloc-idle-tick-and-unified-metrics.md), [`ADR-002`](docs/adr/ADR-002-1p-toml-and-compact-mcp-payloads.md), [`SDR-001`](docs/sdr/SDR-001-uds-uid-failclosed-and-0600-state.md), [`SDR-002`](docs/sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md)

## Build & Test

Requires Blood `0.0.25+` (pinned in [`package.blood`](package.blood)).

```sh
blood check
blood test
blood build --release
```

## Licence

MIT — see [`LICENSE`](LICENSE).
