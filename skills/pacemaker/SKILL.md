---
name: pacemaker
description: Host/GPU/container telemetry, statistical anomalies, custom ingest, and runway/composite alarms via standalone Blood-native pacemaker (NOT ClusterLabs HA Pacemaker).
---

# pacemaker

Standalone Blood-native monitor and anomaly detector (macOS/Linux). **Not** ClusterLabs HA Pacemaker. Zero external deps, zero Jugular coupling.

## UDS & Token Rules

1. **0700 state dir:** Never put `PACEMAKER_API_UDS` in `/tmp`. Use a non-symlink `0700` dir:
   ```sh
   STATE_DIR="$HOME/.local/state/pacemaker"
   mkdir -p -m 0700 "$STATE_DIR"
   export PACEMAKER_API_UDS="$STATE_DIR/api.sock"
   ```
   Pass `--state-dir "$STATE_DIR"` for atomic `0600` `learning.state` and `runtime.state`.
2. **Small windows:** Query `n=10..20` (default `60`, max `3600`). Check `status` first.
3. **Events over polling:** Use alarms (threshold/runway/composite), SSE `/v1/events`, or `--notify-uds` — never poll in loops.

## Setup

- Build: `blood build --release -o ~/.local/bin/pacemaker` (Blood `0.0.25+`).
- Start: `PACEMAKER_API_UDS="$STATE_DIR/api.sock" PACEMAKER_METRICS_ADDR="127.0.0.1:9408" pacemaker --watch --state-dir "$STATE_DIR" --learn 24h --anomalies-only`
- Run via `launchd` (macOS) or `systemd --user` (Linux); register `pacemaker mcp` (stdio). See `docs/agent-setup.md`.

## CLI Verbs (accept `--uds PATH` except `mcp`)

- `pacemaker status` — counts + Learning Mode
- `pacemaker query NAME [10..20] [k=v..]` — recent points
- `pacemaker ingest NAME VAL [--counter] [--ts NS] [k=v..]` — push sample
- `pacemaker alarms` | `pacemaker alarms rm ID [--rule]`
- `pacemaker snooze DUR (--fp FP | --id N)` — mute (`30m`, `2h`, `1d`)
- `pacemaker learn [DUR]` — status or restart Learning Mode
- `pacemaker mcp` — stdio MCP server (11 tools)

## MCP Tools

- Read: `pacemaker_status`, `pacemaker_list_metrics`, `pacemaker_query_series` (`n: 10..20`), `pacemaker_list_anomalies`, `pacemaker_list_alarms`, `pacemaker_learning_status`.
- Write: `pacemaker_ingest_metric`, `pacemaker_create_alarm` (`threshold`|`runway`|`composite`), `pacemaker_delete_alarm`, `pacemaker_snooze_alarm`, `pacemaker_start_learning`.

## Alarms & Learning

- Threshold: `kind="threshold", name="host_mem_free_pct", op="lt", threshold=15`
- Runway: `kind="runway", name="mem_runway", conditions=["host_mem_free_pct,runway_lt,10,1800"], for_s=30`
- Composite: `kind="composite", name="host_hot", combine="and", conditions=["host_cpu_busy_pct,gt,85","host_load_1m,gt,8"], for_s=60`
- Condition syntax: `metric,op,threshold[,horizon_s]` (`gt`|`lt`|`runway`|`runway_lt`).
- `--learn 24h`: silences statistical/drift alerts while baselines warm up; backstops stay active unless `--learn-mute-backstops`.
- Host series: `host_load_1m`, `host_load_5m`, `host_load_15m`, `host_cpu_busy_pct`, `host_mem_free_pct`, `host_swap_used_pct`.
- Metrics: `PACEMAKER_METRICS_ADDR=127.0.0.1:9408` exposes `/metrics` (host, GPU, cgroup v2, thermal) + `/healthz`; API `GET /metrics` exposes `pacemaker_ingest_*`.

Refs: `docs/agent-setup.md`, `examples/pacemaker.toml`, `docs/api-schema.json`, `pacemaker bench`.
