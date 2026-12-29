# SDR-001: Fail-Closed UDS UID Authentication and `0700`/`0600` Atomic State

- **Status:** Partially Implemented (`0700`/`0600` `AtomicFile` **Implemented** in `d7c87ff`; fail-closed `current_uid()`, explicit symlink socket check, `daemon_call` peer-UID check, and bounded `state_read_text` **Proposed**)
- **Date:** 2026-12-29
- **Related:** [`SECURITY.md`](../../SECURITY.md) (`SEC-01`, `SEC-03`), [`docs/THREAT_MODEL.md`](../THREAT_MODEL.md) (`T-01`, `T-02`, `T-04`, `T-07`), [`docs/REQUIREMENTS.md`](../REQUIREMENTS.md) (`SR-01`, `SR-02`)

## Context

`pacemakerd` exposes its control plane over a Unix domain socket (`PACEMAKER_API_UDS`) and persists runtime state (`runtime.state`, `learning.state`) inside `state_dir`.

**Already implemented (`d7c87ff`):**
- `check_state_dir` (`src/config.blood`) rejects symlinks (`st.kind == .Symlink`), non-directories, and any permission bits other than exact `0700` (`(st.mode & 511u16) != 448u16`). Missing directories are created with mode `0700` (`448u32`).
- `state_write_atomic` (`src/config.blood`) writes both `runtime.state` and `learning.state` via `std.sys.AtomicFile.create(path, 384u32)` (`0600`), invokes `f.abort()` on write error, and commits durably via `commit_durable(std.os.SyncMode.Ordered)`.
- `state_read_text` verifies the state directory and ensures the target file is a regular non-symlink file.
- `notify_uds_line_with_uid` / `notify_uds_line` (`src/probe.blood`) reject symlinks and non-sockets, verify `peer.uid()`, and fail closed when self-UID resolution fails.
- `ApiServer.start` (`src/api_http.blood`) uses `Unix.listen_with_mode(p, 16, 448u32)` (`0700`), and `accept_some` closes connections on `Unix.peer` error or UID mismatch.

**Open gaps (Carbon review findings):**
1. **Fail-open `current_uid()` (`src/api_http.blood` lines 204–217):** If `std.sys.Unix.pair()` or `std.sys.Unix.peer(a)` fails, `current_uid()` returns `0u32` (root). In `main.blood`, that value is passed directly to `api.pump(mut state, my_uid)` — risking a fail-open match against UID `0` instead of aborting daemon startup.
2. **Symlink handling on `ApiServer.start` (`src/api_http.blood`):** Rejects `s.kind != .Other`, which blocks symlinks indirectly, but should explicitly check `s.kind == .Symlink` with a clear refusal reason so symlink attacks are logged distinctly from stale files. Also consider checking the socket's parent directory is not world-writable or a symlink when appropriate.
3. **Unverified client-side UDS peer (`src/mcp_client.blood`):** `daemon_call` connects directly via `std.sys.Unix.connect(uds)` without checking `lstat` (non-symlink, socket) or verifying the server's `peer.uid()` matches the caller's UID. A rogue listener placed at the configured socket path could spoof API responses to `pacemaker mcp` or CLI verbs.
4. **Unbounded state read (`src/config.blood`):** `state_read_text` calls `std.sys.Fs.read_text(path)` without a byte cap.

## Decision

1. **Fail-closed `current_uid()` (Proposed):**
   - Change `current_uid()` in `src/api_http.blood` to return `u32 fails { PacemakerError }` (matching the fail-closed pattern in `src/probe.blood` `notify_uds_line`).
   - Never fall back to `0u32`. If `current_uid()` fails during `pacemaker --watch` startup with UDS enabled, log the error and exit non-zero before calling `api.pump`.
   - Prefer reusing a single shared `self_uid() -> u32 needs { std.sys.Unix, std.sys.Fs } fails { PacemakerError }` helper across `api_http.blood`, `probe.blood`, and `mcp_client.blood`.
2. **Hardened UDS server & client checks (Proposed):**
   - In `ApiServer.start`: explicitly reject `s.kind == .Symlink` before checking `s.kind != .Other`. Note the TOCTOU window between `lstat`/`remove` and `listen_with_mode` is minimised by placing the socket in a user-owned `0700` directory.
   - In `daemon_call` (`src/mcp_client.blood`): call `lstat` (reject `.Symlink` and non-socket), connect, verify `peer.uid() == self_uid()`, and close immediately on error or mismatch (fail closed).
3. **Codify `0700`/`0600` `AtomicFile` contract & cap reads (Implemented + Proposed enhancement):**
   - Retain `check_state_dir` (`0700`, non-symlink), `AtomicFile.create(path, 384u32)` (`0600`), `abort()` on error, and `commit_durable(SyncMode.Ordered)` for all persisted state (`runtime.state`, `learning.state`).
   - Replace unbounded `std.sys.Fs.read_text(path)` in `state_read_text` with `read_text_bounded(path, STATE_MAX_BYTES)` (e.g. `1_048_576u64` / 1 MiB) and fail cleanly if the file reaches or exceeds the cap.
4. **Explicit persistence scope:**
   - `runtime.state` (`pacemaker-runtime-v1`) persists runtime `Alarm`, `Subscription`, and `AdvRule` entries across restarts. Snoozes and buffered anomalies remain intentionally ephemeral in v0.1.0.

## Security Properties

- **No root fallback:** Self-UID resolution errors halt UDS startup and fail client calls instead of comparing against UID `0`.
- **Mutual UID trust on UDS:** Both server (`accept_some`) and client (`daemon_call`, `notify_uds_line`) verify peer UID matches the current effective UID.
- **No symlink traversal or partial state corruption:** Neither state directory, state files, nor UDS endpoints follow symlinks, and atomic rename ensures crashes never leave half-written `runtime.state` or `learning.state`.

## Verification Plan

- Deterministic unit test for `self_uid()` failure path proving startup/connection fails closed (never returns `0u32`).
- Unit test verifying `daemon_call` rejects a symlink path and a mismatched `peer.uid()`.
- Unit test verifying `state_write_atomic` creates `0700` dir and `0600` file, rejects symlink dir/file and `0755` dir, and `state_read_text` rejects oversized files.
- Zero wall-clock sleeps; verify via `blood check && blood test && bandage audit`.
