# Agent Setup Guide

Complete guide for installing `telltale`, running it as a background daemon (`launchd` or `systemd --user`), registering its stdio MCP server across coding agents, configuring silent Learning Mode, setting runway/composite alarms, and scraping Prometheus `/metrics`.

> [!NOTE]
> **Not ClusterLabs HA Pacemaker.** This project is a standalone, Blood-native host/GPU/container telemetry monitor and statistical anomaly detector for AI agent runtimes. It is unrelated to ClusterLabs' Corosync/Pacemaker high-availability cluster resource manager.

`telltale` (`--version`: `0.1.2` per `src/main.blood:39`) has **zero external third-party dependencies** and **zero Jugular or orchestrator coupling**. It depends only on Blood `0.0.28` first-party packages (`mcp`, `mcp.stdio`, `toml`, and transitive `jsonrpc`).

## Tell Your Agent to Set Up Telltale

Copy and paste this prompt directly into Claude Code, OpenCode, Agy (Antigravity), or Cursor:

```text
Set up telltale (the standalone Blood-native telemetry monitor — NOT ClusterLabs HA Pacemaker) on this machine:

1. Build and install: check `blood --version` (needs 0.0.28). Build with `blood build --release -o ~/.local/bin/telltale` from this repo and verify `~/.local/bin/telltale --version`.
2. Private state directory: create `~/.local/state/telltale` with exact mode `0700` (non-symlink; never use `/tmp`). Place the API socket at `~/.local/state/telltale/api.sock` via `TELLTALE_API_UDS`.
3. Config: copy `examples/pacemaker.toml` to `~/.config/telltale/telltale.toml` and set `state_dir` to the absolute path of `~/.local/state/telltale`. Keep `prometheus_bind = "127.0.0.1:9408"` and `learn = "24h"` (silent Learning Mode with emergency backstops still enabled).
4. Background daemon: install and start a user service running `telltale --watch --config ~/.config/telltale/telltale.toml --anomalies-only` with `TELLTALE_API_UDS=~/.local/state/telltale/api.sock` (expanded to absolute path). Use a `launchd` LaunchAgent on macOS (`~/Library/LaunchAgents/local.telltale.plist`) or `systemd --user` on Linux (`~/.config/systemd/user/telltale.service`).
5. Register MCP: add `telltale` as a stdio MCP server running `~/.local/bin/telltale mcp` with env `TELLTALE_API_UDS=<abs>/api.sock` for whichever agent harnesses are installed (Claude Code, OpenCode, Agy, Cursor). Also link or install `skills/telltale/SKILL.md` if supported.
6. Verify & configure alarms: run `TELLTALE_API_UDS=<abs>/api.sock telltale status` and `telltale learn`, check `curl -sf http://127.0.0.1:9408/healthz` and `GET /metrics`, and create one predictive runway alarm (memory free % projected below 10% within 30 minutes) plus one composite alarm (high CPU and high load sustained for 60s).
7. Operating rule: query small windows (`n=10..20`) and rely on event alarms / SSE `/v1/events` instead of polling loops.
```

---

## 1. Build & Install

Requires Blood `0.0.28`:

```sh
blood --version
blood build --release -o "$HOME/.local/bin/telltale"
"$HOME/.local/bin/telltale" --help
```

## 2. Create the `0700` State Directory

`telltale` enforces a non-symlink directory with exact mode `0700` for `state_dir` (storing atomic `0600` `learning.state` and `runtime.state`). Always place `TELLTALE_API_UDS` inside this same directory — **never in `/tmp`**:

```sh
STATE_DIR="$HOME/.local/state/telltale"
mkdir -p -m 0700 "$STATE_DIR"
chmod 0700 "$STATE_DIR"
```

## 3. Configure `telltale.toml`

Copy [`examples/pacemaker.toml`](../examples/pacemaker.toml) and replace the placeholder `state_dir` with your absolute path:

```sh
mkdir -p "$HOME/.config/telltale"
cp examples/pacemaker.toml "$HOME/.config/telltale/telltale.toml"
```

> [!IMPORTANT]
> `telltale.toml` is parsed by Blood's first-party `pkg/toml` with strict key validation and does **not** expand `~` or `$HOME`. Use absolute paths for `state_dir` and `notify_uds`. Set `TELLTALE_API_UDS` (and optional `TELLTALE_API_HTTP_PORT`) as environment variables — they are not TOML keys.

CLI flags override values loaded from `--config`.

## 4. Run as a Background Daemon

### macOS (`launchd` LaunchAgent)

Replace `/Users/YOU` with your actual `$HOME` and save to `~/Library/LaunchAgents/local.telltale.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>local.telltale</string>
  <key>ProgramArguments</key>
  <array>
    <string>/Users/YOU/.local/bin/telltale</string>
    <string>--watch</string>
    <string>--config</string>
    <string>/Users/YOU/.config/telltale/telltale.toml</string>
    <string>--anomalies-only</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>TELLTALE_API_UDS</key>
    <string>/Users/YOU/.local/state/telltale/api.sock</string>
    <key>TELLTALE_METRICS_ADDR</key>
    <string>127.0.0.1:9408</string>
  </dict>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>/Users/YOU/.local/state/telltale/stdout.log</string>
  <key>StandardErrorPath</key>
  <string>/Users/YOU/.local/state/telltale/stderr.log</string>
</dict>
</plist>
```

Load and verify:

```sh
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/local.telltale.plist"
launchctl kickstart -k "gui/$(id -u)/local.telltale"
```

### Linux (`systemd --user`)

Save to `~/.config/systemd/user/telltale.service`:

```ini
[Unit]
Description=telltale system monitor and statistical anomaly detector
After=default.target

[Service]
Type=simple
Environment=TELLTALE_API_UDS=%h/.local/state/telltale/api.sock
Environment=TELLTALE_METRICS_ADDR=127.0.0.1:9408
ExecStart=%h/.local/bin/telltale --watch --config %h/.config/telltale/telltale.toml --anomalies-only
Restart=on-failure
RestartSec=2

[Install]
WantedBy=default.target
```

Enable and start:

```sh
systemctl --user daemon-reload
systemctl --user enable --now telltale
systemctl --user status telltale
```

## 5. Silent Learning Mode

Start Learning Mode via `learn = "24h"` in `telltale.toml`, `--learn 24h` on the CLI, or at runtime:

```sh
export TELLTALE_API_UDS="$HOME/.local/state/telltale/api.sock"
telltale learn          # inspect learning_enabled, learning_ready, samples, remaining_s
telltale learn 2h       # restart a 2-hour Learning Mode window (takes effect next tick)
```

While Learning Mode is active:

- Online Welford, EWMA, and MAD baselines (`LEARN_WINDOW_CAP = 64`) warm up silently and persist atomically to `learning.state` (`0600`) every 30 samples and on maturity.
- Statistical z-score and drift-slope alerts are suppressed until both the duration and `warmup_samples` (`30`) are reached.
- Conservative emergency backstops (`min_mem_free_pct: 12`, `min_disk_free_pct: 10`, `max_load_per_core: 3.0`, `max_swap_used_pct: 85`) stay **active** unless you pass `--learn-mute-backstops` (or `learn_mute_backstops = true`).

## 6. Register the MCP Server

`telltale mcp` speaks standard MCP over stdio using the consolidated 5-verb catalogue (`serve_mcp_compact`, with all 11 legacy tool aliases in `telltale_tools()` at `src/mcp_tools.blood:47` still accepted by `plan_tool`) and bridges calls directly to `TELLTALE_API_UDS` (or `--uds PATH`). Replace `/ABS/HOME` with your absolute home directory.

### Claude Code

```sh
claude mcp add telltale \
  -e TELLTALE_API_UDS="/ABS/HOME/.local/state/telltale/api.sock" \
  -- "/ABS/HOME/.local/bin/telltale" mcp
```

Or in `.mcp.json`:

```json
{
  "mcpServers": {
    "telltale": {
      "command": "/ABS/HOME/.local/bin/telltale",
      "args": ["mcp"],
      "env": {
        "TELLTALE_API_UDS": "/ABS/HOME/.local/state/telltale/api.sock"
      }
    }
  }
}
```

### OpenCode

Add to `opencode.json` (project root or `~/.config/opencode/opencode.json`):

```json
{
  "mcp": {
    "telltale": {
      "type": "local",
      "command": ["/ABS/HOME/.local/bin/telltale", "mcp"],
      "enabled": true,
      "environment": {
        "TELLTALE_API_UDS": "/ABS/HOME/.local/state/telltale/api.sock"
      }
    }
  }
}
```

### Agy (Antigravity)

Add to your Antigravity MCP config (`mcp_config.json`):

```json
{
  "mcpServers": {
    "telltale": {
      "command": "/ABS/HOME/.local/bin/telltale",
      "args": ["mcp"],
      "env": {
        "TELLTALE_API_UDS": "/ABS/HOME/.local/state/telltale/api.sock"
      }
    }
  }
}
```

### Cursor

Add to `~/.cursor/mcp.json` (or `.cursor/mcp.json` in a workspace):

```json
{
  "mcpServers": {
    "telltale": {
      "command": "/ABS/HOME/.local/bin/telltale",
      "args": ["mcp"],
      "env": {
        "TELLTALE_API_UDS": "/ABS/HOME/.local/state/telltale/api.sock"
      }
    }
  }
}
```

### Bundled Agent Skill

Copy or symlink [`skills/telltale/SKILL.md`](../skills/telltale/SKILL.md) into your agent's skills directory (for example `~/.claude/skills/telltale/SKILL.md` or `~/.config/opencode/skills/telltale/SKILL.md`). The skill stays under 120 lines and under 900 tokens to keep prompt overhead minimal.

## 7. Runway, Composite, and Snooze Alarms

Use alarms instead of polling loops. Runtime rules created via MCP or Local API v1 persist atomically to `runtime.state` (`0600`) inside `state_dir`.

| Kind | MCP `telltale_create_alarm` arguments |
| --- | --- |
| Threshold | `{"kind":"threshold","name":"host_mem_free_pct","op":"lt","threshold":15}` |
| Predictive runway | `{"kind":"runway","name":"mem_runway","conditions":["host_mem_free_pct,runway_lt,10,1800"],"for_s":30}` |
| Composite (`and`/`or` + debounce) | `{"kind":"composite","name":"host_hot","combine":"and","conditions":["host_cpu_busy_pct,gt,85","host_load_1m,gt,8"],"for_s":60}` |

Over the local `0700` UDS API (using Python or `curl --unix-socket`):

```sh
SOCK="$HOME/.local/state/telltale/api.sock"

# Predictive runway: warn if free memory is projected below 10% within 1800s (30m)
curl --unix-socket "$SOCK" -sS -X POST http://telltale/v1/alarms/rules \
  -d 'name=mem_runway&combine=and&for_s=30&c0=host_mem_free_pct,runway_lt,10,1800'

# Composite: warn if CPU > 85% AND 1m load > 8 sustained for 60s
curl --unix-socket "$SOCK" -sS -X POST http://telltale/v1/alarms/rules \
  -d 'name=host_hot&combine=and&for_s=60&c0=host_cpu_busy_pct,gt,85&c1=host_load_1m,gt,8'

# Mute rule id 2 for 30 minutes
telltale snooze 30m --id 2
```

Subscribe to fired/cleared events over Server-Sent Events (`GET /v1/events`) or configure `notify_uds` to wake a listener on anomaly events.

## 8. Prometheus `/metrics`

With `TELLTALE_METRICS_ADDR=127.0.0.1:9408` (or `prometheus_bind = "127.0.0.1:9408"` in `telltale.toml`):

```sh
curl -sf http://127.0.0.1:9408/healthz
curl -sf http://127.0.0.1:9408/metrics | head -n 30
```

Add a scrape job to `prometheus.yml`:

```yaml
scrape_configs:
  - job_name: telltale
    scrape_interval: 15s
    static_configs:
      - targets: ["127.0.0.1:9408"]
```

> [!NOTE]
> `record_platform_and_unify_prom` (`src/main.blood:320`) unifies host, GPU (`telltale_gpu_*`), thermal, Linux cgroup v2 (`telltale_cgroup_*`), and custom ingest metrics into Local API `GET /metrics` (`ApiState.registry`). `MetricsServer` (`TELLTALE_METRICS_ADDR`) exposes host gauges, platform series, and `telltale_scrapes_total`.
>
> For optional proxied/tailnet WebUI access, set exact-match `TELLTALE_API_ALLOWED_HOSTS` (requires at least one `[[ingest.namespaces]]` auth grant) and explicitly opt into `TELLTALE_API_TAILNET_READONLY_WEBUI=1` (default off/fail-closed). Mutations and `POST /v1/ingest` remain strictly authenticated.

## 9. Token-Efficient Agent Habits

- Query small windows: `telltale query host_load_1m 10` (or `n=10..20` in `telltale_metrics` / `telltale_query_series`), or fetch `telltale capsule` first for a `<150`-token digest.
- Call `telltale_capsule` or `telltale_metrics` (`action="status"`) before listing series or anomalies.
- Prefer `telltale_create_alarm` (threshold, runway, composite) and event streams over repeated polling.
- Never place `TELLTALE_API_UDS` in `/tmp` — keep it inside the `0700` state directory.

## Security & Further Reading

- [`SECURITY.md`](../SECURITY.md) — Shipped (wired) vs Staged (unwired) security controls, caveats, and hardening guidance
- [`docs/sdr/SDR-001-uds-uid-failclosed-and-0600-state.md`](sdr/SDR-001-uds-uid-failclosed-and-0600-state.md) — fail-closed UID auth and `0700`/`0600` atomic state
- [`docs/sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md`](sdr/SDR-002-loopback-csrf-ingest-bounds-and-bounded-probes.md) — loopback CSRF, ingest bounds, and bounded probes
- [`docs/api-schema.json`](api-schema.json) — Local API v1 JSON Schema
- [`benchmarks/README.md`](../benchmarks/README.md) — reproducible `telltale bench` suite
