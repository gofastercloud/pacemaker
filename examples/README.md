# pacemaker client examples

Each example is under 20 lines. The API speaks plain HTTP/1.1 over a UID-scoped
UDS or `127.0.0.1:<port>`. Schema: [`docs/api-schema.json`](../docs/api-schema.json).
Replace `SOCK` / `PORT` with your daemon's values. Labels are passed as `l.<key>=<value>`.

## Python (stdlib, UDS)

```python
import http.client, json, socket

class UDS(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("pacemaker")
        self.path = path
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(self.path)

c = UDS("SOCK")
c.request("GET", "/v1/query?name=cpu&l.core=0&n=5")
body = json.loads(c.getresponse().read())
for ts, value in body["points"]:
    print(ts, value)
```

## TypeScript (Node 18+, loopback HTTP)

```ts
const base = "http://127.0.0.1:PORT";
const q = await fetch(`${base}/v1/query?name=cpu&l.core=0&n=5`);
console.log((await q.json()).points);

const a = await fetch(`${base}/v1/alarms`, {
  method: "POST",
  body: "name=cpu&op=gt&threshold=0.9&l.core=0",
});
console.log(await a.json()); // {"id":1}

const ev = await fetch(`${base}/v1/events`); // SSE
for await (const chunk of ev.body!) console.log(Buffer.from(chunk).toString());
```

## Go (stdlib, UDS)

```go
package main

import (
	"context"; "fmt"; "io"; "net"; "net/http"
)

func main() {
	c := &http.Client{Transport: &http.Transport{
		DialContext: func(ctx context.Context, _, _ string) (net.Conn, error) {
			return (&net.Dialer{}).DialContext(ctx, "unix", "SOCK")
		}}}
	r, err := c.Get("http://pacemaker/v1/metrics")
	if err != nil { panic(err) }
	b, _ := io.ReadAll(r.Body)
	fmt.Println(r.StatusCode, string(b))
}
```

## Blood

`pacemaker.client` (`src/client.blood`) is transport-agnostic: build a request
(`client_query`, `client_subscribe`, `client_alarm`, ...), send
`ClientRequest.to_http(req)` on your socket, then decode with `parse_response`,
`parse_points` and `parse_sse_events`.
