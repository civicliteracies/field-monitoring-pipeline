# Contributing

## Prerequisites

* [uv](https://docs.astral.sh/uv/getting-started/) — manages the Python environment and dependencies
* [mise](https://mise.jdx.dev/getting-started.html) — runs project tasks and pins the Python version for you. Required: the pre-push hook runs `mise run verify`
* Python ≥3.13 (mise installs this automatically if you don't have it)

## Setup

```sh
git clone https://github.com/civicliteracies/field-monitoring-pipeline.git
cd field-monitoring-pipeline
mise run setup
```

`mise run setup` does two things:

1. `uv sync` — creates `.venv` and installs both the project's runtime dependencies and its `dev` dependency group (ruff, basedpyright, pytest, commitizen, and Node, which the tests use to run the dashboard page's script).
2. `uvx pre-commit install` — wires up the git hooks described below.

Without mise you can still install the project, but the pre-push hook will fail, because it runs `mise run verify`. To install by hand:

```sh
uv sync
uvx pre-commit install --hook-type pre-commit --hook-type pre-push --hook-type commit-msg
```

## Project layout & dependency scaffolding

```
pyproject.toml   # project metadata, runtime deps, dev deps, and every tool's config
uv.lock          # exact resolved versions — committed, never hand-edited
config/          # the watch list: the sources Fieldbook reads, each with its route and the kind of item it gives, calls, reports, strategies, funded projects or events, and the words the EU portal is searched for; the topic list: CLI's topics and their marks; IATI's list of sector codes and their names
src/field_monitoring_pipeline/   # the package
tests/           # pytest suite, mirrors src/
typings/         # type marks written by hand for feedparser and pypdfium2, which ship none
docs/            # the records: the plan, the decision log, the bug history, the map of every file
mise.toml        # task runner: setup, check, verify, lint, format, typecheck, test
.pre-commit-config.yaml   # git hook definitions
.github/workflows/   # the five runs of the one command, whose first word names the kind: `calls`, every morning, collects, stores and reads funding calls and builds the feed; `reports`, every Monday evening, collects, stores and reads reports; `strategies`, every Tuesday evening, collects, stores and reads strategies; `projects`, every Wednesday evening, collects, stores and reads funded projects from IATI's open files; `events`, every Thursday evening, collects, stores and reads events
```

Everything lives in one `pyproject.toml`:

* **`[project.dependencies]`** — runtime dependencies. Add with `uv add <package>`.
* **`[dependency-groups.dev]`** — tools only developers need (ruff, basedpyright, pytest, commitizen, Node), never shipped. Add with `uv add --dev <package>`.
* **`[tool.basedpyright]`**, **`[tool.ruff]`**, **`[tool.pytest.ini_options]`** — each tool's config lives next to the dependency that needs it, instead of a separate `ruff.toml` / `pytest.ini`.

`uv.lock` is the source of truth for exact versions; it's regenerated automatically whenever you `uv add`/`uv remove` or run `uv sync`, and should always be committed alongside a `pyproject.toml` change.

The package uses a `src/` layout: code lives under `src/field_monitoring_pipeline/`, not at the repo root. This is what `basedpyright`'s `extraPaths = ["src"]` and the package's install metadata (`tool.hatch.build.targets.wheel`) point at — if you add a new top-level module, it goes under `src/field_monitoring_pipeline/`, not next to `pyproject.toml`.

## Common tasks

| Command | Description |
| --- | --- |
| `mise run check` | While you work: lint + format with fixes, then typecheck + test |
| `mise run verify` | Quality gate: the same four checks, read-only. The pre-push hook runs it before every push |
| `mise run lint` | Lint and auto-fix with ruff |
| `mise run format` | Format with ruff |
| `mise run typecheck` | Type-check with basedpyright (strict mode) |
| `mise run test` | Run the test suite |

Without mise, the underlying commands are `uv run ruff check . --fix`, `uv run ruff format .`, `uv run basedpyright src tests`, `uv run pytest -n auto`. `mise run verify` runs the same four without `--fix` and with `--check` on the formatter, so it reports and changes nothing.

## Running one kind by hand

The command takes the kind, `calls`, `reports`, `strategies`, `projects` or `events`, and the folder it writes to. Run it from the root of the checkout, since it reads the watch list and the topic list from `config/` there, and give it a folder outside the checkout, so what it stores stays out of the code:

```sh
export GEMINI_API_KEY=<the model's key>
uv run python -m field_monitoring_pipeline.calls reports ../fieldbook-data
```

A projects run downloads every watched funder's files from IATI, about 240 MB, each time.

A calls run also builds the dashboard page and writes it in a folder named `site` beside the folder it is given, never inside it: `../site` for the example above. Given the current folder, it writes `site` one level up.

The daily run publishes the page with GitHub Pages. For that, the repository's Pages source must be set to GitHub Actions, under Settings, Pages.

## Pre-commit hooks

`mise run setup` installs three hooks, so most of this happens automatically:

* **On `git commit`** — `ruff check --fix` and `ruff format` run against the files you're committing. If either one modifies a file, the commit is aborted so you can review the change and re-stage it.
* **On `git commit` (commit-msg)** — `commitizen` checks your commit message matches [Conventional Commits](https://www.conventionalcommits.org/) (`type(scope): summary`, e.g. `feat(pipeline): add CSV ingest step`). Common types: `feat`, `fix`, `chore`, `docs`, `refactor`, `test`.
* **On `git push`** — `mise run verify` runs the whole gate over the whole project: linting, formatting checked, the strict type check, and the tests. Any failure blocks the push. The commit hooks see only the files in that commit; this one sees everything. Edits you have not staged are set aside while it runs, but staged changes and new files git does not track yet are checked, so either can block the push even when it is not in the commits you are sending.

Every hook runs its tool through `uv run`, at the version `uv.lock` names; the push hook does it through `mise run verify`, which runs `uv run` commands of its own. So a hook and the matching `mise run` task cannot disagree about what counts as a mistake. `.pre-commit-config.yaml` names no version at all.

Run any of them by hand without committing/pushing:

```sh
uvx pre-commit run --all-files          # lint + format hooks only
uvx pre-commit run --all-files --hook-stage pre-push   # the whole gate
```

Writing a commit message interactively (handles the Conventional Commits format for you):

```sh
uvx --from commitizen cz commit
```

## FAQ

**The pre-commit hooks aren't running when I commit.**
They're probably not installed. Run `mise run setup` again (or the `uvx pre-commit install ...` command above) — it's safe to re-run.

**My commit was rejected for message formatting.**
Use `uvx --from commitizen cz commit` to build a compliant message interactively, or match the pattern by hand: `type(optional-scope): summary`.

**Ruff or basedpyright complains about something in `tests/`.**
Test files are intentionally exempt from a few rules (`S` security checks, unused-argument checks, private-member access, magic values) via `[tool.ruff.lint.per-file-ignores]` in `pyproject.toml` — those patterns are normal in test code. If you're seeing something else, it's a real finding.

**How do I add a dependency?**
`uv add <package>` for runtime code, `uv add --dev <package>` for a tool you only need locally (linters, test libraries). Either way, commit the resulting `pyproject.toml` and `uv.lock` changes together.
