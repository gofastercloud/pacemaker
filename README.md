# pacemaker

Blazing-fast, lightweight, standalone **Blood-native** system monitor and statistical anomaly detector designed for AI agent runtimes and autonomous factories — supporting **macOS** and **Linux** with zero external dependencies.

## Why `pacemaker`?
- **Statistical anomaly detection first, hard limits as emergency backstops:** online Welford/EWMA z-score + linear drift-slope detection catches slow leaks (e.g. runaway worktree/cache growth) and sudden CPU/memory regime shifts *before* static thresholds trip.
- **Fixed-size ring buffer (default `3600` seconds):** continuous 1 Hz monitoring with flat, bounded memory overhead.
- **Decoupled wake-up stream:** emits structured NDJSON over stdout and/or a Unix domain socket (`--notify-uds`) so any orchestrator, agent harness, or daemon can wake immediately on anomalies without tight coupling.
- **macOS + Linux parity:** direct `/proc` reads on Linux (`/proc/loadavg`, `/proc/stat`, `/proc/meminfo`, `/proc/pressure/*`) and lightweight native probes on macOS (`sysctl`, `vm_stat`, `df`, `du`, `ps`).

## Quick Start
```sh
# Single JSON snapshot
pacemaker --once --json

# Continuous 1 Hz monitoring with 3600s history ring, NDJSON anomalies-only
pacemaker --watch --interval-ms 1000 --history 3600 --ndjson --anomalies-only

# Watch specific directory byte budgets & wake an orchestrator over UDS
pacemaker --watch --watch-dir "$HOME/.blood/worktree-dbs:2048" --notify-uds /tmp/factoryops.sock
```

## Build & Test
```sh
blood test
blood build --release
```

## Licence
MIT
