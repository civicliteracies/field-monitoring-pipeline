# Field Monitoring Pipeline

Most of what the Civic Literacy Initiative (CLI) needs to know already reaches it. A funder opens a call, a peer publishes a report, a newsletter carries a link. It is read once and then lost, or found after the deadline has passed. Fieldbook is the memory that stops that happening.

Every morning it visits the sources CLI has chosen, keeps a copy of what they published, and turns each funding call in CLI's field into a card: what the call is, who can apply, how much it offers, when it closes. Under the summary, who can apply and where sits the publisher's own sentence, with a warning when it could not be found in what was collected. The funder's name is checked the same way, with a warning when it could not be found. Under the dates and the budget sits a line written from the source's own fields, where it gives them. Each can be checked against the source in seconds. Every Monday evening it does the same for the reports organisations publish about their own work: each report in CLI's field becomes a card giving its type, the organisation that did the work, who it was for, the method, the results, how long it ran and where, each with the report's own sentence under it. The calls it already holds are read once more for the reports they name. Every Tuesday evening it does the same for the strategies organisations publish for the years ahead: each strategy in CLI's field is kept as a record, not a card, of its type, the organisation, the years it covers and seven facts, from what it aims to achieve to what changed since the last one, each with the strategy's own sentence. The calls and reports it already holds are read once more for the strategies they name. The cards and the records are plain files on the [`data` branch](https://github.com/civicliteracies/field-monitoring-pipeline/tree/data) of this repository, and an [RSS feed](https://raw.githubusercontent.com/civicliteracies/field-monitoring-pipeline/data/data/feed.xml) carries each new call's card into a feed reader. It is built to run on GitHub, on free services, with no one tending it.

Collecting, keeping, reading, checking, the cards, the records and the feed run by themselves every morning for calls, every Monday evening for reports and every Tuesday evening for strategies. The code arrives one change at a time, in the order [`docs/plan.md`](docs/plan.md) sets out.

## What it does

It finds the opportunities CLI can act on, for funding, for paid work or to give its views: grants, tenders, requests for proposals, expressions of interest, framework agreements, fellowships, prizes, training and teaching posts, and consultations. Each one in CLI's field becomes a card. So does each report in CLI's field: a project results report, an evaluation, an annual report, or a research or case study, read from a web page, a feed, a PDF, a Word file or a spreadsheet. Each strategy in CLI's field, for a whole organisation, a country, a sector or a theme, is kept as a record. Later versions add the funded projects organisations publish, the events of the field, a quarterly map of who is active and where, a quarterly sector report on where the sector is going, and proposals of funders to follow; [`docs/plan.md`](docs/plan.md) lists them.

## How a run works

Fieldbook watches a named list of sources and never searches the open web. Each morning it reaches every source by the route that source publishes, and writes down each item it collects, once and whole, before the reading step sees a word of it, together with where it came from. Then it checks each item against CLI's topic list, [`config/tags.toml`](config/tags.toml), before any model sees it. The topics are those the source's entry on the watch list names, those whose words stand in the item's title or the title of the call it belongs to, and those of two different phrases the list does not mark weak, standing within ten words of each other in its description, each topic marked primary or secondary. A word inside a cancelling name, such as "democratic republic", does not count, and when the item's title names another sector, such as tourism, and holds no word of the list, its titles give no topic. An item with no topic is set aside, with the reason in the log, and gets no card. Then it reads. The title, the dates and the budget are copied from the source's own fields where it gives them. A language model names the rest, asked for what the text states and nothing else. For the summary, who can apply and where, it also quotes the sentence each one rests on. Every quoted sentence, and the funder's name, is looked for in the stored copy, with spacing tidied and the same letters in the same order. When a sentence is not found, or the model's answer cannot be used, the model is asked once more. A sentence still not found stays on the card with a warning, and so does a funder's name not found, which is never a reason to ask again. When neither of the model's answers can be used, the item gets no card. Each item read becomes a Markdown card, saved to the `data` branch, which holds the archive and shares no history with the code, and carried into the RSS feed.

The weekly run does the same for reports, from the sources marked for reports. A report is checked on its title and labels and on its own text, and the model names its type and six facts, each with its sentence: the organisation, who the work was for, the method, the results, how long it ran and where. Then it reads each call it holds, once, for the reports the call names, and checks each report found on its title and the sentences quoted for it. Each report becomes a card in a folder of its own. Reports are not in the feed.

A second weekly run does the same for strategies, from the sources marked for strategies. A strategy is checked like a report, and the model names its type, the organisation, the first and last year it covers and seven facts, each with its sentence. Then it reads each call and each report it holds, once, for the strategies they name. Each strategy is kept as a record in a folder of its own, with no card, and is not in the feed. Which strategies are collected, and how each source is reached, is set out in the decision log, under [Which strategies are collected, and how is each source reached?](docs/decision-log.md#which-strategies-are-collected-and-how-is-each-source-reached).

Every answer the model gives is kept, word for word, in the log on the `data` branch, so anyone can read the model's own reasoning behind each fact on a card, or why a reading failed.

Everything collected and everything written stays in this repository as plain files, on the `data` branch.

## What it does not promise

The check shows whether a quoted sentence, or the funder's name, is in what was collected, and a card warns of each one it could not find. It does not show that the sentence supports the fact printed beside it, or that the call names that party as the one offering it. That is why every card is built to be read next to its source, with the publisher's own sentence or the source's own line under each fact that has one.

## This version

The first version carries the funding calls of one source the whole way: collected, kept, read, checked, written as a card and delivered to a feed reader, every morning. The second version starts with eight changes: every answer of the model is kept in the log; each card's record carries its topics from CLI's topic list, each with its mark, with a category in the feed for each topic and each mark; a second source joins the watch list, the consultancy opportunities page of the Extractive Industries Transparency Initiative (EITI), whose calls all carry the topic extractives-eiti; the funder's name on each card is checked against what was collected, with a warning when it is not there; a card that cannot be read back is left out of the feed and written in the log, so the feed still arrives; a call is read only when the topic list places it in CLI's field; and reports join as a second kind of card, collected every Monday evening from data.org's stories and reports, with the reports named in the calls already held; and strategies join as a third kind, kept as records with no card, collected every Tuesday evening from the published strategies of the International Development Research Centre (IDRC), the Trust, Accountability, and Inclusion Collaborative (TAI), the Hewlett Foundation and Publish What You Fund, with the strategies named in the calls and reports already held. Funded projects and events follow, then what they show: the work CLI could apply for, the quarterly map, the quarterly sector report and the networking opportunities, and a dashboard beside the feed. The proposals of funders to watch and a guide to adding a source come last. [`docs/plan.md`](docs/plan.md) lists them in order.

## The records

[`docs/plan.md`](docs/plan.md) says what is being built and in what order, [`docs/decision-log.md`](docs/decision-log.md) says why Fieldbook is built this way, [`docs/bug-history.md`](docs/bug-history.md) keeps each serious fault, the open ones first, with its cause and its fix, and [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) says what every file in this repository is for.

## Setup

```sh
mise run setup
```

Installs dependencies and git hooks (pre-commit lint/format, pre-push quality gate, commit-msg linting). See [CONTRIBUTING.md](CONTRIBUTING.md) for details on the dependency setup, pre-commit hooks, and commit conventions.

## Common tasks

| Command | Description |
| --- | --- |
| `mise run check` | While you work: lint + format with fixes, then typecheck + test |
| `mise run verify` | Quality gate: the same four checks, read-only. The pre-push hook runs it before every push |
| `mise run lint` | Lint and auto-fix with ruff |
| `mise run format` | Format with ruff |
| `mise run typecheck` | Type-check with basedpyright |
| `mise run test` | Run the test suite |

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/) (enforced by commitizen).
