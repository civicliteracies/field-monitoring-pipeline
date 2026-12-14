# Bug history

Serious faults in Fieldbook: what went wrong, what caused it, and what stops it returning. Open
faults come first, so a reader sees what is wrong today before reading what was wrong before. A fault
keeps its number when it is fixed, and its entry moves down among the fixed faults, which are kept in
two groups: those fixed in earlier work on this design, and those fixed here.

An entry is opened among the open faults when a serious fault is found, and completed in the same
pull request as the fix. Where a fault produced a rule that changes how the tool works, the reason
is written where the rule lives. That is a comment beside the rule, or
[`docs/decision-log.md`](decision-log.md) when the code cannot show it.

## 0. Open faults

None today.

An open fault is titled the way a reader would describe the symptom, and carries its severity, its
class, what is wrong, what happens in the meantime and what that costs, and the technical detail of
where the fault lives.

## 1. Faults fixed in earlier work

The three below were found while building an earlier version of this design, before anything was
released, and were fixed there. That code is not in this repository, which is being built again from
the start. They are recorded because each one is the reason a rule in this build exists, and each
entry names the change that carries the rule in.

### BUG-001: a run that failed partway kept nothing of what it had collected

**Severity:** high. **Class:** data loss. **Status:** fixed in earlier work; the rule it produced is
carried here.

**Summary.** The daily run saved what it had collected only when the collecting step finished without
an error. When collecting failed partway, nothing was saved, including items already written down.

**Root cause.** The step that saves the run's work was made conditional on the collecting step
succeeding, so one failure cancelled work that had already been done.

**Fix.** The saving step was changed to run whatever happened before it, so what was already written
down is kept even when the run does not finish.

**Prevention.** No step may make its own success a condition of another step's output being kept.

**Technical detail.** The rule lands with change 6 in the plan, whose daily commit saves what was
stored even when the run stopped with an error. Test that now fails on the old behaviour: none,
because no test in the suite can run a workflow. What can be checked instead is the commit step's
condition in `.github/workflows/calls.yml`, which lets it run after a step has failed. The weekly
runs, `.github/workflows/reports.yml`, `.github/workflows/strategies.yml`,
`.github/workflows/projects.yml` and `.github/workflows/events.yml`, are copies of it and keep the same condition.

### BUG-002: every day produced a commit, even when nothing had changed

**Severity:** medium. **Class:** correctness of the record. **Status:** fixed in earlier work; the
rule it produced is carried here, with six changes: a run adds a row to the log for each source
it finishes; each time a saved item is read it gets a row for each answer the model gave, if any,
with a `turned away` row for each request turned away for too many requests and a `no text` row for
each reply with no text, then a row for the outcome; a card the feed cannot read back gets a row on
every run until it is fixed; a report whose format cannot be told gets a `no format stated` row on every
calls run; an item the topic check sets aside gets one `set aside` row, once; and a
document read once more for a later kind gets its answers and one `read for` row naming that kind,
once.

**Summary.** The daily run committed to the archive every morning whether or not anything new had
arrived, so the history filled with changes that changed nothing.

**Root cause.** The note stored beside each item recorded the moment it was collected. That moment
differs on every run, so every item looked new every day.

**Fix.** The note was changed to record the date the source published the item rather than the time
it was collected, and the run was changed to commit only when something had changed.

**Prevention.** Nothing stored is ever rewritten, and an item already saved is not stored again. The
feed is rebuilt on every calls run, and comes out the same when no card was added. A run adds rows to
the log only for the items it tried, checked or read, one row for each source, saying how the run ended
for it, and one row for each card the feed could not read back, and on a calls run one for each report whose
format cannot be told. So a run with nothing new, nothing
failing and nothing left to read adds that one row for each source and changes nothing else.

**Technical detail.** The rule lands with change 5, which stores a call only when the log has no
`saved` row for it, so nothing stored is ever rewritten, and with change 11, which rebuilds the feed
with no date of the build, so an unchanged feed leaves nothing to commit, and with change 6, which
makes the daily commit and asks git whether anything is there to commit before making one. This
build records the time of collection again, in the log. Once a call is saved, each time it is read
it gets a row for each answer the model gave, if any, with a `turned away` or `no text` row for a
request turned away for too many requests or a reply with no text, then a row for the outcome, until
its card is written, and none after. A call the topic check sets aside gets one `set aside` row, and
none after. This build also writes a row for each source a run finishes, so every finished run adds
to the log, and a row for each card the feed could not read back, and on a calls run a `no format stated` row for each
report whose format cannot be told. The reports run keeps the same
rule: a report is stored only when the log has no `report saved` row for it, and a call is read for
reports only until it has its `read for reports` row. The strategies run keeps it too: a strategy is
stored only when the log has no `strategy saved` row for it, and a call or a report is read for
strategies only until it has its `read for strategies` row. The projects run keeps it too: a project
is stored only when the log has no `project saved` row for it, a report a project links only when it
has no `report saved` row for it, and a call, a report or a strategy is read for projects only until
it has its `read for projects` row. The events run keeps it too: an event is stored only when the log
has no `event saved` row for it, and a call, a report or a strategy is read for events only until it
has its `read for events` row. A page that shows one event at a time is fetched on every run and
named by its address and a code of its visible words, so a page whose words have not changed is not
stored again. Test that now fails on the old behaviour: the command's test of a second run. It must download no page, leave every page and record as it was, keep every earlier
row of the log, and add only the run's row.

### BUG-003: line endings were rewritten, so a quote checked on one machine failed on another

**Severity:** high. **Class:** correctness of the evidence. **Status:** fixed in earlier work; the
rule it produced is carried here.

**Summary.** A sentence that matched the stored page on the machine that collected it failed the same
check elsewhere, which would have made honest cards look invented.

**Root cause.** The project's own rules file told git to give every file the same line endings.
That is right for code and wrong for a stored page. A page served with Windows line endings was one
text during the run and another after a clone, while the check compared it exactly.

**Fix.** The archive was taken out of that rule, so a stored page comes back exactly as the source
sent it.

**Prevention.** Anything stored as evidence is written byte for byte and protected from conversion.
Unchanged has to mean unchanged on every machine, including the ones that did not write the file.

**Technical detail.** Change 5 stores each call's web page as it arrived, and writes its record and
the log with one kind of line ending, stated explicitly. This build has no rule that makes line
endings the same. What can still change a stored page is git's own setting, `core.autocrlf`, which
is on by default on Windows. So change 6, the first to commit stored pages, puts a rules file on the
`data` branch that tells git to convert nothing there. A quote is compared after whitespace is
collapsed, so a changed line ending cannot make it fail. Test that now fails on the old behaviour:
none, because the rules file is on the `data` branch, where the tests do not run. What can be
checked instead is that the rules file there holds the one rule, `* -text`. The store's tests check
the writing: the record file holds exactly the expected bytes, and the log holds no Windows line
ending. A report's download is written as the bytes that arrived, and the record a WordPress site or
a feed gave of it with every value as sent, under the same rules file.

## 2. Faults fixed in this build

### BUG-004: two copies of the same tool, at two versions, checked the same code

**Severity:** medium. **Class:** correctness of the checks. **Status:** fixed in this build.

**Summary.** The checks git runs before a commit fetched their own copies of ruff and commitizen, at
versions written by hand in the hook settings, while the project installed the versions the lock file
named. The two copies of ruff disagreed about what counts as a mistake: a function whose default
argument calls `range` is an error to 0.16.0 and not to 0.16.1, so the commit hook refused code that
`mise run check` accepted. No wrong result reached this repository, which held no code to check then.

**Root cause.** The version of a tool was answered in two places: the lock file, written by the
package manager, and the hook settings, written by hand. A comment in the hook settings asked for ruff
to be kept in step with the lock file, but nothing enforced it, and the two numbers differed from the
day they were written.

**Fix.** Every hook runs its tool from the project's own environment, so the hook settings name no
version at all.

**Prevention.** The hook settings name no version. Every hook runs its tool through `uv run`, the
push hook by way of `mise run verify`, so it uses the copy `uv.lock` pins, the same copy the matching
`mise run` task uses.

**Technical detail.** The hooks are local, with `language: system`, and keep what the published hooks
carried: `--force-exclude`, so a folder the project excludes is left alone even though pre-commit
names files explicitly; the file types the published hooks named, which are Python, stub and
notebook files; and serial execution, because ruff works in parallel by itself. Test that now fails on the
old behaviour: none, because the fault was in the hook settings, not in the code. What can be
checked instead is that the hook settings contain no version number at all. The same kind of fault
could return between the copies of the run's workflow, which pin the versions of the actions
they use by hand: `reports.yml`, `strategies.yml`, `projects.yml` and `events.yml` are copies of `calls.yml`
with the same pinned versions, and each file names the others, so a change to one is made in all five.

### BUG-005: a call whose record had no description stopped the reading

**Severity:** high. **Class:** correctness of the run. **Status:** fixed in this build.

**Summary.** The EU portal published the call CERV-2026-CITIZENS-VALUES on 27 October 2026 with an
empty description and with its code in place of its title. The reading took the first part of the
description without checking that there was one, so it stopped at that call with an error. No row
reached the log for the call, the calls after it were not read, and no feed was built. A saved call
is never downloaded again, so the same stored copy would have stopped the reading every morning. No
wrong result reached the archive.

**Root cause.** The reading assumed that every record has a description, as each of the stored calls
before it had.

**Fix.** A call whose record has no description is read from its conditions alone. Its card is made,
with the code the portal gave as its title, and its row in the log carries the note "description:
empty, because the source's record has none".

**Prevention.** A fact the source leaves empty is marked and noted, never invented and never hidden
by refusing the item, as the decision log's entry "What happens when the reading meets a fault?"
says. The notes for an empty fact and a sentence not found are written in the same words for every
kind, by the reading every kind shares, each naming the text that was searched: the call, the report,
the strategy, the event's page, or the document an item was found in.

**Technical detail.** The reading takes the description only when the record's list of descriptions
is not empty, and the note comes from the project's own code; the model's instructions do not
change. Test that now fails on the old behaviour: the morning run's test of a record with no
description, which stopped with an `IndexError` before the fix and now gives the call's card and the
note.

### BUG-006: EITI moved its call pages, so its reader refused them

**Severity:** medium. **Class:** correctness of the run. **Status:** fixed in this build.

**Summary.** EITI moved the page of each of its calls from an address under `/offers/` to one under
`/call-for-proposals/`. The reader checks that each call on EITI's list links to a call page, and it
knew only the old address, so it refused every current call and EITI's run failed, naming the new
address it found. The move was first seen on 3 November 2026. On 24 November 2026 all 11 calls on
EITI's list linked to the new address, and the old address answered "not found". No call was saved
wrongly, but no EITI call was collected while the fault lasted.

**Root cause.** The reader states as a fact the address EITI gives its call pages, as it was when the
reader was built, and EITI changed it.

**Fix.** The reader accepts a call whose link is under `/call-for-proposals/`. A link anywhere else
is still refused.

**Prevention.** No new rule. The reader still refuses a page it does not recognise and names what it
found, as the decision log's entry "Which sources are on the watch list, and how is each reached?"
says, so a later change to EITI's site stops EITI's run with a message rather than saving a wrong
call.

**Technical detail.** The address is one value in `data/fetch.py`, which the check and its message
both read; only the value changes. The tests' copies of EITI's list and call pages move to the new
address, as on the live site. A call's identifier is its full address, and no EITI call had been
saved under the old one, so no saved identifier changes. Test that now fails on the old behaviour:
the test that EITI's reader returns each current call once by its full address, which the old check
refused at the list's first call and which now passes.
