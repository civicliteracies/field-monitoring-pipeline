"""The runs' workflow files are copies: the same steps and the same pinned versions, kept equal by hand.

The calls file alone also publishes the dashboard with GitHub Pages: it clears any page folder before the command,
its first job hands the page over only after the commit step succeeds, and a second job, the only one with the rights
Pages needs, publishes it. Those parts are checked on the parsed file, job by job and step by step, the page's folder
taken from the command's own data folder and the run's names for the site folder and the page. The calls file is
then compared line by line with the others once its Pages lines are taken out.
"""

from pathlib import PurePosixPath
from typing import Any

import yaml

from field_monitoring_pipeline.calls import SITE
from field_monitoring_pipeline.data.store import PAGE
from field_monitoring_pipeline.presentation.publish import FILES, REPOSITORY
from tests.samples import ROOT

WORKFLOWS = ROOT / ".github" / "workflows"
COMMAND = "uv run --locked --no-dev python -m field_monitoring_pipeline.calls calls "
# Every workflow in the folder, the calls one first; each other one runs one kind.
# GitHub runs a workflow written with either ending.
NAMES = sorted(
    (path.name for path in WORKFLOWS.iterdir() if path.suffix in {".yml", ".yaml"}),
    key=lambda name: name != "calls.yml",
)
OTHERS = tuple(NAMES[1:])


def parsed(name: str) -> dict[str, Any]:
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def steps(name: str) -> list[str]:
    # Without the comment on top, which says what each run does.
    lines = (WORKFLOWS / name).read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if not line.startswith("#")]


def calls_steps() -> list[dict[str, Any]]:
    return parsed("calls.yml")["jobs"]["calls"]["steps"]


def data() -> PurePosixPath:
    # The data folder the workflow gives the command.
    [run] = [step["run"] for step in calls_steps() if step.get("run", "").startswith(COMMAND)]
    return PurePosixPath(run.removeprefix(COMMAND))


def site() -> PurePosixPath:
    # Where the command writes the page: the site folder beside the data folder.
    return data().parent / SITE


def test_each_job_holds_exactly_its_own_rights() -> None:
    jobs = parsed("calls.yml")["jobs"]
    assert {name: job["permissions"] for name, job in jobs.items()} == {
        "calls": {"contents": "write"},
        "pages": {"pages": "write", "id-token": "write"},
    }
    for name in OTHERS:
        assert [job["permissions"] for job in parsed(name)["jobs"].values()] == [{"contents": "write"}]


def test_the_page_is_cleared_first_and_handed_over_only_by_the_step_after_the_saved_push() -> None:
    job = parsed("calls.yml")["jobs"]["calls"]
    every = job["steps"]
    command = [step.get("run", "").startswith(COMMAND) for step in every].index(True)
    assert every[command - 1] == {"name": "Clear a page this run did not build", "run": f"rm -rf {site()}"}
    [save] = [step for step in every if step.get("id") == "save"]
    assert save["run"].splitlines()[-1] == "git push"
    assert every[-2:] == [
        save,
        {
            "id": "upload",
            "uses": "actions/upload-pages-artifact@fc324d3547104276b827a68afc52ff2a11cc49c9",
            "if": f"${{{{ !cancelled() && steps.save.outcome == 'success' && hashFiles('{site() / PAGE}') != '' }}}}",
            "with": {"path": str(site())},
        },
    ]
    assert job["outputs"] == {"page": "${{ steps.upload.outputs.artifact_id }}"}
    assert parsed("calls.yml")["jobs"]["pages"]["needs"] == "calls"


def test_every_run_waits_for_the_one_before_and_every_job_has_a_time_limit() -> None:
    # One group for the five, and no cancel-in-progress: a run started while another pushes waits for it.
    for name in NAMES:
        workflow = parsed(name)
        assert workflow["concurrency"] == {"group": "data"}
        assert [job["timeout-minutes"] for job in workflow["jobs"].values()] == [60] * len(workflow["jobs"])


def test_the_feed_and_the_page_link_to_the_folder_the_command_stores_in() -> None:
    [archive] = [step["with"] for step in calls_steps() if "ref" in step.get("with", {})]
    folder = data().relative_to(archive["path"])
    assert FILES == f"{REPOSITORY}/blob/{archive['ref']}/{folder}/"
    [save] = [step for step in calls_steps() if step.get("id") == "save"]
    assert save["working-directory"] == archive["path"]
    assert f"git add {folder}" in save["run"].splitlines()


# The Pages lines of the calls file, as stripped lines: those inside the first job, then the last step and the
# second job, which end the file.
def pages_in_job() -> tuple[str, ...]:
    return (
        "outputs:",
        "page: ${{ steps.upload.outputs.artifact_id }}",
        "- name: Clear a page this run did not build",
        f"run: rm -rf {site()}",
        "id: save",
    )


def without_pages(lines: list[str]) -> list[str]:
    return [line for line in lines[: lines.index("- id: upload")] if line not in pages_in_job()]


def test_the_reports_workflow_differs_from_the_calls_one_only_in_the_five_lines_that_name_its_run() -> None:
    calls, reports = without_pages(steps("calls.yml")), steps("reports.yml")
    assert [pair for pair in zip(calls, reports, strict=True) if pair[0] != pair[1]] == [
        ("name: Daily run", "name: Weekly reports run"),
        ('- cron: "17 6 * * *"', '- cron: "17 20 * * 1"'),
        ("calls:", "reports:"),
        (
            "run: uv run --locked --no-dev python -m field_monitoring_pipeline.calls calls .archive/data",
            "run: uv run --locked --no-dev python -m field_monitoring_pipeline.calls reports .archive/data",
        ),
        (
            'git diff --staged --quiet || git commit -m "chore(data): store the run of $(date -u +%Y-%m-%d)"',
            'git diff --staged --quiet || git commit -m "chore(data): store the reports run of $(date -u +%Y-%m-%d)"',
        ),
    ]


def test_the_strategies_workflow_differs_from_the_reports_one_only_in_the_five_lines_that_name_its_run() -> None:
    reports, strategies = steps("reports.yml"), steps("strategies.yml")
    assert [pair for pair in zip(reports, strategies, strict=True) if pair[0] != pair[1]] == [
        ("name: Weekly reports run", "name: Weekly strategies run"),
        ('- cron: "17 20 * * 1"', '- cron: "17 20 * * 2"'),
        ("reports:", "strategies:"),
        (
            "run: uv run --locked --no-dev python -m field_monitoring_pipeline.calls reports .archive/data",
            "run: uv run --locked --no-dev python -m field_monitoring_pipeline.calls strategies .archive/data",
        ),
        (
            'git diff --staged --quiet || git commit -m "chore(data): store the reports run of $(date -u +%Y-%m-%d)"',
            'git diff --staged --quiet || git commit -m "chore(data): store the strategies run of $(date -u +%Y-%m-%d)"',
        ),
    ]


def test_the_projects_workflow_differs_from_the_strategies_one_only_in_the_five_lines_that_name_its_run() -> None:
    strategies, projects = steps("strategies.yml"), steps("projects.yml")
    assert [pair for pair in zip(strategies, projects, strict=True) if pair[0] != pair[1]] == [
        ("name: Weekly strategies run", "name: Weekly projects run"),
        ('- cron: "17 20 * * 2"', '- cron: "17 20 * * 3"'),
        ("strategies:", "projects:"),
        (
            "run: uv run --locked --no-dev python -m field_monitoring_pipeline.calls strategies .archive/data",
            "run: uv run --locked --no-dev python -m field_monitoring_pipeline.calls projects .archive/data",
        ),
        (
            'git diff --staged --quiet || git commit -m "chore(data): store the strategies run of $(date -u +%Y-%m-%d)"',
            'git diff --staged --quiet || git commit -m "chore(data): store the projects run of $(date -u +%Y-%m-%d)"',
        ),
    ]


def test_the_events_workflow_differs_from_the_projects_one_only_in_the_five_lines_that_name_its_run() -> None:
    projects, events = steps("projects.yml"), steps("events.yml")
    assert [pair for pair in zip(projects, events, strict=True) if pair[0] != pair[1]] == [
        ("name: Weekly projects run", "name: Weekly events run"),
        ('- cron: "17 20 * * 3"', '- cron: "17 20 * * 4"'),
        ("projects:", "events:"),
        (
            "run: uv run --locked --no-dev python -m field_monitoring_pipeline.calls projects .archive/data",
            "run: uv run --locked --no-dev python -m field_monitoring_pipeline.calls events .archive/data",
        ),
        (
            'git diff --staged --quiet || git commit -m "chore(data): store the projects run of $(date -u +%Y-%m-%d)"',
            'git diff --staged --quiet || git commit -m "chore(data): store the events run of $(date -u +%Y-%m-%d)"',
        ),
    ]
