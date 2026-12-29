---
name: telltale
description: Host, GPU, and container telemetry, statistical anomalies, namespaced custom ingest, <150-token capsule digest, WebUI, and runway/composite alarms via standalone Blood-native Telltale (not ClusterLabs HA cluster software).
---

# Telltale

Standalone Blood-native monitor and statistical anomaly detector for macOS and Linux (`telltale.bordersquirrel.io`). **Not** affiliated with ClusterLabs HA cluster software. Zero third-party dependencies. Replaces legacy `skills/pacemaker/SKILL.md`.

## UDS, Namespace & Token Rules

1. **0700 state dir:** Never put `TELLTALE_API_UDS` in `/tmp`. Use a non-symlink `0700` directory:
   ```sh
   STATE_DIR="$HOME/.local/state/telltale"
   mkdir -p -m 0700 "$STATE_DIR"
   export TELLTALE_API_UDS="$STATE_DIR/telltale.sock"
   ```
   Pass `--state-dir "$STATE_DIR"` for atomic `0600` `learning.state` and `runtime.state`.
2. **Capsule first, small windows:** Call `capsule` (`<150` tokens: pressure state, `runway_s`, `bottleneck`, `reason`, vitals, top 3 series) before querying `n=10..20` (default `20`, max `3600`).
3. **Events over polling:** Use threshold, runway, or composite alarms, SSE `/v1/events` (pressure states `NOMINAL | ELEVATED | SATURATED | HALT_DEADMAN`), or `--notify-uds` — never poll in loops.
4. **Custom metric namespaces:** `POST /v1/ingest` requires `<namespace>_<name>` (`[a-z][a-z0-9]{1,23}_`). Reserved prefixes (`host_`, `telltale_`, `gpu_`, `cgroup_`, `harness_`, `proc_`, `sys_`) return `403`. Default quota is `64` series/namespace (`256` global).

## Setup

- Build: `blood build --release -o ~/.local/bin/telltale` (Blood `0.0.26+`).
- Daemon: `TELLTALE_API_UDS="$STATE_DIR/telltale.sock" TELLTALE_API_HTTP_PORT=9410 TELLTALE_METRICS_ADDR="127.0.0.1:9408" telltale --watch --state-dir "$STATE_DIR" --learn 24h --anomalies-only`
- Register `telltale mcp` (stdio); supervise with `launchd`/`systemd --user` (`QUICKSTART.md`).

## CLI (`--uds PATH` except `mcp`, `bench`)

- `capsule` | `status` | `query NAME [10..20] [k=v..]` | `ingest NAME VAL [--counter] [--ts NS] [k=v..]`
- `alarms` | `alarms rm ID [--rule]` | `snooze DUR (--fp FP|--id N)` | `learn [DUR]`
- `mcp` (consolidated 5-verb stdio server) | `bench [--iters N] [--json]`

## MCP Tools

- **Consolidated 5-verb surface** (`telltale mcp` default, minimal schema tokens):
  - `telltale_capsule` — `<150`-token situational digest (`state`, `runway_s`, `bottleneck`, `vitals`).
  - `telltale_metrics` — `action`: `status | list | query | anomalies` (`n=10..20`).
  - `telltale_ingest` — push gauge/counter sample.
  - `telltale_alarm` — `action`: `list | create | delete | snooze` (`threshold | composite | runway | rule`).
  - `telltale_learn` — `action`: `status | start`.
- **Legacy 11-tool aliases** (still accepted by `plan_tool`): `telltale_status`, `telltale_list_metrics`, `telltale_query_series`, `telltale_list_anomalies`, `telltale_list_alarms`, `telltale_learning_status`, `telltale_ingest_metric`, `telltale_create_alarm`, `telltale_delete_alarm`, `telltale_snooze_alarm`, `telltale_start_learning`.

## Alarms, Learning & v0.3–v0.5 Modules

- Condition: `metric,op,threshold[,horizon_s]` (`gt | lt | runway | runway_lt`).
- Runway: `conditions=["host_mem_free_pct,runway_lt,10,1800"], for_s=30`.
- Composite: `combine="and", conditions=["host_cpu_busy_pct,gt,85","host_load_1m,gt,8"], for_s=60`.
- `--learn 24h` silences statistical/drift alerts while baselines warm up (backstops stay active unless `--learn-mute-backstops`).
- Host/platform series: `host_load_1m|5m|15m`, `host_load_per_core`, `host_proc_pressure_pct`, `host_cpu_busy_pct`, `host_mem_free_pct`, `host_swap_used_pct`, `telltale_gpu_*`, `telltale_cgroup_*`.
- Surfaces: `GET /` (read-only zero-CDN WebUI on `TELLTALE_API_HTTP_PORT`); `GET /metrics`, `/healthz` on `TELLTALE_METRICS_ADDR`.
- Tested v0.3–v0.5 library modules (pending daemon wiring): OTLP/HTTP JSON `gen_ai.*` receiver + rollup exporter, pure numeric/hash FinOps & deadman safety vitals, write-only `0600` `telltale-ingest.sock`, `4–16 MiB` CRC-32 `DiskFlightRing`, and edge/CI-only `60 s` OTLP rollup push.

Refs: `ARCHITECTURE.md`, `SECURITY.md`, `QUICKSTART.md`, `docs/API.md`, `docs/openapi.yaml`, `sdk/README.md`, `benchmarks/README.md`.
