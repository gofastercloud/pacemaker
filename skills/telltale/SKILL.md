---
name: telltale
description: Host, GPU, and container telemetry, statistical anomalies, namespaced custom ingest, WebUI, and runway/composite alarms via standalone Blood-native Telltale (not ClusterLabs HA cluster software).
---

# Telltale

Standalone Blood-native monitor and statistical anomaly detector for macOS and Linux (`telltale.bordersquirrel.io`). **Not** affiliated with ClusterLabs HA cluster software. Zero third-party dependencies.

## UDS, Namespace & Token Rules

1. **0700 state dir:** Never put `TELLTALE_API_UDS` in `/tmp`. Use a non-symlink `0700` directory:
   ```sh
   STATE_DIR="$HOME/.local/state/telltale"
   mkdir -p -m 0700 "$STATE_DIR"
   export TELLTALE_API_UDS="$STATE_DIR/telltale.sock"
   ```
   Pass `--state-dir "$STATE_DIR"` for atomic `0600` `learning.state` and `runtime.state`.
2. **Small windows:** Query `n=10..20` (default `60`, max `3600`). Check `status` first.
3. **Events over polling:** Use threshold, runway, or composite alarms, SSE `/v1/events`, or `--notify-uds` — never poll in loops.
4. **Custom metric namespaces:** `POST /v1/ingest` requires `<namespace>_<name>` (`[a-z][a-z0-9]{1,23}_`). Reserved prefixes (`host_`, `telltale_`, `gpu_`, `cgroup_`, `harness_`, `proc_`, `sys_`) return `403`. Default quota is `64` series/namespace (`256` global).

## Setup

- Build: `blood build --release -o ~/.local/bin/telltale` (Blood `0.0.25+`).
- Daemon: `TELLTALE_API_UDS="$STATE_DIR/telltale.sock" TELLTALE_API_HTTP_PORT=9410 TELLTALE_METRICS_ADDR="127.0.0.1:9408" telltale --watch --state-dir "$STATE_DIR" --learn 24h --anomalies-only`
- Register `telltale mcp` (stdio); supervise with `launchd`/`systemd --user` (`QUICKSTART.md`).

## CLI (`--uds PATH` except `mcp`, `bench`)

- `status` | `query NAME [10..20] [k=v..]` | `ingest NAME VAL [--counter] [--ts NS] [k=v..]`
- `alarms` | `alarms rm ID [--rule]` | `snooze DUR (--fp FP|--id N)` | `learn [DUR]`
- `mcp` (11 stdio tools) | `bench [--iters N] [--json]`

## MCP Tools

- Read: `telltale_status`, `telltale_list_metrics`, `telltale_query_series` (`n: 10..20`), `telltale_list_anomalies`, `telltale_list_alarms`, `telltale_learning_status`.
- Write: `telltale_ingest_metric`, `telltale_create_alarm` (`threshold`|`runway`|`composite`), `telltale_delete_alarm`, `telltale_snooze_alarm`, `telltale_start_learning`.

## Alarms & Learning

- Condition: `metric,op,threshold[,horizon_s]` (`gt`|`lt`|`runway`|`runway_lt`).
- Runway: `conditions=["host_mem_free_pct,runway_lt,10,1800"], for_s=30`.
- Composite: `combine="and", conditions=["host_cpu_busy_pct,gt,85","host_load_1m,gt,8"], for_s=60`.
- `--learn 24h` silences statistical/drift alerts while baselines warm up (backstops stay active unless `--learn-mute-backstops`).
- Host series: `host_load_1m|5m|15m`, `host_cpu_busy_pct`, `host_mem_free_pct`, `host_swap_used_pct`.
- WebUI: `GET /` on `TELLTALE_API_HTTP_PORT` (read-only, zero-CDN). Prometheus: `GET /metrics`, `/healthz` on `TELLTALE_METRICS_ADDR`.

Refs: `QUICKSTART.md`, `docs/API.md`, `docs/openapi.yaml`, `sdk/README.md`, `benchmarks/README.md`.
