# The plan

This plan lists everything we are building, in the order it will be built. Each item includes its
pull request title and a plain-English explanation of what it does. Items are checked off as each
update is completed.

Each run follows seven steps in order. The daily run does this for funding calls, and each other kind
of item has its own run on its own schedule:

1. Fetch: Finding new items at each source.
2. Store the raw: Saving exact, untouched copies of the original documents.
3. Identify: Giving each item a permanent ID to avoid duplicates.
4. Read the stated facts: Extracting key information, partly using artificial intelligence.
5. Validate: Checking that all quoted proof sentences, and the names given, actually appear in the
   original text.
6. Write the card: Saving clean, structured summary sheets to our archive.
7. Publish: Delivering the funding call and report cards to subscribers through a news feed, and
   showing them with the log on the dashboard.

Some tasks sit outside this daily run, including project documentation, code quality checks, tools
run by hand, and quarterly reports.

## The first version: the funding calls of one source, each to a card and into a feed reader

- [x] **1. `docs: add README overview, decision log, bug history and architecture map`**
      Outside the run. The front page says what Fieldbook is, and `docs` gains this plan, the
      decision log, the bug history and the map of every file.
- [x] **2. `chore(hooks): run every hook from the project environment`**
      Outside the run, in the quality gate. Every check git runs by itself uses the copy of the tool
      the project installed, rather than fetching a second copy of its own, so no version number is
      written in the hook settings.
- [x] **3. `chore(hooks): run the whole quality gate from the pre-push hook`**
      Outside the run, in the quality gate. One read-only task holds the four checks, and sending code
      runs it over the whole project: linting, formatting checked, the strict type check and the
      tests. A value that cannot be what the code says it is stops here.
- [x] **4. `feat(fetch): fetch the open calls of the source on the watch list`**
      Fetch (ingestion). A plain text file names each source Fieldbook reads, its address and the
      words it searches for, and Fieldbook asks that source for the grant topics it has open or has
      announced, leaving out any whose closing date has already passed, and can bring back a call's
      web page.
- [x] **5. `feat(store): store each call once`**
      Store the raw (raw storage with provenance) and Identify (stable identifiers). Each call is
      written down once: its web page exactly as downloaded, and the source's record of it with
      every value as sent. Both go in the source's folder, and both are named by a code made from
      the call's identifier. One log records where each call came from, when it was collected, and
      whether it was saved or failed and why. It also records how each run ended for each source:
      successful, failed or nothing new. A call already saved is left alone, and one that
      failed is tried again by the next run. One command now runs the steps in order.
- [x] **6. `ci(schedule): run the command every morning`**
      Fetch (ingestion) and Publish (publishing). GitHub runs that command every morning and commits
      what it stored to the `data` branch, which holds the archive and shares no history with the
      code. It commits what was stored even when the run stopped with an error, and only when
      something has changed. This change also adds a rules file to that branch, which tells git to
      leave stored pages exactly as they arrived, and rewrites the branch's front page.
- [x] **7. `feat(models): define what a funding call is made of`**
      Validate (validation). One template names the fields of a card: the title, the type, the
      funder, the opening date, the deadline, the budget, the summary, who can apply and where, and
      the link. A call with no deadline stays open. Both dates, the budget, the summary, who can
      apply and where each carry a sentence beside the value, or for a date or the budget the
      source's own field written out as one line, so a person can check it. The template refuses a
      record that does not fit.
- [x] **8. `feat(extract): read one stored call into a call record`**
      Read the stated facts (extraction). The project's own code copies the title, the two dates and
      the budget from the source's own record, each date and the budget with its field written out
      as one line. A language model reads the stored call under fixed instructions. It names the
      type, the funder, the summary, who can apply and where, the last three each with the sentence
      it rests on. The code turns both into a record, which notes which instructions and which model
      read it. It was run by hand until item 10.
- [x] **9. `feat(validate): check each quote against the stored text`**
      Validate (validation). Every quoted sentence is looked for in the stored text, letter for
      letter, and the record marks each one found or not found. When a sentence is not found,
      or the model's answer cannot be used, the model is asked once more, with a message the code
      writes naming each problem. A sentence still not found stays on the record, marked. The code
      writes a note for it, and one for each problem and each empty field.
- [x] **10. `feat(serialize): write each new record as a card`**
      Write the card (serialisation), with the coordination that sits on top of the steps. The daily
      run now reads every stored call that has no card. One record becomes one Markdown file that
      GitHub shows as a page: the fields on top for machines, and each fact below them. The
      publisher's own sentence sits under the summary, who can apply and where, a line from the
      source's own record under the dates and the budget, and a warning under a sentence not
      found. The log gains a row for each call read, `card written` with its notes or `failed`
      with its reason. A call that has a card is not read again, and one whose reading failed is
      read again the next morning.
- [x] **11. `feat(publish): build the feed from the cards`**
      Publish (publishing). An RSS file is rebuilt from the cards each morning, one entry per card,
      so a new funding call arrives in a feed reader the day it is found. Each entry carries the title
      with the closing date, a link to the card, the summary, and the call's code as its identity.

## The second version: topics, more sources, more kinds of item, and what they show

- [x] **12. `feat(extract): log each model response`**
      Whenever the artificial intelligence reads a funding call, Fieldbook saves the model's exact,
      raw response directly into a log file before generating the final card. This gives us a
      permanent audit trail, allowing anyone to review the model's original words and verify how it
      arrived at each extracted fact.
- [x] **13. `feat(tags): tag cards with topics from the topic list`**
      We maintain a plain text list of relevant topics, classifying each topic as either primary
      (areas where our organisation actively works) or secondary (areas we simply monitor). Instead
      of relying on the artificial intelligence, Fieldbook's own code matched the labels the source
      put on each call against this list and attached the matching topics to its card, making it
      easy to group and filter cards by topic. Item 19 put the call's own words in place of the
      labels.
- [x] **14. `feat(sources): add a second source of calls`**
      Fieldbook adds a second funding website to its monitoring watch list after we manually verify
      that the website regularly publishes open calls. Any calls gathered from this new
      source are converted into standard cards, stored in the same archive directory, and published
      through the same RSS feed.
- [x] **15. `feat(validate): check each funder's name against the stored text`**
      The funder's name, as the model gave it, is looked for in the stored text with the same check
      as each quoted sentence, and the record marks it found or not found. A name not found stays on
      the card with a warning, and the log notes it; it is not sent back to the model. A funder
      given as empty shows "not stated", with a note.
- [x] **16. `feat(publish): keep the feed going past a card that cannot be read`**
      When the feed is built, a card that cannot be read is left out of it and gets a row in the
      log with its web address and the reason. The feed is built from the other cards, and the run
      finishes all its work before it reports the failure.
- [x] **17. `refactor(layers): arrange the code in its layers`**
      The code moves into two folders, one for each layer. The data layer gets each call, keeps a
      copy, and checks and sorts each fact; the presentation layer writes the card and the feed. The
      one command stays on top and runs as before, so nothing Fieldbook does changes.
- [x] **18. `fix(sources): read EITI calls at their new address`**
      EITI moved the pages of its calls to a new address, so Fieldbook refused every call on its
      list; the reader now accepts the calls at their new address and still refuses a link anywhere
      else.
- [x] **19. `feat(tags): set aside the calls outside CLI's field`**
      Before the artificial intelligence reads a funding call, Fieldbook's own code checks it
      against the topic list: the call's title and the title of the call it belongs to, and pairs of
      topic words standing close together in its description. A call that matches no topic is set
      aside with the reason in the log, gets no card and costs no request to the model. Measured on
      235 calls, 230 of them judged by hand, the check keeps 44, of which 38 are in CLI's field or
      borderline (86%), and finds 14 of the 15 in CLI's field.
- [x] **20. `feat(reports): collect reports as cards`**
      Once a week, Fieldbook reads the reports organisations publish about their own work: project
      results reports, evaluations, annual reports, and research or case studies. Each report in
      CLI's field becomes its own card in a dedicated folder, with the organisation that did the
      work and five details: who it was for, the method, the results, how long it ran, and where,
      each with its exact supporting sentence from the report. Reports are read from web pages,
      feeds, PDF files, Word documents and spreadsheets.
      A report's activity, the kind of work it describes, joins its card when Candid's full list of
      activities arrives.
- [x] **21. `feat(strategies): collect strategies`**
      Fieldbook collects the strategies organisations publish on their own sites, whether for the
      whole organisation, a country, a sector or a theme. Each strategy in CLI's field is kept as a
      record in a dedicated folder, for the quarterly map and the quarterly sector report.
- [x] **22. `feat(projects): collect funded projects`**
      Fieldbook collects the projects that the funders CLI watches publish openly to IATI, and
      each project in CLI's field is kept as a record in a dedicated folder. This brings in many
      funders, and the organisations doing the work, beyond the first sources of calls.
- [x] **23. `feat(events): collect events as cards`**
      Once a week, Fieldbook looks for conferences, workshops, webinars and hackathons related to
      CLI's work, on the pages that list events, on the pages of single events, and inside every call,
      report and strategy it holds, so they are known well in advance. Each event in CLI's field that
      has not yet ended becomes its own card in a dedicated folder. A call for papers is a call, and
      the calls' reading names it.
- [ ] **24. `feat(work): show the available work`**
      The first analysis reads the funding call cards and shows the work CLI could apply for.
- [ ] **25. `feat(map): write the quarterly map of the field`**
      Once every quarter, with no artificial intelligence, Fieldbook writes a page with two tables:
      the funders, what they fund and where, and the organisations doing the work, what they work on
      and where. Each row links to its sources. Only those active in the last 24 months are listed,
      and those new this quarter are marked. The news feed gets one entry for each page.
- [ ] **26. `feat(direction): generate the quarterly sector report`**
      Once every quarter, Fieldbook runs a completely offline script without using artificial
      intelligence. The code analyses the stored calls, reports, strategies and funded projects by
      funder and by topic, producing a quarterly summary with statistics and charts. This report
      highlights topics that attracted interest from three or more funders, shows which topics grew
      or declined compared to the previous quarter, and points to the quarterly map for the funders
      and organisations new this quarter.
- [ ] **27. `feat(networking): point out networking opportunities`**
      Once a week, Fieldbook reads the event cards and points out the events worth attending, well
      before each one takes place.
- [ ] **28. `feat(present): define what each analysis hands on`**
      Each analysis hands its result to the news feed and the dashboard in one agreed shape, with one
      rule: nothing is shown twice. Results point to the quarterly map instead of listing its funders
      and organisations again.
- [x] **29. `feat(dashboard): show the call and report cards`**
      One dashboard, at one address, shows the call cards, the report cards and the log. Every
      morning the daily run updates it, and GitHub Pages publishes it; the news feed carries the
      reports beside the calls.
- [ ] **30. `ci(runs): let the runs save one at a time`**
      Each run brings in the latest saved data before it saves its own, and no two runs save at the
      same time, so one run's results never stop another's.
- [ ] **31. `chore(types): state the type of every value`**
      The code check also refuses a value whose type is not stated, and the 69 places in the code
      without one are given their type.
- [ ] **32. `test(docs): check the public documents against the code`**
      A test reads the project's public documents and fails when the kinds, runs or instruction
      versions they list, or the files the architecture map lists, differ from the code's.
- [ ] **33. `feat(discover): suggest new funders to watch`**
      This introduces an on-demand tool that a person can run by hand. The script compares our
      existing archive against a public registry to find funding organisations we have not
      encountered yet. It produces a list of suggested funders along with an explanation for why
      each one might be relevant, without altering the active watch list automatically.
- [ ] **34. `docs: add a guide for adding a source`**
      A new, straightforward guide added to the project documentation explains step by step how to
      add a new source to the watch list, along with the specific quality checks to perform
      before adding it.
- [ ] **35. `refactor(searched): name where a sentence was searched in one place`**
      The words that say where a sentence was searched and not found, the call, the report, the
      event's page or the document an item was found in, are written once for every kind, and each
      reader and each card takes them from there.
- [ ] **36. `test(reports): refuse every request no reports test scripted`**
      Every reports test uses a stand-in that refuses a request no test scripted, as the tests say
      it does; one test's stand-in answers every request today.
- [ ] **37. `refactor(events): read the log once in an events run`**
      An events run reads the log once to know which editions have ended, rather than once for each
      edition it cards, so the run stays quick as the log grows.
- [ ] **38. `chore(gate): measure the branches the tests reach and limit complexity`**
      The quality gate also measures which branches the tests reach, with a floor it holds, and
      refuses a function that is too complex; the command's longest function is split to pass.

## Looking ahead: Ideas after version two

Future updates may focus on smarter filtering and a public interface. Ideas under consideration
include ranking grants by how closely they match our team's mission, creating a dedicated reader
view for project reports, automatically linking related past and present grants, enabling
concept-based semantic search, and launching a public web portal for anyone to browse our findings.
