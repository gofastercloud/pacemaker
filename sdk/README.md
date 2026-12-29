# Telltale SDKs

Generated, zero-external-dependency client libraries derived deterministically from [`docs/openapi.yaml`](../docs/openapi.yaml) (and its matching machine-readable companion [`docs/openapi.json`](../docs/openapi.json)).

## Available Targets

| Language | Path | Runtime Dependencies |
| --- | --- | --- |
| Python (>=3.9) | [`sdk/python/telltale_client.py`](python/telltale_client.py) ([`pyproject.toml`](python/pyproject.toml)) | None (standard library only) |

## Regenerating and Verifying

Both the generator driver ([`scripts/gen_sdk.py`](../scripts/gen_sdk.py)) and the Python renderer ([`scripts/sdk_render_python.py`](../scripts/sdk_render_python.py)) use the Python standard library only and emit deterministic, byte-identical output.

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

`TelltaleClient` fails closed when `bearer_cred` is configured:

- **Allowed:** `https://` URLs, loopback HTTP (`127.0.0.1`, `localhost`, `::1`), and local Unix Domain Socket (`uds_path`) connections.
- **Refused (`ValueError`):** cleartext `http://` to any non-loopback host, URLs with embedded userinfo/query/fragment, and CR/LF characters in `bearer_cred`.
- **Transport guard:** validation runs against the actual socket transport fields (`_scheme`, `_host`, `_port`, `uds_path`) at construction time and before every request, so mutating `client.base_url` (or `_scheme` / `_host` / `uds_path`) cannot bypass the check.

## Endpoint Coverage (`openapi.yaml` v0.2.0)

| Method & Path | `operationId` | Python Method |
| --- | --- | --- |
| `GET /` | `getWebUiRoot` | `get_web_ui_root()` |
| `GET /healthz` | `getHealthz` | `get_healthz()` |
| `GET /metrics` | `getMetricsPrometheus` | `get_metrics_prometheus(namespace=None)` |
| `GET /ui` | `getWebUiAlias` | `get_web_ui_alias()` |
| `GET /v1/status` | `getStatus` | `get_status()` |
| `GET /v1/metrics` | `listMetrics` | `list_metrics(namespace=None)` |
| `GET /v1/query` | `querySeries` | `query_series(name, n=60, labels=None)` |
| `POST /v1/ingest` | `ingestMetric` | `ingest_metric(name, value, metric_type="gauge", ts=0, labels=None)` |
| `GET /v1/subscriptions` | `listSubscriptions` | `list_subscriptions()` |
| `POST /v1/subscriptions` | `createSubscription` | `create_subscription(name, labels=None)` |
| `DELETE /v1/subscriptions/{id}` | `deleteSubscription` | `delete_subscription(item_id)` |
| `GET /v1/alarms` | `listAlarms` | `list_alarms()` |
| `POST /v1/alarms` | `createAlarm` | `create_alarm(name, op, threshold, labels=None)` |
| `DELETE /v1/alarms/{id}` | `deleteAlarm` | `delete_alarm(item_id)` |
| `GET /v1/alarms/rules` | `listAlarmRules` | `list_alarm_rules()` |
| `POST /v1/alarms/rules` | `createAlarmRule` | `create_alarm_rule(name, c0, combine="and", for_s=0, conditions=None, labels=None)` |
| `DELETE /v1/alarms/rules/{id}` | `deleteAlarmRule` | `delete_alarm_rule(item_id)` |
| `GET /v1/snooze` | `listSnoozes` | `list_snoozes()` |
| `POST /v1/snooze` | `createSnooze` | `create_snooze(ttl_s, fingerprint=None, rule_id=None, now=None)` |
| `DELETE /v1/snooze/{fingerprint}` | `deleteSnooze` | `delete_snooze(fingerprint)` |
| `GET /v1/learning` | `getLearningStatus` | `get_learning_status()` |
| `POST /v1/learning` | `startLearning` | `start_learning(secs)` |
| `GET /v1/anomalies` | `listAnomalies` | `list_anomalies()` |
| `GET /v1/events` | `streamEvents` | `stream_events(namespace=None)` |
