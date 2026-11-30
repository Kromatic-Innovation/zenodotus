# Contributing

Zenodotus is public, published to PyPI, pre-1.0, and **in maintenance**: bug
and security fixes only, on a best-effort basis, with no new features planned
(see the Status section of README.md). Bug-fix and security-fix contributions
are welcome.

- Python >= 3.11. `pip install -e ".[dev]"`, `ruff check .`, `pytest`.
- The `discovery_log` module is load-bearing — do not weaken its schema without
  updating docs/CONCEPT.md and the prove-itself evals.
- **Release scope.** A fix that is unrelated to a feature release's headline
  ships as its own PATCH release rather than riding along with that release.
  This keeps each release to one sentence of headline and keeps bisects
  readable. Because the project is in maintenance, with no new features
  planned, this mostly means one PATCH release per fix or small group of
  related fixes.
- **Changelog.** CI, workflow, dependency and lint changes are recorded under
  a separate `Maintenance` heading in `CHANGELOG.md`, not among the headline
  sections (see "Changelog sections" there).
