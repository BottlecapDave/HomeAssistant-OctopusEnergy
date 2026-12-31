

## asdf

We use `asdf` to manage plugins. 

```bash
asdf plugin-add nodejs
asdf plugin-add python
sudo apt update & sudo apt upgrade
sudo apt install libffi-dev libncurses5-dev zlib1g zlib1g-dev libssl-dev libreadline-dev libbz2-dev libsqlite3-dev
```

## Python

We use [uv](https://docs.astral.sh/uv/) to manage dependencies. Install uv, then install the dependencies needed to run tests, format and type check

```bash
uv sync
```

Dependencies are declared in `pyproject.toml` and locked in `uv.lock`. To add or update a dependency, use `uv add --group <test|docs|dev> <package>` rather than editing the lock file by hand.

### Formatting

Code is formatted using `uv format` (which uses [ruff](https://docs.astral.sh/ruff/)). Configuration lives in `pyproject.toml`.

```bash
uv format          # format files
uv format --check  # check formatting without making changes
```

Formatting is checked in CI, so run `uv format` before pushing. The commit that first formatted the codebase is listed in `.git-blame-ignore-revs`; run `git config blame.ignoreRevsFile .git-blame-ignore-revs` so `git blame` skips it (GitHub does this automatically).

### Type checking

Type checking is performed with [ty](https://docs.astral.sh/ty/), run via uv

```bash
uv run ty check
```

Existing issues are recorded in `ty-baseline.json`, so the check (which also runs in CI) only fails on new issues. If you fix existing issues, regenerate the baseline so they can't come back

```bash
uv run ty check --update-baseline
```

Avoid regenerating the baseline to hide new issues; fix them or, where the type checker is genuinely wrong, add a `# ty: ignore[<rule>]` comment explaining why.

## Tests

### Unit Tests

Unit tests are written utilising `pytest`. To run them

```bash
uv run pytest tests/unit
```

### API diagnostics

API responses and GraphQL error messages can contain personal data or credentials,
including in fields added by the supplier later. Do not log response bodies,
headers, query payloads or full request URLs. The shared API response reader logs
HTTP status and uses `api_client/diagnostics.py` for fixed endpoint and operation
labels. Add new static operation labels to its allowlist when adding API calls.
Keep exception messages and their `errors` lists free of supplier-written prose;
use machine error codes instead. Add regression tests with sensitive example data
in both known and unexpected fields. The debugging service intentionally returns
raw GraphQL data to its caller; do not copy that data into diagnostic logs.

Apply the same policy to Home Pro and downstream coordinator/entity diagnostics.
Use counts or booleans instead of meter/device identifiers, consumption rows or
dispatch schedules. Format API errors through `utils/error.py` so unexpected
exception prose cannot enter diagnostic sensors or support exports. Model,
numeric conversion and HTTP client errors at the API boundary use fixed messages
and suppress their input-bearing exception context; unrelated programming errors
must still propagate. The Home Pro helper reports upstream status instead of
forwarding failed response bodies or raw HTTP request lines into diagnostics.

### Integration Tests

Integration tests are written utilising `pytest`. To run them

```bash
API_KEY=<<OCTOPUS_API_KEY>> ACCOUNT_ID=<<OCTOPUSE_ACCOUNT_ID>> GAS_MPRN=<<GAS_METER_MPRN>> GAS_SN=<<GAS_SN>> ELECTRICITY_MPAN<<ELECTRICITY_MPAN>> ELECTRICITY_SN=<<ELECTRICITY_SN>> uv run pytest tests/integration
```
