# Python

Use for Yuta commands, automation, research scripts and SDK integrations. Prefer the standard library for standalone tools.

- `pyproject.toml` is the single source of metadata. `uv` for envs and locking.
- Type hints on every signature. `from __future__ import annotations`. `collections.abc` types in signatures.
- Ruff for lint and format. mypy or pyright in strict mode when the codebase is bigger than a script.
- Dataclasses or Pydantic over dicts for structured data. pathlib over os.path. f-strings.
- Specific exceptions only. No bare `except`. Context managers for resources.
- Use pytest for managed projects. Follow the existing unittest suite in standard-library tools.
- `__init__.py` files stay minimal.
