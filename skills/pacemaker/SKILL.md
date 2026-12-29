---
name: pacemaker
description: DEPRECATED redirect to skills/telltale/SKILL.md. Use Telltale for host, GPU, and container telemetry, anomaly detection, and alarms (not ClusterLabs HA Pacemaker).
---

# pacemaker (Deprecated — Redirect to Telltale)

> **Deprecated:** `pacemaker` has been renamed to **Telltale** (`telltale.bordersquirrel.io`). Read and follow [`skills/telltale/SKILL.md`](../telltale/SKILL.md) instead. **Not** affiliated with ClusterLabs HA Pacemaker.

## What Changed

| Legacy (`pacemaker`) | Current (`telltale`) |
| --- | --- |
| Binary / CLI | `telltale` (`capsule`, `status`, `query`, `ingest`, `alarms`, `snooze`, `learn`, `mcp`, `bench`) |
| API UDS env var | `TELLTALE_API_UDS="$HOME/.local/state/telltale/telltale.sock"` (never `/tmp`, exact mode `0700`) |
| HTTP / WebUI env var | `TELLTALE_API_HTTP_PORT` (loopback only, read-only zero-CDN WebUI) |
| Prometheus env var | `TELLTALE_METRICS_ADDR="127.0.0.1:9408"` (`/metrics`, `/healthz`) |
| Metrics prefixes | `telltale_gpu_*`, `telltale_cgroup_*`, `telltale_ingest_*`, `telltale_scrapes_total` |
| MCP surface | `telltale mcp` (5-verb compact default: `telltale_capsule`, `telltale_metrics`, `telltale_ingest`, `telltale_alarm`, `telltale_learn`) |

## Retained Compatibility Aliases

- Internal Blood source modules currently retain `namespace pacemaker` and `package.blood` keeps `entry: "pacemaker.main"`.
- `src/mcp_tools.blood` retains `pacemaker_tools()` (11-tool `telltale_*` catalog served by `src/mcp_server.blood`) and `plan_tool` accepts both the 5-verb and 11-tool `telltale_*` names.
- `src/api_http.blood` retains a legacy `current_uid()` wrapper returning `API_INVALID_UID` (never `0u32` / root); prefer `current_uid_checked()`.

Follow [`../telltale/SKILL.md`](../telltale/SKILL.md) for all new setup, CLI, MCP, and alarm workflows.
