# Contributing to spectrace

Thanks for your interest. spectrace is small, and it aims to stay that way.

## Ground rules

- Every feature has an ID in [docs/spec.md](spec.md) (`OZ-###`). Start from the spec. If the behaviour you want is not in it, open an issue first.
- Every feature's code and tests carry its ID in a comment. A feature without a test is not finished.
- spectrace has no runtime dependencies. Do not add one without discussing it first.
- Python 3.9 and newer must keep working.

## Development setup

```bash
git clone https://github.com/atg06/spectrace.git
cd spectrace
pip install -e ".[dev]"
```

## Before you open a pull request

Run the same checks CI runs:

```bash
pytest --cov=spectrace --cov-fail-under=90
spectrace check .
```

- The test suite must pass on Ubuntu, Windows and macOS. The CI matrix covers Python 3.9 to 3.13.
- Coverage must stay at 90% or above.
- `spectrace check .` must exit with code 0. It checks that the repository's own requirements are implemented and tested.

## Pull requests

- Keep one change per pull request, and say which OZ IDs it touches.
- Update [CHANGELOG.md](CHANGELOG.md) under "Unreleased".
- Describe behaviour changes in the spec before changing the code.

## Reporting bugs

Use the issue tracker. Include the command you ran, the spectrace version (`spectrace --version`), your Python version,
and your operating system. A minimal spec and a minimal code file that reproduce the problem help a lot.

## Security issues

Do not open a public issue. See [SECURITY.md](SECURITY.md).

## Code of conduct

Participation is governed by the [Code of Conduct](CODE_OF_CONDUCT.md).
