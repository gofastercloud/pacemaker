# Telltale SDKs

Generated, zero-external-dependency client libraries derived deterministically from [`docs/openapi.yaml`](../docs/openapi.yaml) (and its matching machine-readable companion [`docs/openapi.json`](../docs/openapi.json)).

## Available Targets

| Language | Path | Runtime Dependencies |
| --- | --- | --- |
| Python (>=3.9) | [`sdk/python/telltale_client.py`](python/telltale_client.py) ([`pyproject.toml`](python/pyproject.toml)) | None (standard library only) |
| TypeScript (Node >=18) | [`sdk/typescript/src/index.ts`](typescript/src/index.ts) ([`package.json`](typescript/package.json)) | None (Node built-ins only) |
| Go (>=1.22) | [`sdk/go/telltale.go`](go/telltale.go) ([`go.mod`](go/go.mod)) | None (standard library only) |
| Rust (2021 edition) | [`sdk/rust/src/lib.rs`](rust/src/lib.rs) ([`Cargo.toml`](rust/Cargo.toml)) | None (`std` only; no TLS bundled) |

## Regenerating and Verifying

The generator driver ([`scripts/gen_sdk.py`](../scripts/gen_sdk.py)) and all four renderers ([`sdk_render_python.py`](../scripts/sdk_render_python.py), [`sdk_render_ts.py`](../scripts/sdk_render_ts.py), [`sdk_render_go.py`](../scripts/sdk_render_go.py), [`sdk_render_rust.py`](../scripts/sdk_render_rust.py)) use the Python standard library only and emit deterministic, byte-identical output.

Run with `PYTHONDONTWRITEBYTECODE=1` to keep the working tree free of `__pycache__` files:

```sh
# Regenerate all configured SDK targets
PYTHONDONTWRITEBYTECODE=1 python3 scripts/gen_sdk.py

# Verify checked-in SDK files match the OpenAPI spec without writing files
PYTHONDONTWRITEBYTECODE=1 python3 scripts/gen_sdk.py --check

# Run determinism, stdlib-only, bearer-TLS, and transport-guard self-tests
PYTHONDONTWRITEBYTECODE=1 python3 scripts/gen_sdk.py --self-test --check
```

`gen_sdk.py` also sets `sys.dont_write_bytecode = True` before importing renderer modules and validates `operationId` and `info.version` parity between `docs/openapi.yaml` and `docs/openapi.json`.

## Python Usage

### Mode `0700` Unix Domain Socket (preferred)

```python
import os
from telltale_client import TelltaleClient

sock = os.path.expanduser("~/.local/state/telltale/telltale.sock")
client = TelltaleClient(uds_path=sock)

print(client.get_healthz())
print(client.list_metrics(namespace="payments"))
client.ingest_metric("payments_queue_depth", 42, metric_type="gauge", labels={"env": "prod"})
```

### Loopback HTTP or HTTPS with `bearer_cred`

```python
from telltale_client import TelltaleClient

# Loopback HTTP permits bearer_cred
local = TelltaleClient(base_url="http://127.0.0.1:9410", bearer_cred=cred)

# Remote hosts require HTTPS
remote = TelltaleClient(base_url="https://telemetry.example.com:9443", bearer_cred=cred)
```

### Streaming Server-Sent Events

```python
for event in client.stream_events(namespace="payments"):
    print(event)
```

## Transport Security Rule

Every generated client fails closed when `bearer_cred` (or `bearerCred` / `BearerCred`) is configured:

- **Allowed:** `https://` URLs, loopback HTTP (`127.0.0.1`, `localhost`, `::1`), and local Unix Domain Socket (`uds_path`) connections.
- **Refused:** cleartext `http://` to any non-loopback host, URLs with embedded userinfo/query/fragment, and CR/LF characters in `bearer_cred`.
- **Transport guard:** validation runs against the actual socket transport fields (`scheme`, `host`, `port`, `uds_path`) at construction time and before every request, so mutating `base_url` cannot bypass the check.
- **Rust TLS note:** Rust `std` does not bundle TLS; `TelltaleClient::new` accepts `https://` URLs with `bearer_cred` and fails closed when opening a raw socket without an external TLS adapter. Use `uds_path` or loopback HTTP directly, or terminate TLS via a local proxy.

## Endpoint Coverage (`openapi.yaml` v0.2.0)

| Method & Path | `operationId` | Python / Rust Method | Go Method |
| --- | --- | --- | --- |
| `GET /` | `getWebUiRoot` | `get_web_ui_root` | `GetWebUiRoot` |
| `GET /healthz` | `getHealthz` | `get_healthz` | `GetHealthz` |
| `GET /metrics` | `getMetricsPrometheus` | `get_metrics_prometheus` | `GetMetricsPrometheus` |
| `GET /ui` | `getWebUiAlias` | `get_web_ui_alias` | `GetWebUiAlias` |
| `GET /v1/status` | `getStatus` | `get_status` | `GetStatus` |
| `GET /v1/metrics` | `listMetrics` | `list_metrics` | `ListMetrics` |
| `GET /v1/query` | `querySeries` | `query_series` | `QuerySeries` |
| `POST /v1/ingest` | `ingestMetric` | `ingest_metric` | `IngestMetric` |
| `GET /v1/subscriptions` | `listSubscriptions` | `list_subscriptions` | `ListSubscriptions` |
| `POST /v1/subscriptions` | `createSubscription` | `create_subscription` | `CreateSubscription` |
| `DELETE /v1/subscriptions/{id}` | `deleteSubscription` | `delete_subscription` | `DeleteSubscription` |
| `GET /v1/alarms` | `listAlarms` | `list_alarms` | `ListAlarms` |
| `POST /v1/alarms` | `createAlarm` | `create_alarm` | `CreateAlarm` |
| `DELETE /v1/alarms/{id}` | `deleteAlarm` | `delete_alarm` | `DeleteAlarm` |
| `GET /v1/alarms/rules` | `listAlarmRules` | `list_alarm_rules` | `ListAlarmRules` |
| `POST /v1/alarms/rules` | `createAlarmRule` | `create_alarm_rule` | `CreateAlarmRule` |
| `DELETE /v1/alarms/rules/{id}` | `deleteAlarmRule` | `delete_alarm_rule` | `DeleteAlarmRule` |
| `GET /v1/snooze` | `listSnoozes` | `list_snoozes` | `ListSnoozes` |
| `POST /v1/snooze` | `createSnooze` | `create_snooze` | `CreateSnooze` |
| `DELETE /v1/snooze/{fingerprint}` | `deleteSnooze` | `delete_snooze` | `DeleteSnooze` |
| `GET /v1/learning` | `getLearningStatus` | `get_learning_status` | `GetLearningStatus` |
| `POST /v1/learning` | `startLearning` | `start_learning` | `StartLearning` |
| `GET /v1/anomalies` | `listAnomalies` | `list_anomalies` | `ListAnomalies` |
| `GET /v1/events` | `streamEvents` | `stream_events` | `StreamEvents` |
