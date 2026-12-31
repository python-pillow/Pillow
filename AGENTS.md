# Agent Instructions for Pillow

## What this project is

Pillow is a fork of the Python Imaging Library (PIL) written in Python and C.

## Project layout

```
src/PIL/                 Python API, format plugins, and C extension stubs (.pyi)
src/*.c                  Python extension modules and codec interfaces
src/libImaging/          Image processing algorithms and codecs in C
src/thirdparty/          Vendored C libraries (raqm, fribidi-shim, pythoncapi_compat)
Tests/                   pytest test suite; Tests/helper.py has shared utilities
docs/                    Sphinx documentation (RST)
docs/releasenotes/       Release notes
setup.py                 C extension build configuration
_custom_build/           Custom setuptools build backend
src/PIL/_version.py      Version number (PEP 440)
pyproject.toml           Project metadata and optional dependency groups
.pre-commit-config.yaml  All linting and formatting hooks
```

## Install

Use `python3` and `python3 -m pip` for consistency with the Makefile.

```bash
python3 -m pip install -e ".[tests]"
```

The C extensions are compiled during installation. Only libjpeg and zlib are required
by default. See [Building from source](docs/installation/building-from-source.rst)
for optional dependencies.

## Test

Always run `python3 selftest.py` first. Check the reported module paths
to confirm you're testing the intended build.

New features and bug fixes must include tests.
See [Pillow tests](Tests/README.rst) for naming conventions and how to run tests.

## Lint and format

```bash
make lint
make lint-fix
```

All hooks must pass before a PR can be merged. Separate reformatting commits
from functional commits.

## Pull requests

Follow the guidelines in [PULL_REQUEST_TEMPLATE.md](.github/PULL_REQUEST_TEMPLATE.md).
Add the `🤖-assisted` label if you have permission to do so.

For fixes to privately reported security issues, describe what the change does in
the PR title, description and commit messages, not how to exploit it (for example,
"validate the tile size", not "a crafted tile causes a heap overflow"). Link the
advisory, so it is clear the PR fixes a security issue. This applies even if the
report was declined as not a vulnerability, since the reporter or downstream projects
may not have published yet.

## Type checking

```bash
make mypy
```

## Documentation

Build locally with `make doc`. For user-visible changes, add an entry to
`docs/releasenotes/<version>.rst` following the
[release notes template](docs/releasenotes/template.rst).

In prose, use module-qualified names for Pillow APIs, such as `Image.open()`,
`Image.DecompressionBombError`, and `Image.MAX_IMAGE_PIXELS`.

Verify technical claims against Pillow's source code and configuration.
Do not rely on assumptions about how APIs, dependencies, or tools are typically used.

## Pillow-specific guidance

Use the `formats` argument of `Image.open()` to test a specific format
plugin or restrict the allowed formats.

`Image.OPEN` is an internal format registry. Do not recommend that users
mutate it as a security or configuration mechanism.

Access configurable settings through their module (e.g., `Image.MAX_IMAGE_PIXELS`)
so runtime changes take effect.
