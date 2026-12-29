# Pacemaker Benchmarks

Reproducible benchmark suite built into the standalone binary via `pacemaker bench`.

It measures **both** honest in-process microbenchmarks and realistic end-to-end workloads, keeping the two strictly separated so memory-only timings are never conflated with socket IPC, HTTP/1.1 parsing, or OS probe subprocess latency.

## Quickstart

Build a release binary and run the full benchmark suite:

```sh
blood build --release -o ./pacemaker
./pacemaker bench
```

### Flags

| Flag | Default | Description |
| --- | ---: | --- |
| `--iters N` | `1024` | Iterations per in-process microbenchmark |
| `--series N` | `256` | Distinct metric series for registry, ingest, and UDS benchmarks |
| `--e2e-iters N` | `200` | Live 0700 UDS `POST /v1/ingest` HTTP/1.1 round-trips |
| `--scrape-iters N` | `5` | Live host `PacemakerEngine.step` + loopback `GET /metrics` scrapes |
| `--micro-only` | off | Run only the four in-process microbenchmarks |
| `--e2e-only` | off | Run only the live UDS/HTTP and host scrape benchmarks |
| `--json` | off | Emit structured JSON instead of human-readable text |
| `--help`, `-h` | off | Print usage text and exit `0` |

### Cross-checking peak RSS with the OS

- **Linux**: `pacemaker bench` reads kernel `VmHWM` (peak RSS) from `/proc/self/status` (`VmRSS` fallback).
- **macOS**: `pacemaker bench` tracks the sampled high-water mark via `ps -o rss= -p <pid>`. For kernel-recorded `maximum resident set size`, wrap the run with `/usr/bin/time -l ./pacemaker bench` (or `/usr/bin/time -v ./pacemaker bench` on Linux).

## Benchmark Categories

### 1. In-Process Microbenchmarks (memory-only)

No socket connect/close, UID peer-credential checks, HTTP/1.1 parsing, or OS probe subprocesses:

- **`ring_push`**: `HistoryRing.push` wrap-around writes on a fixed 256-slot ring buffer.
- **`welford_ewma`**: `OnlineSeries.observe` + `Ewma.update` per sample with default ingest parameters.
- **`registry_record_<series>`**: Steady-state `MetricRegistry.record` hot path cycling across `<series>` pre-warmed series (default `256`).
- **`ingest_mad_<series>`**: Full `IngestEngine.ingest` (validation, registry write, Welford, EWMA, and active MAD window scoring) cycling across `<series>` pre-warmed series (default `256`).

### 2. End-to-End Benchmarks (live I/O)

- **`uds_post_ingest_<series>`**: Creates a live mode `0700` Unix domain socket (mode verified), verifies same-UID peer credentials, connects per request with `Connection: close`, sends HTTP/1.1 `POST /v1/ingest` cycling across `<series>` distinct series (default `256`), pumps `ApiServer`, drains the full HTTP reply, closes the fd, and validates HTTP `200 OK` with `"accepted":true`.
- **`host_step_metrics_scrape`**: Runs a live `PacemakerEngine.step` using `SystemProbe` (silent event sink so stdout stays clean), connects over loopback TCP (`127.0.0.1:0`) to `MetricsServer`, serves `GET /metrics` via `poll_once_into` (refreshing platform probes), drains the Prometheus text exposition payload, and validates HTTP `200 OK` containing `pacemaker_load_1m`.

## Failure Accounting & Caveats

- **Only HTTP 200 OK responses are counted**: Timed throughput (`ops/s`) and latency percentiles (`min`, `p50`, `p95`, `p99`, `max`) include **only** HTTP `200 OK` responses that pass body validation (`"accepted":true` for `/v1/ingest`, `pacemaker_load_1m` for `/metrics`).
- **Attempted vs OK**: Every row reports `ok=<ok>/<attempted>`. If any attempt fails or returns non-200 (`ok < attempted`), the row is flagged `[INCOMPLETE: N non-200/failed]`, JSON sets `"incomplete": true` and increments `"incomplete_count"`, and `pacemaker bench` exits with status `1`.
- **In-process vs UDS IPC**: In-process numbers measure pure in-memory data-structure and maths cost. UDS IPC numbers include kernel socket connect/accept/close, peer-UID checks, HTTP/1.1 serialisation/parsing, and response framing — typically an order of magnitude slower than direct calls.
- **Same-process `pump()`**: `uds_post_ingest_<series>` calls `ApiServer.pump()` synchronously in the same process to avoid artificial sleep jitter. A multi-process client talking to `pacemaker --watch` will observe additional OS scheduler wake-up latency (the daemon polls between ticks in 100 ms slices).
- **Short timer granularity**: On ARM64 macOS the monotonic clock ticks at ~41.7 ns; sub-100 ns microbenchmark samples can display `0.0us` when rounded to tenths of a microsecond. Microbenchmark `ops/s` is computed from the outer loop `total_ns`.
- **Host probe cost**: `host_step_metrics_scrape` is dominated by host OS subprocesses (on macOS: `sysctl`, `vm_stat`, `df`, `ioreg`, `memory_pressure`, `pmset`).

## Reference Run

Measured on macOS 27.3.0 (arm64, Apple Silicon), `blood 0.0.25 (store vintage #e480e909)`, `--release` build:

```text
$ ./pacemaker bench
pacemaker bench (os=macos, iters=1024, series=256, e2e_iters=200, scrape_iters=5)
peak_rss_kib=3920 (macos:ps_rss_highwater)

== In-Process Microbenchmarks (memory-only; NO UDS/HTTP/IPC/probe I/O) ==
  ring_push  ok=1024/1024  ops/s=22100401  min=0.0us  p50=0.0us  p95=0.0us  p99=0.0us  max=1.9us
    note: cap=256 wrap-around HistoryRing.push
  welford_ewma  ok=1024/1024  ops/s=24699696  min=0.0us  p50=0.0us  p95=0.0us  p99=0.0us  max=0.1us
    note: OnlineSeries.observe + Ewma.update
  registry_record_256  ok=1024/1024  ops/s=5425165  min=0.1us  p50=0.1us  p95=0.2us  p99=0.2us  max=0.3us
    note: steady-state hot path across 256 pre-warmed series
  ingest_mad_256  ok=1024/1024  ops/s=1178592  min=0.6us  p50=0.7us  p95=0.8us  p99=1.0us  max=3.0us
    note: full IngestEngine.ingest + Welford/EWMA/MAD across 256 pre-warmed series

== End-to-End Benchmarks (live 0700 UDS HTTP/1.1 & host probe + /metrics scrape) ==
  uds_post_ingest_256  ok=200/200  ops/s=54225  min=16.8us  p50=17.7us  p95=19.5us  p99=25.0us  max=123.1us
    note: live 0700 UDS HTTP/1.1 POST /v1/ingest across 256 series (same-process pump, Connection: close, dropped=0)
  host_step_metrics_scrape  ok=5/5  ops/s=6  min=89551.1us  p50=160387.2us  p95=211715.1us  p99=211715.1us  max=211715.1us
    note: live PacemakerEngine.step host probe + loopback /metrics scrape (last_bytes=4538, dropped=0)

Caveats:
  - In-process timings exclude socket connect/close, UID peer-cred checks, HTTP/1.1 parsing, and OS probe subprocesses.
  - E2E UDS benchmark uses a live 0700 socket with synchronous same-process pump() and Connection: close (excludes cross-process scheduler wake-up).
  - Throughput and latency percentiles include ONLY HTTP 200 ok responses; any ok < attempted marks the run INCOMPLETE and exits non-zero.
```

## Source Layout

- `src/bench.blood` — CLI flag parser, stats/percentile helpers, RSS parsers, text/JSON formatters, and `bench_main`
- `src/bench_e2e.blood` — In-process microbenchmarks, live 0700 UDS `POST /v1/ingest` runner, live `PacemakerEngine.step` + `/metrics` scrape runner, and RSS sampler
- `src/bench_tests.blood` — Deterministic unit tests (zero wall-clock sleeps)
- `src/main.blood` — Dispatches `pacemaker bench` to `bench_main`
