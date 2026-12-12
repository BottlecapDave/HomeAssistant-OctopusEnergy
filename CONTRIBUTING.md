

## asdf

We use `asdf` to manage plugins. 

```bash
asdf plugin-add nodejs
asdf plugin-add python
sudo apt update & sudo apt upgrade
sudo apt install libffi-dev libncurses5-dev zlib1g zlib1g-dev libssl-dev libreadline-dev libbz2-dev libsqlite3-dev
```

## Python

We use pip to manage dependencies. These are needed in order to run tests

```bash
pip install -r requirements.test.txt
```

## Tests

### Unit Tests

Unit tests are written utilising `pytest`. To run them

```bash
python -m pytest tests/unit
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
API_KEY=<<OCTOPUS_API_KEY>> ACCOUNT_ID=<<OCTOPUSE_ACCOUNT_ID>> GAS_MPRN=<<GAS_METER_MPRN>> GAS_SN=<<GAS_SN>> ELECTRICITY_MPAN<<ELECTRICITY_MPAN>> ELECTRICITY_SN=<<ELECTRICITY_SN>> python -m pytest tests/integration
```
