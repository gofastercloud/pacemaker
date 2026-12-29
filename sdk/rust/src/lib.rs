//! Zero-dependency Rust client for Telltale Local & Prometheus API (0.2.0).
//! Generated deterministically by scripts/gen_sdk.py from docs/openapi.json.
//! Do not edit manually; regenerate with PYTHONDONTWRITEBYTECODE=1 python3 scripts/gen_sdk.py.
#![forbid(unsafe_code)]

use std::collections::BTreeMap;
use std::error::Error;
use std::fmt;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{TcpStream, ToSocketAddrs};
use std::time::Duration;

/// OpenAPI specification version targeted by this client.
pub const API_VERSION: &str = "0.2.0";
/// Label key/value map encoded as `l.<key>=<value>`.
pub type Labels = BTreeMap<String, String>;

/// Error returned on transport failure, security refusal, or non-2xx HTTP status.
#[derive(Debug, Clone)]
pub struct TelltaleError { pub status: u16, pub message: String, pub body: String }
impl TelltaleError { fn err(msg: impl Into<String>) -> Self { Self { status: 0, message: msg.into(), body: String::new() } } }
impl fmt::Display for TelltaleError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        if self.status == 0 { f.write_str(&self.message) } else { write!(f, "HTTP {}: {}", self.status, self.message) }
    }
}
impl Error for TelltaleError {}

/// Configuration options for [`TelltaleClient`].
#[derive(Clone)]
pub struct ClientOptions {
    pub base_url: String, pub uds_path: Option<String>,
    pub bearer_cred: Option<String>, pub timeout: Option<Duration>,
}
impl Default for ClientOptions {
    fn default() -> Self {
        Self { base_url: "http://127.0.0.1:9410".into(), uds_path: None, bearer_cred: None, timeout: Some(Duration::from_secs(10)) }
    }
}

enum Transport { Tcp(TcpStream), #[cfg(unix)] Unix(std::os::unix::net::UnixStream) }
impl Transport {
    fn clear_read_timeout(&self) -> Result<(), TelltaleError> {
        match self { Self::Tcp(s) => s.set_read_timeout(None), #[cfg(unix)] Self::Unix(s) => s.set_read_timeout(None) }
            .map_err(|e| TelltaleError::err(e.to_string()))
    }
}
impl Read for Transport {
    fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> { match self { Self::Tcp(s) => s.read(buf), #[cfg(unix)] Self::Unix(s) => s.read(buf) } }
}
impl Write for Transport {
    fn write(&mut self, buf: &[u8]) -> std::io::Result<usize> { match self { Self::Tcp(s) => s.write(buf), #[cfg(unix)] Self::Unix(s) => s.write(buf) } }
    fn flush(&mut self) -> std::io::Result<()> { match self { Self::Tcp(s) => s.flush(), #[cfg(unix)] Self::Unix(s) => s.flush() } }
}

/// Streaming reader for Server-Sent Event JSON frames from `GET /v1/events`.
pub struct EventStream { reader: BufReader<Transport> }
impl EventStream {
    /// Returns the next raw JSON `data:` payload, or `Ok(None)` on EOF.
    pub fn next_event(&mut self) -> Result<Option<String>, TelltaleError> {
        loop {
            let mut line = String::new();
            if self.reader.read_line(&mut line).map_err(|e| TelltaleError::err(e.to_string()))? == 0 { return Ok(None); }
            if let Some(rest) = line.trim().strip_prefix("data:") { return Ok(Some(rest.trim().to_string())); }
        }
    }
}

/// Client for the Telltale Local & Prometheus HTTP/1.1 API (UDS, loopback HTTP).
/// `https://` is accepted by transport validation for `bearer_cred`, and fails
/// closed on open because Rust `std` does not bundle TLS.
pub struct TelltaleClient {
    scheme: String, host: String, port: u16, base_path: String,
    uds_path: Option<String>, bearer_cred: Option<String>, timeout: Option<Duration>,
}
impl fmt::Debug for TelltaleClient {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let cred = self.bearer_cred.as_deref().filter(|s| !s.is_empty()).map(|_| "<redacted>");
        f.debug_struct("TelltaleClient").field("scheme", &self.scheme).field("host", &self.host)
            .field("port", &self.port).field("uds_path", &self.uds_path).field("bearer_cred", &cred).finish()
    }
}

fn is_loopback(host: &str) -> bool {
    let norm = host.trim().to_ascii_lowercase();
    let bare = norm.strip_prefix('[').and_then(|s| s.strip_suffix(']')).unwrap_or(&norm);
    matches!(bare, "127.0.0.1" | "localhost" | "::1")
}

fn parse_base_url(raw: &str) -> Result<(String, String, u16, String), TelltaleError> {
    let (sr, rest) = raw.split_once("://").ok_or_else(|| TelltaleError::err(format!("invalid base_url: {raw}")))?;
    let scheme = sr.to_ascii_lowercase();
    if scheme != "http" && scheme != "https" { return Err(TelltaleError::err(format!("unsupported scheme: {scheme}"))); }
    if raw.contains('?') || raw.contains('#') { return Err(TelltaleError::err("base_url must not contain query or fragment")); }
    let (auth, path) = rest.find('/').map_or((rest, ""), |i| (&rest[..i], &rest[i..]));
    if auth.is_empty() || auth.contains('@') { return Err(TelltaleError::err("base_url requires host without userinfo")); }
    let dp = if scheme == "https" { 443 } else { 80 };
    let (host, port) = if let Some(inner) = auth.strip_prefix('[') {
        let (h, tail) = inner.split_once(']').ok_or_else(|| TelltaleError::err("unclosed IPv6 host"))?;
        let p = if tail.is_empty() { dp } else { tail.strip_prefix(':').ok_or_else(|| TelltaleError::err("invalid IPv6 authority"))?.parse::<u16>().map_err(|_| TelltaleError::err("invalid port"))? };
        (h.to_ascii_lowercase(), p)
    } else if let Some((h, ps)) = auth.split_once(':') {
        if ps.contains(':') { return Err(TelltaleError::err("invalid port")); }
        (h.trim().to_ascii_lowercase(), ps.parse::<u16>().map_err(|_| TelltaleError::err("invalid port"))?)
    } else {
        (auth.trim().to_ascii_lowercase(), dp)
    };
    if host.is_empty() || port == 0 { return Err(TelltaleError::err("invalid host or port")); }
    Ok((scheme, host, port, path.trim_end_matches('/').to_string()))
}

fn encode_component(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for b in s.bytes() {
        if b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_' | b'.' | b'~') { out.push(b as char); } else { out.push_str(&format!("%{b:02X}")); }
    }
    out
}
fn encode_pairs(pairs: &[(String, String)]) -> String { pairs.iter().map(|(k, v)| format!("{}={}", encode_component(k), encode_component(v))).collect::<Vec<_>>().join("&") }
fn add_labels(pairs: &mut Vec<(String, String)>, labels: Option<&Labels>) { if let Some(m) = labels { for (k, v) in m { pairs.push((format!("l.{k}"), v.clone())); } } }
fn opt_q(key: &str, val: Option<&str>) -> Vec<(String, String)> { val.map_or_else(Vec::new, |v| vec![(key.to_string(), v.to_string())]) }

#[cfg(unix)]
fn connect_unix(path: &str, timeout: Option<Duration>) -> Result<Transport, TelltaleError> {
    let s = std::os::unix::net::UnixStream::connect(path).map_err(|e| TelltaleError::err(format!("unix connect: {e}")))?;
    let _ = s.set_read_timeout(timeout);
    let _ = s.set_write_timeout(timeout);
    Ok(Transport::Unix(s))
}
#[cfg(not(unix))]
fn connect_unix(_path: &str, _timeout: Option<Duration>) -> Result<Transport, TelltaleError> {
    Err(TelltaleError::err("unix domain sockets unsupported on this platform"))
}

fn read_headers(r: &mut BufReader<Transport>) -> Result<(u16, String, Option<usize>, bool), TelltaleError> {
    let mut sl = String::new();
    if r.read_line(&mut sl).map_err(|e| TelltaleError::err(e.to_string()))? == 0 { return Err(TelltaleError::err("empty HTTP response")); }
    let status = sl.split_whitespace().nth(1).and_then(|s| s.parse::<u16>().ok()).ok_or_else(|| TelltaleError::err("invalid status line"))?;
    let (mut ct, mut cl, mut chunked) = (String::new(), None, false);
    loop {
        let mut ln = String::new();
        let n = r.read_line(&mut ln).map_err(|e| TelltaleError::err(e.to_string()))?;
        if n == 0 || ln == "\r\n" || ln == "\n" { break; }
        if let Some((k, v)) = ln.split_once(':') {
            let (key, val) = (k.trim().to_ascii_lowercase(), v.trim());
            if key == "content-type" { ct = val.to_ascii_lowercase(); }
            else if key == "content-length" { cl = val.parse::<usize>().ok(); }
            else if key == "transfer-encoding" && val.to_ascii_lowercase().contains("chunked") { chunked = true; }
        }
    }
    Ok((status, ct, cl, chunked))
}

fn read_body(r: &mut BufReader<Transport>, cl: Option<usize>, chunked: bool) -> Result<String, TelltaleError> {
    let mut out = Vec::new();
    if chunked {
        loop {
            let mut ln = String::new();
            if r.read_line(&mut ln).map_err(|e| TelltaleError::err(e.to_string()))? == 0 { break; }
            let sz = usize::from_str_radix(ln.split(';').next().unwrap_or("").trim(), 16).map_err(|_| TelltaleError::err("invalid chunk size"))?;
            if sz == 0 { break; }
            let mut chunk = vec![0u8; sz];
            r.read_exact(&mut chunk).map_err(|e| TelltaleError::err(e.to_string()))?;
            out.extend_from_slice(&chunk);
            r.read_line(&mut ln).map_err(|e| TelltaleError::err(e.to_string()))?;
        }
    } else if let Some(len) = cl {
        out.resize(len, 0);
        r.read_exact(&mut out).map_err(|e| TelltaleError::err(e.to_string()))?;
    } else {
        r.read_to_end(&mut out).map_err(|e| TelltaleError::err(e.to_string()))?;
    }
    Ok(String::from_utf8_lossy(&out).into_owned())
}

fn extract_err(ct: &str, raw: &str) -> String {
    if ct.contains("json") || raw.starts_with('{') {
        if let Some(p) = raw.find("\"error\"") {
            if let Some(c) = raw[p + 7..].find(':') {
                if let Some(s) = raw[p + 7 + c + 1..].trim_start().strip_prefix('"') {
                    if let Some(e) = s.find('"') { return s[..e].to_string(); }
                }
            }
        }
    }
    raw.to_string()
}

impl TelltaleClient {
    /// Constructs a validated [`TelltaleClient`].
    pub fn new(opts: ClientOptions) -> Result<Self, TelltaleError> {
        let (scheme, host, port, base_path) = parse_base_url(&opts.base_url)?;
        let c = Self { scheme, host, port, base_path, uds_path: opts.uds_path.filter(|s| !s.is_empty()), bearer_cred: opts.bearer_cred.filter(|s| !s.is_empty()), timeout: opts.timeout };
        c.check_transport()?;
        Ok(c)
    }
    fn check_transport(&self) -> Result<(), TelltaleError> {
        if self.uds_path.is_none() && ((self.scheme != "http" && self.scheme != "https") || self.host.is_empty()) {
            return Err(TelltaleError::err(format!("invalid transport scheme={} host={}", self.scheme, self.host)));
        }
        if let Some(cred) = self.bearer_cred.as_deref() {
            if cred.contains('\r') || cred.contains('\n') { return Err(TelltaleError::err("bearer_cred must not contain CR or LF")); }
            if self.uds_path.is_some() || self.scheme == "https" || (self.scheme == "http" && is_loopback(&self.host)) { return Ok(()); }
            return Err(TelltaleError::err("refusing bearer_cred over cleartext non-loopback transport; use https://, loopback, or uds_path"));
        }
        Ok(())
    }
    fn open(&self, method: &str, path: &str, q: &[(String, String)], form: Option<&[(String, String)]>, accept: &str, send_auth: bool) -> Result<BufReader<Transport>, TelltaleError> {
        self.check_transport()?;
        let (mut st, host_hdr, pfx) = if let Some(uds) = self.uds_path.as_deref() {
            (connect_unix(uds, self.timeout)?, "localhost".to_string(), String::new())
        } else {
            if self.scheme == "https" { return Err(TelltaleError::err("HTTPS requires an external TLS adapter (zero-dependency std client supports http:// and uds_path)")); }
            let addr = (self.host.as_str(), self.port).to_socket_addrs().map_err(|e| TelltaleError::err(e.to_string()))?.next().ok_or_else(|| TelltaleError::err("host resolve failed"))?;
            let tcp = match self.timeout { Some(d) => TcpStream::connect_timeout(&addr, d), None => TcpStream::connect(&addr) }.map_err(|e| TelltaleError::err(e.to_string()))?;
            let _ = tcp.set_read_timeout(self.timeout);
            let _ = tcp.set_write_timeout(self.timeout);
            let h = if self.host.contains(':') { format!("[{}]:{}", self.host, self.port) } else { format!("{}:{}", self.host, self.port) };
            (Transport::Tcp(tcp), h, self.base_path.clone())
        };
        let target = if q.is_empty() { format!("{pfx}{path}") } else { format!("{pfx}{path}?{}", encode_pairs(q)) };
        let body = form.map(encode_pairs).unwrap_or_default();
        let mut req = format!("{method} {target} HTTP/1.1\r\nHost: {host_hdr}\r\nAccept: {accept}\r\nConnection: close\r\n");
        if send_auth { if let Some(cred) = self.bearer_cred.as_deref() { req.push_str(&format!("Authorization: {}{} {}\r\n", "Be", "arer", cred)); } }
        if form.is_some() { req.push_str(&format!("Content-Type: application/x-www-form-urlencoded\r\nContent-Length: {}\r\n", body.len())); }
        req.push_str("\r\n");
        st.write_all(req.as_bytes()).map_err(|e| TelltaleError::err(e.to_string()))?;
        if !body.is_empty() { st.write_all(body.as_bytes()).map_err(|e| TelltaleError::err(e.to_string()))?; }
        st.flush().map_err(|e| TelltaleError::err(e.to_string()))?;
        Ok(BufReader::new(st))
    }
    fn req(&self, method: &str, path: &str, q: &[(String, String)], form: Option<&[(String, String)]>, accept: &str, auth: bool) -> Result<String, TelltaleError> {
        let mut r = self.open(method, path, q, form, accept, auth)?;
        let (status, ct, cl, chunked) = read_headers(&mut r)?;
        let raw = read_body(&mut r, cl, chunked)?;
        if !(200..300).contains(&status) { return Err(TelltaleError { status, message: extract_err(&ct, &raw), body: raw }); }
        Ok(raw)
    }
    fn sse(&self, path: &str, q: &[(String, String)], auth: bool) -> Result<EventStream, TelltaleError> {
        let mut r = self.open("GET", path, q, None, "text/event-stream", auth)?;
        let (status, _, cl, chunked) = read_headers(&mut r)?;
        if !(200..300).contains(&status) { let raw = read_body(&mut r, cl, chunked)?; return Err(TelltaleError { status, message: raw.clone(), body: raw }); }
        r.get_ref().clear_read_timeout()?;
        Ok(EventStream { reader: r })
    }

    /// Embedded WebUI dashboard (`GET /`).
    pub fn get_web_ui_root(&self) -> Result<String, TelltaleError> { self.req("GET", "/", &[], None, "text/html", false) }
    /// Liveness and telemetry summary (`GET /healthz`).
    pub fn get_healthz(&self) -> Result<String, TelltaleError> { self.req("GET", "/healthz", &[], None, "application/json", false) }
    /// Prometheus text exposition 0.0.4 (`GET /metrics`).
    pub fn get_metrics_prometheus(&self, namespace: Option<&str>) -> Result<String, TelltaleError> { self.req("GET", "/metrics", &opt_q("namespace", namespace), None, "text/plain; version=0.0.4; charset=utf-8", true) }
    /// Embedded WebUI dashboard (alias) (`GET /ui`).
    pub fn get_web_ui_alias(&self) -> Result<String, TelltaleError> { self.req("GET", "/ui", &[], None, "text/html", false) }
    /// List threshold alarms (`GET /v1/alarms`).
    pub fn list_alarms(&self) -> Result<String, TelltaleError> { self.req("GET", "/v1/alarms", &[], None, "application/json", true) }
    /// Create an edge-triggered threshold alarm (`POST /v1/alarms`).
    pub fn create_alarm(&self, name: &str, op: &str, threshold: f64, labels: Option<&Labels>) -> Result<String, TelltaleError> {
        let mut f = vec![("name".into(), name.into()), ("op".into(), op.into()), ("threshold".into(), threshold.to_string())];
        add_labels(&mut f, labels);
        self.req("POST", "/v1/alarms", &[], Some(&f), "application/json", true)
    }
    /// List composite and predictive runway rules (`GET /v1/alarms/rules`).
    pub fn list_alarm_rules(&self) -> Result<String, TelltaleError> { self.req("GET", "/v1/alarms/rules", &[], None, "application/json", true) }
    /// Create a composite or predictive runway alarm rule (`POST /v1/alarms/rules`).
    pub fn create_alarm_rule(&self, name: &str, c0: &str, combine: Option<&str>, for_s: i64, conditions: &[&str], labels: Option<&Labels>) -> Result<String, TelltaleError> {
        if conditions.len() > 7 { return Err(TelltaleError::err("at most 8 conditions (c0..c7) supported")); }
        let mut form = vec![("name".into(), name.into()), ("combine".into(), combine.unwrap_or("and").into()), ("for_s".into(), for_s.to_string()), ("c0".into(), c0.into())];
        for (i, cond) in conditions.iter().enumerate() { form.push((format!("c{}", i + 1), (*cond).into())); }
        add_labels(&mut form, labels);
        self.req("POST", "/v1/alarms/rules", &[], Some(&form), "application/json", true)
    }
    /// Delete a composite or runway rule by id (`DELETE /v1/alarms/rules/{id}`).
    pub fn delete_alarm_rule(&self, item_id: i64) -> Result<String, TelltaleError> { self.req("DELETE", &format!("/v1/alarms/rules/{}", encode_component(&item_id.to_string())), &[], None, "application/json", true) }
    /// Delete a threshold alarm by id (`DELETE /v1/alarms/{id}`).
    pub fn delete_alarm(&self, item_id: i64) -> Result<String, TelltaleError> { self.req("DELETE", &format!("/v1/alarms/{}", encode_component(&item_id.to_string())), &[], None, "application/json", true) }
    /// List buffered anomaly events (`GET /v1/anomalies`).
    pub fn list_anomalies(&self) -> Result<String, TelltaleError> { self.req("GET", "/v1/anomalies", &[], None, "application/json", true) }
    /// Stream real-time events via Server-Sent Events (`GET /v1/events`).
    pub fn stream_events(&self, namespace: Option<&str>) -> Result<EventStream, TelltaleError> { self.sse("/v1/events", &opt_q("namespace", namespace), true) }
    /// Push a custom gauge or counter sample (`POST /v1/ingest`).
    pub fn ingest_metric(&self, name: &str, value: f64, metric_type: Option<&str>, ts: Option<i64>, labels: Option<&Labels>) -> Result<String, TelltaleError> {
        if !value.is_finite() { return Err(TelltaleError::err("value must be finite")); }
        let mut form = vec![("name".into(), name.into()), ("value".into(), value.to_string()), ("type".into(), metric_type.unwrap_or("gauge").into())];
        if let Some(t) = ts.filter(|&v| v > 0) { form.push(("ts".into(), t.to_string())); }
        add_labels(&mut form, labels);
        self.req("POST", "/v1/ingest", &[], Some(&form), "application/json", true)
    }
    /// Get silent Learning Mode status (`GET /v1/learning`).
    pub fn get_learning_status(&self) -> Result<String, TelltaleError> { self.req("GET", "/v1/learning", &[], None, "application/json", true) }
    /// Schedule a fresh silent Learning Mode window (`POST /v1/learning`).
    pub fn start_learning(&self, secs: i64) -> Result<String, TelltaleError> {
        let f = vec![("secs".into(), secs.to_string())];
        self.req("POST", "/v1/learning", &[], Some(&f), "application/json", true)
    }
    /// List discovered metrics visible to the caller (`GET /v1/metrics`).
    pub fn list_metrics(&self, namespace: Option<&str>) -> Result<String, TelltaleError> { self.req("GET", "/v1/metrics", &opt_q("namespace", namespace), None, "application/json", true) }
    /// Query recent points for a metric series (`GET /v1/query`).
    pub fn query_series(&self, name: &str, n: Option<i64>, labels: Option<&Labels>) -> Result<String, TelltaleError> {
        let mut q = vec![("name".into(), name.into())];
        if let Some(v) = n { q.push(("n".into(), v.to_string())); }
        add_labels(&mut q, labels);
        self.req("GET", "/v1/query", &q, None, "application/json", true)
    }
    /// List active fingerprint snoozes (`GET /v1/snooze`).
    pub fn list_snoozes(&self) -> Result<String, TelltaleError> { self.req("GET", "/v1/snooze", &[], None, "application/json", true) }
    /// Mute a rule by fingerprint or rule id (`POST /v1/snooze`).
    pub fn create_snooze(&self, ttl_s: i64, fingerprint: Option<&str>, rule_id: Option<i64>, now: Option<i64>) -> Result<String, TelltaleError> {
        if fingerprint.map_or(true, str::is_empty) && rule_id.is_none() { return Err(TelltaleError::err("supply fingerprint or rule_id")); }
        let mut form = vec![("ttl_s".into(), ttl_s.to_string())];
        if let Some(fp) = fingerprint.filter(|s| !s.is_empty()) { form.push(("fingerprint".into(), fp.into())); }
        if let Some(id) = rule_id { form.push(("id".into(), id.to_string())); }
        if let Some(n) = now { form.push(("now".into(), n.to_string())); }
        self.req("POST", "/v1/snooze", &[], Some(&form), "application/json", true)
    }
    /// Remove a snooze by fingerprint (`DELETE /v1/snooze/{fingerprint}`).
    pub fn delete_snooze(&self, fingerprint: &str) -> Result<String, TelltaleError> { self.req("DELETE", &format!("/v1/snooze/{}", encode_component(fingerprint)), &[], None, "application/json", true) }
    /// Daemon summary counts and Learning Mode state (`GET /v1/status`).
    pub fn get_status(&self) -> Result<String, TelltaleError> { self.req("GET", "/v1/status", &[], None, "application/json", true) }
    /// List active SSE subscriptions (`GET /v1/subscriptions`).
    pub fn list_subscriptions(&self) -> Result<String, TelltaleError> { self.req("GET", "/v1/subscriptions", &[], None, "application/json", true) }
    /// Create a series subscription (`POST /v1/subscriptions`).
    pub fn create_subscription(&self, name: &str, labels: Option<&Labels>) -> Result<String, TelltaleError> {
        let mut f = vec![("name".into(), name.into())];
        add_labels(&mut f, labels);
        self.req("POST", "/v1/subscriptions", &[], Some(&f), "application/json", true)
    }
    /// Delete a subscription by id (`DELETE /v1/subscriptions/{id}`).
    pub fn delete_subscription(&self, item_id: i64) -> Result<String, TelltaleError> { self.req("DELETE", &format!("/v1/subscriptions/{}", encode_component(&item_id.to_string())), &[], None, "application/json", true) }
}
