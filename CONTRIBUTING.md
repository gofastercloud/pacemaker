# Contributing to Telltale

Thank you for contributing to **Telltale** (`gofastercloud/telltale`, MIT Licence). Please keep the project 100% general-purpose, fast, small, and free of external orchestrator coupling.

## Prerequisites

- **Blood toolchain:** `0.0.28` (pinned in [`package.blood`](package.blood))
- **Bandage linter:** `bandage` for mechanical governance rules defined in [`bandage.toml`](bandage.toml)
- **Python 3.9+:** standard library only, used by the deterministic SDK generator ([`scripts/gen_sdk.py`](scripts/gen_sdk.py))

## Zero Third-Party Dependencies Policy

Telltale ships with **zero external third-party dependencies**:

- Production Blood dependencies declared in [`package.blood`](package.blood) are restricted to first-party Blood packages (`mcp`, `mcp.stdio`, `toml`, and transitive `jsonrpc`), all BLAKE3-pinned in [`package.lock`](package.lock).
- Owner-approved read-only OS probe FFI symbols in [`package.blood`](package.blood) are strictly limited to `statvfs`, `sysctlbyname`, `mach_host_self`, `host_statistics64`, and `getloadavg`. Do not introduce new FFI symbols or capabilities without explicit maintainer review and an updated SDR.
- Generated client SDKs under [`sdk/`](sdk/) and generator scripts under [`scripts/`](scripts/) must remain standard-library-only with zero external runtime or build packages.

## Quality Gates

Run all checks locally before opening a pull request:

```sh
# 1. Type-check and effect-check the Blood package
blood check

# 2. Run the full deterministic unit and integration test suite
blood test

# 3. Enforce mechanical governance rules (bandage.toml)
bandage audit

# 4. Verify generated SDKs match docs/openapi.yaml and docs/openapi.json
PYTHONDONTWRITEBYTECODE=1 python3 scripts/gen_sdk.py --self-test --check
```

### Enable the Pre-Push Hook

The repository includes a tracked pre-push hook at [`.githooks/pre-push`](.githooks/pre-push) that runs `blood test` and `blood check`:

```sh
git config core.hooksPath .githooks
```

### `bandage.toml` Rules

- **Errors (blocking):** `unused-variant`, `duplicate-function`, `new-access`
- **Warnings:** `untested-change`, `unused-file`, `unused-function`, `unused-type`, `unused-const`, `test-only-definition`
- **Maximum cognitive complexity:** `30`

## OpenAPI-First SDK Workflow

When changing any HTTP route, query parameter, header, schema, or error code:

1. Update [`docs/openapi.yaml`](docs/openapi.yaml) and [`docs/openapi.json`](docs/openapi.json) in lockstep (verified for `info.version` and `operationId` parity).
2. Update [`docs/API.md`](docs/API.md) if user-facing behaviour changes.
3. Regenerate all four language SDKs cleanly without leaving `__pycache__` behind:
   ```sh
   PYTHONDONTWRITEBYTECODE=1 python3 scripts/gen_sdk.py
   PYTHONDONTWRITEBYTECODE=1 python3 scripts/gen_sdk.py --self-test --check
   ```
4. Commit the updated spec, renderer (if changed), and regenerated SDK files together.

## Benchmarks

If your change touches hot paths (`ring`, `stats`, `registry`, `ingest`, `api_http`, `probe*`, or `metrics_http`), build a release binary outside the worktree and run `telltale bench --iters 512`:

```sh
blood build --release -o /tmp/telltale-bench
/tmp/telltale-bench bench --iters 512
rm -f /tmp/telltale-bench
```

Keep in-process microbenchmarks strictly separate from live `0700` UDS and host-probe scrape measurements. See [`benchmarks/README.md`](benchmarks/README.md).

## Coding & Documentation Conventions

- **File size limits:** keep production modules `<=600` non-blank LOC and test files `<=800` non-blank LOC with zero `pub` items. Split cleanly by responsibility when approaching the limit.
- **Deterministic tests:** zero wall-clock sleeps or elapsed-duration assertions in unit tests. Inject clocks, `ProbeBackend`, and `EventSink` fakes instead.
- **Fail-closed security:** never bypass error handling, never weaken `0700`/`0600` permissions, `SO_PEERCRED` checks, CSRF guards, or namespace isolation, and never commit secret-like literals.
- **Spelling:** use Australian spelling in prose, comments, and documentation (for example *analyse*, *authorisation*, *behaviour*, *catalogue*, *colour*, *customise*, *initialise*, *labelled*, *licence*, *normalised*, *optimised*, *serialise*, *summarise*, *utilisation*, *visualisation*).
- **General-purpose scope:** keep docs, examples, and APIs free of downstream orchestrator or environment-specific coupling.
- **Security issues:** follow [`SECURITY.md`](SECURITY.md) rather than filing public exploit details.

## Licence

By contributing, you agree that your contributions will be licensed under the [MIT Licence](LICENSE).
