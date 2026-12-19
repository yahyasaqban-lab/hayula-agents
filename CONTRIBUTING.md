# Contributing to Hayula Agents

Thanks for helping! Contributions in **Arabic or English** are welcome: issues, pull requests and discussions alike.

## Reporting bugs and ideas

- **Bug:** open an issue with the *Bug report* form. Include `hayula --version`, your OS and the provider you use.
- **Idea:** open an issue with the *Feature request* form and say what problem it solves.
- **Security issue:** don't open an issue; see [SECURITY.md](SECURITY.md).

## Development setup

```bash
git clone https://github.com/yahyasaqban-lab/hayula-agents.git
cd hayula-agents
uv venv && uv pip install -e ".[dev,mcp]"
.venv/bin/pytest -q
.venv/bin/ruff check .
```

The tests use a scripted fake model, so you don't need an API key. CI runs them on Linux, macOS and Windows with Python 3.10 and 3.13, and runs both installers.

## Pull requests

1. Branch from `main` and keep each PR to one change.
2. Add or update tests for behaviour changes (`tests/`).
3. Run `pytest` and `ruff check .` before pushing.
4. Update `README.md` if usage changes, and add a line under **Unreleased** in [CHANGELOG.md](CHANGELOG.md).
5. Anything user-facing should work in Arabic and English. Strings live in `hayula/i18n.py`.
6. Built-in skills live in `hayula/builtin_skills/<name>/SKILL.md`. Keep them short, name the tools to use, and test them on a real task.

### Guidelines

- **Safety first.** New tools that touch files or run commands must respect the workspace boundary and the approval policy (`hayula/safety.py`).
- **Cross-platform.** Paths, line endings and console encoding behave differently on Windows; CI will tell you.
- **Installers.** `install.bat` must keep CRLF line endings (see `.gitattributes`). Test `install.sh` with `shellcheck`.
- **No new required dependencies** without discussion; optional extras (`mcp`, `browser`, `keyring`) are fine.

## Releasing (maintainers)

1. Bump `hayula/__init__.py` and `HAYULA_REF` in `install.sh` and `install.bat`.
2. Move **Unreleased** in `CHANGELOG.md` under the new version.
3. Tag `vX.Y.Z`, create the GitHub release, and publish the SHA-256 of the `.tar.gz` and `.zip` archives in the notes.

By contributing you agree that your work is licensed under the [MIT License](LICENSE) and that you'll follow the [Code of Conduct](CODE_OF_CONDUCT.md).
