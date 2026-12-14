# Decision log

How Fieldbook handles what it collects, organised by topic. Each entry documents a choice that
affects what the tool does, and records only what a reader could not work out from the code.

The first section, **Pending decisions**, lists choices that are open. Each one names the situation,
the question, what happens in the meantime and what that wait costs, and the technical detail of what
would unblock it, so a reader knows what is compromised. When a pending decision resolves it moves
into the section it belongs to as an ordinary entry, and the pending entry is deleted. Every change
that decides something adds its entry here, in the same pull request.

## 0. Pending decisions

### When are urgent calls floated to the top of the feed?

**Situation.** The feed carries every card it can read back, in the order of the cards' names: by
the day each call was found, then by title.

**Question.** When should a call that closes soon be ordered above one that closes later?

**Status quo.** No ordering by urgency. While the feed holds less than a screen of open calls,
ordering changes nothing a reader would notice. The cost is that once the feed is longer than a
screen, a call closing this week can sit below one closing in six months.

**Technical detail.** The feed is built with its entries in the order of the cards' names, and no
ordering by urgency. Ordering by urgency needs only the deadline, which every dated call carries.
Two other orders wait for this decision: a call CLI cannot apply for moved down the feed, and the
calls that state clearly the work, the pay and the deadline put first. Judging whether CLI can apply
means reading the sentence on who can apply by new rules, and a wrong judgement could bury a real
call.

### When does the reading step move to a paid model?

**Situation.** The reading step is the only part of the tool that uses a model, and like everything
else the tool uses, the model runs on a free tier.

**Question.** At what point is a paid model worth what it costs?

**Status quo.** The reading step uses Gemini 3.5 Flash-Lite on its free tier, the model its
instructions were tried on. The plan is a free tier model for every item, with nothing paid. The
condition for paying is that the model is shown to be what holds the tool back. The cost of waiting
is that a free tier's limits and terms can change without notice.

**Technical detail.** The reading step names its model in one place and every record notes which
model read it, so a move to a paid model changes one setting.

## 1. The goal

Keep CLI current with its own sector without anyone tending it. What arrives each week is read once
and lost, so the system is built around memory: everything collected is kept, and everything shown is
derived from what was kept.

## 2. The shape of a run

A run takes each item through seven steps, in order. Reach the sources on the watch list and bring
back what they published. Write down each item collected, once and whole, together with where it
came from. Give each item a stable name of its own. Read the facts the item states: copy those the
source gives in its own fields, give it the topics its source names and those its titles and
text show on the topic list, setting aside an item with none, and name the rest with a
language model. The model is asked once more when its answer
cannot be used or a sentence it quotes is not found. Check what was read against what was stored.
Write the card, or for a strategy or a funded project its record alone. Save them and, for calls, build the
feed. Each kind of item, calls, reports, strategies, funded projects or events, has its own run, and the command's first
word names it. A funded project from IATI has every fact copied from its record's fields, so no model reads it.

The code keeps these steps in two layers, with the command above both. The data layer does the first
five: it reaches the sources, keeps what they published, each under a stable name of its own, reads
and checks it, and holds the shape of each kind of item. The presentation layer writes the half of
each card for people and builds the feed, and the data layer's one writer saves them, with each
card's record half, which the data layer also reads back.

Three things stay apart inside every step: the data, declared in files a person can read; the
behaviour, plain functions that act on it; and the coordination, a single command that calls the
steps in order. The command decides what to skip and what to do when a step fails, and holds no rule
about the items themselves.

## 3. Sources

### Which sources are on the watch list, and how is each reached?

**Situation.** Fieldbook reads only the sources named on its watch list, and each had to publish
funding calls in a form a program can read.

**Decision.** Two sources of calls. The first is the EU Funding and Tenders Portal, reached through its public
search service, which answers in JSON. Fieldbook asks it, in English, for the grant topics that match
each search word, open or announced, and leaves out any call whose first closing date has passed, since
a call in two stages takes new applications only until its first. The
second is the consultancy opportunities page of the Extractive Industries Transparency Initiative
(EITI). Fieldbook reads the page's one list of current calls and takes every call on it. Each source
names its route on the watch list, `eu-search` or `eiti-page`, and the route picks the code that
reaches it. Each call's web page is fetched as the source serves it. A search that fails, or a list
that cannot be read, is that source's failed run: it is written in the log and printed, the next
source is searched, the saved calls are read and the feed is built, and the run ends with a failure.

**Rationale.** Of the sources on CLI's list, the portal is the one that serves open and announced
calls as data a program can read, each with its full text; most of the others publish news and
essays, or grants already given. Only grant topics are read for now, because the portal's other
kinds each need their own
design: EU aid calls keep their details in attached documents, and cascade calls share identifiers
with other calls. Announced calls are kept because an application takes months to prepare; each is
captured once, as it stood on the day it was saved, and not updated. Closed calls are left out by
their dates rather than by the portal's status, because the portal still marks some old calls as
open or forthcoming. A failed request is not tried again in the same run. The failures seen are the
portal redirecting a call's page to a page that no longer exists, and its search timing out and then
answering with an error. When asked again, the portal served the page normally, so the next run asks
again. A call whose page fails is skipped and written in the log of calls with the error. Its record
is not kept without its page, because the search sends the record again on the next run. The other
calls are saved, and the run ends with a failure. Nothing more is built for a failure until the log
shows what is needed. The page is kept whole, so the stored copy is the page itself and not a reading
of it. For this portal the page is a frame that the browser fills from the record, so the record
carries the text. What it gives up: a call published only in a language other than English is not
seen. A call whose page fails on every run until it closes is never saved.

EITI is on CLI's list of organisations to watch, and its page lists its current calls, each on a
page of its own that holds the call's text; it offers no feed and no data service. CLI counts any
opportunity it can act on as a call, so EITI's consultations, calls for views on its validations, are
kept with its calls for proposals. Each route is named for the site it reads, because EITI's reader
keys on EITI's own markup: a second site read from its page needs its own reader in code. A source
that fails is kept visible rather than skipped without notice, so while one source cannot be
reached, every morning ends with a failure and the other sources' calls still arrive. A fault of any
other kind in a source's reader stops the run, as a fault of any other kind on a call's page does;
none has been seen. Both are departures from the principle that a broken source is skipped quietly and
is never fatal. What it gives up: only EITI's current list is read, so a call it lists and takes down
between two mornings is not seen, and the document a call links to is not downloaded.

**Technical detail.** Each search word is its own search, because the portal's search mishandles
several phrases in one query. EITI's list is the page's one element marked `view-id-offers`, holding
calls or its own empty mark; a page with no such list or two of them, a list holding both calls and
its empty mark or neither, a call without exactly one title and a link under `/call-for-proposals/`,
a list page that is not UTF-8, or a refused request is that source's failed run, naming what was
found. An EITI call's identifier is its full address. An EITI call's deadline is the one date tag on
its page; a page with none, or more than one, fails its reading.

### Which reports are collected, and how is each source reached?

**Situation.** CLI wants to see who is active in its field, on what and where, and organisations say
that in the reports they publish about their own work. They publish them in many ways: as posts on a
WordPress site, in a feed, as links on a list page, or as single files.

**Decision.** A report source says `kind = "reports"` on the watch list, and only the weekly reports
run reads it, every Monday evening. Its route is one of four: a WordPress site's address, which gives
its posts with their labels and dates; a feed; a list page, whose links one level below a given path
are each one report; or a list of single links, each one file. The two dated routes take a first day,
and an item dated before it is left out; a link carries no date, so each new one is read once. The
first two sources are data.org's stories and data.org's reports, both through their WordPress address,
from 30 November 2024. A report has one of four types, named by the model: a project results report,
an evaluation, an annual report, or a research or case study. The model names six facts, each with its
sentence: the organisation that did the work, who it was for, the method, the results, how long it ran
and where. The weekly run also reads each call already held, once, for the reports it names.

**Rationale.** The first day is 24 months before a source's first run, the period in which the
quarterly map counts an organisation as active, and it never changes after that run. The run is set
for Monday evening because two runs that push to the `data` branch at once lose the work of the one
whose push is refused, and the morning run has started as late as 16:12 UTC. Each kind looks for its
items in every document already held as well as at its sources, so a call that names a report brings
it in; each call is read once for reports, because a reading costs a request and a call never changes
once saved. What it gives up: a
report found inside a call has no date, since the call gives none for it; a report named in two calls
can get a card from each, and each carries its call's link; and the linked PDF of a
data.org report is not read, since the page's own text is the report. A report card is carried into the
feed and onto the dashboard by the next calls run.

**Technical detail.** A downloaded file's kind is told by its first bytes, never by its address or its
label, because the records of one publisher label 125 new Word files with the old format's name. A PDF
is read with PDFium, which found 5 of 5 sentences in a data.org PDF where another reader found 1,
because that PDF's font writes a space before every full stop. A Word file is read by its paragraphs
and then its table cells, and a spreadsheet by every filled cell, as the values last saved in it. An
old Word or Excel file is not read: reading it would need a library of its own, and each one is a
failed row naming the format, so the log shows how often one is met. A file that cannot be read, a
PDF with no text, which is how a scanned one reads, and a packed file that holds neither a Word
document nor a workbook are failed rows with the reason, and the run carries on. A page or file over
100 MiB, the largest file GitHub keeps, is a failed row naming its size, and the run carries on. A single link
with no title written for it on the watch list takes its page's or file's own title when it is saved, or is named
by its address; a feed entry with no title and a list page's link with no words do the same. A file listed by its
address is read where its site forwards that address. When the four strategy files were first fetched, two sites
forwarded theirs: the Hewlett Foundation's, to say its file had moved for good, and Publish What You Fund's
download page, to the file itself. The Hewlett Foundation's link is now its file's new address. Every other page
is still read at the address its source gave, and a forward fails it, as a call's page does when the portal
forwards it.

### Which strategies are collected, and how is each source reached?

**Situation.** A strategy says where an organisation means to work in the years ahead, so it shows
where the field is heading before any call or report does. An organisation publishes one every few
years, as a file or a page on its own site.

**Decision.** A strategy source says `kind = "strategies"` on the watch list, and only the weekly
strategies run reads it, every Tuesday evening. It uses the reports' four routes. The first four
sources are single links, one file each: the strategies of IDRC, TAI, the Hewlett Foundation and
Publish What You Fund. Each link carries its title, written by hand, and the record takes that title. TAI's
entry names the topics governance and accountability. A strategy has one of four types, named by the
model: institutional, country, sector or thematic. The model names the organisation, the period, as a
first and a last year with the sentence that states them, and seven facts, each with its sentence:
what it aims to achieve, what it will work on, where, for whom, how, with whom and what changed since
the last one. Each year may be empty on its own, marked not stated, as any other fact may. The weekly
run also reads each call and each report already held, once, for the strategies it names.

**Rationale.** A new strategy is rare, so each is added as a link when it is published, and no list page
is read for it. None of the four files holds its real title: one holds "Layout 1", the name its design
program left, one a template's name, and two hold none, so a title taken from the file would mislead.
TAI renamed itself the Trust, Accountability, and Inclusion Collaborative in 2023, and its framework
speaks of participatory governance, a phrase the topic list does not hold, so the topic check gives
it no topic; its entry names the two topics of its work, as EITI's entry names its own. The Hewlett
Foundation's site also gives its strategies through a WordPress address, but its robots rules refuse
every address with a query, which paging that address needs, so its strategy is a single link. A
strategy can state only its last year, as IDRC's Strategy 2030 does, so a year it does not state is
left empty and the year it states is kept. The run is set for Tuesday so that no two weekly runs push
to the `data` branch on the same day. What it gives up: a strategy the four sites publish next is read
only once its link is added. Strategies are not in the feed.

### Which funded projects are collected, and how is each funder reached?

**Situation.** CLI wants to see who funds work in its field, on what and where. Many funders publish every
project they pay for to the International Aid Transparency Initiative (IATI), an open register, in files that
follow IATI's own standard. A project's title, descriptions, status, dates, places, sectors, organisations and
money are fields of its record there.

**Decision.** A funder source says `how = "iati-bulk"` on the watch list, and only the weekly projects run
reads it, every Wednesday evening. The first seven are the watched funders that publish to IATI: the Gates
Foundation, IDRC, the Hewlett Foundation, Luminate, Hivos, IREX, and Transparency International, its secretariat
and four of its chapters. Each run reads IATI's list of open files, then each funder's files. A project is taken
when its reporting organisation is one of the funder's references and it is in implementation, finalisation or
closed (status 2, 3 or 4); when its actual end, else its planned end, is no more than 24 months before the run's
day, or it gives no end; and when its title, a description or a sector's label holds a phrase of
the topic list, matched as the topic check matches it, or it carries one of the funder's sector codes in the
five-digit sector code list, the one a sector is in when it names none. An end that cannot be read as a date does
not leave the project out, and its record's reading fails it. Each funder's codes are 15153 (media and free flow
of information) and 15113 (anti-corruption organisations and institutions). Each project taken is stored as its
record before it is checked. No model reads a project from IATI: the code copies every fact from its record's
fields and checks it against the topic list by a rule of its own. A project that gives no end is placed by its
actual start, else its planned start; one that started before the 24 months, or gives no start, gets no record: its
row says `no date stated`, with the reason. A project in CLI's field is kept as a record
with no card, graded sure or likely. The results and evaluations a project links that IATI does not declare a
picture are saved as reports, which the reports run reads. The weekly run also reads each call, report and strategy
already held, once, for the projects it names.

**Rationale.** IATI publishes its files openly, so no account, key or new library is needed: Python's own XML
reader reads them. Projects are chosen by funder, not by sector, because the sector codes of CLI's field kept 4
of 3,453 projects of the Hewlett Foundation, Luminate and Hivos. Measured on the funders' downloaded files, the
phrases and the two codes leave out none that the topic check keeps, and each of the two codes finds projects the
check keeps that no phrase finds. On the files of 4 December 2026 they take 890 projects, of which the check
keeps 565; 551 of them are kept as records, and the other 14 give no end and started in 2017 or 2019. The 24
months are the
period in which the quarterly map counts an organisation as active, as for reports, and a project that gives no
actual end is dated by its planned end. A project that gives no end and started within the 24 months ended within
them, since a project ends after it starts, so it is kept, whatever its status. One that started before them, or
gives no start, cannot be placed in the 24 months, so it is left out, and its row in the log says why, as an event
with no date is. A project's facts are fields, so copying them cannot misread them, as a
call's dates and budget are copied. The rule for projects was measured on 1,034 projects of these funders, judged
by hand as in CLI's field, borderline, or not. On the last 150, judged before any score was run, it keeps 110, of
which 106 are in the field or borderline (96.4%): 95 of the 96 it grades sure, and 11 of the 14 it grades likely.
Nothing is dropped by the grade. A project is a record, not a card, because the quarterly map reads it and no one
reads it as a card. The results and evaluations a project links that IATI does not declare a picture are its own
reports; the other documents projects
link are general pages, such as the same 17 web pages the Gates Foundation links to every project. A report saved
from a funder is read by the reports run and not for projects, since reading a project's own results for projects
would find that project a second time. The run is set for Wednesday so that no two weekly runs push to the `data`
branch on the same day. What it gives up: four watched funders, Ford, Open Society, Carnegie and MacArthur,
publish nothing to IATI, and their grants pages are refused, by the site or by its robots rules, so their projects
are not collected. A project that no phrase and neither code chooses has no copy and no row. A record is never
updated: it keeps the status of the day the project was read. Each week the whole of each funder's files is
downloaded again, about 240 MB.

**Technical detail.** IATI's list of files is `https://bulk-data.iatistandard.org/datasets-minimal`; it gives
each file's publisher's short name and the address of IATI's own copy. A file IATI holds no copy of is not read,
and its funder's row names it; a short name of the funder under which IATI lists no file fails its funder's row.
A funder's files are read in the order of their names. Of the copies of one identifier in the files read, the one its
publisher updated last is kept, by its own update time, and of copies updated at the same time, the first:
Transparency International Bangladesh gives one project in 55 of its files, each quarter's file with that
quarter's dates, and the first file by name holds a copy from 2021; Hivos gives two of its projects twice in one
file. A file that fails to download or to read makes its funder's row failed, with the file and its error, and
the projects of its other files are still taken. A project's stored copy is its part of the file as Python's
writer writes it out, kept as bytes, with a carriage return in a text written as its reference, since the writer
leaves it as it is and a reader takes it for a line feed: its layout may differ from the file's, its content does
not, as measured on all 18,424 projects of the funders' files, 31 of which hold a carriage return. Its identifier
is its IATI identifier, and its link is its public page on IATI's datastore, which needs no
key. Where a fact is given in several languages the English one is taken, a description given as the word "None"
has no entry, an organisation's reference given as "null" has none, an organisation given twice is one with every
role it is given, a value with no currency of its own takes the project's, and a budget is copied only for a project
with no outgoing commitment. A code the reading does not know, a linked document's category among them, fails the
record, with its row. So do a value or a percentage that is not a number, a place or a sector with no code, and a
linked document with no address or category, each naming the part it stands in. A linked Google Drive file or Sheet is downloaded through Google's download or export address, and a download that
fails, the file too large to keep among them, is written in the log with the project that links it, and tried again
on the next run. A project found in a held document has no grade, since the grade was measured on IATI's records
only.

### Which events are collected, and how is each source reached?

**Situation.** CLI wants to know well in advance the gatherings of its field, where it can meet the organisations
it works with or take part itself. An event is a gathering with a set date, in person, online or both, that people
outside its organiser can attend or take part in. Some organisations list their events on one page; a conference
often has a site of its own, which shows its next edition at the same address every year.

**Decision.** An event source is marked for events on the watch list, a list of events by `kind = "events"` and a
page that shows one event at a time by its route alone. Only the weekly events run reads it, every Thursday
evening. Two lists of events, EITI's and the Open Government Partnership's, use the reports' list page route, with
the path `/events/`. Six pages that each show one event at a time use the one-event route: the International
Anti-Corruption Conference, the Global Investigative Journalism Conference, the Mozilla Festival, State of the Map,
TICTeC and Dataharvest, each with the event's name written on the watch list. State of the Map's entry names the
topics geospatial and open data. An event has one of four types, named by the model: conference, workshop or
training, webinar or talk, a report launch included, or hackathon. The model also names how it is held, online, in
person or mixed, and seven facts, each with its sentence: its start, its end, its place, its organiser, the last
day to register, the last day to propose a session and a summary. A page that states no start date gives no event
yet, and an event whose last day, its end or else its start, has passed when it is read is left out; neither gets a
card, and each gets a row saying why. A call for papers is a call, with its own type among the calls' types, and
the gathering it leads to, when there is one, is an event. The weekly run also reads each call, report and strategy
already held, once, for the events it names. IATI's project records are not read for events.

**Rationale.** A list gives each event its own address, so each event is read once. A conference's own site keeps
one address for every edition, so its page is fetched every week and named by a code of its visible words: a page
whose words have not changed is not read again, and one whose words changed is read again, for its next edition.
Each edition's card is keyed by the page's address and the edition's start date, so a page read again for the same
edition gets no second card. A page's own title is its site's name, so the event's name is written on the watch
list. The events are those CLI named to watch, with TICTeC; the EITI Global Conference and the Open Government
Partnership Summit are on their organisations' lists, and Dataharvest's site shows its one event, not a list. The
Digital Rights Asia Pacific Assembly is not read, since its pages refuse the request. None of these pages gives an
event's facts as data, so each page is read by the model. State of the Map's page lists only each edition's place
and dates, so its two topics are named on the watch list, as EITI's entry names its own. An event that has passed
is left out as a closed call is, since no one can still take part. A call for papers is a call, because four of
nine real calls for papers in CLI's field, read in November 2026, lead to a journal and no gathering, and an item is
one kind, never two. IATI's records name grants for gatherings, such as convenings, not dated events, and each would
cost up to two requests of the model's daily allowance. The run is set for Thursday so that no two weekly runs push
to the `data` branch on the same day. What it gives up: an event that no watched list or page shows, and that no
held document names, is not collected. Events are not in the feed.

## 4. Storage

### Where does everything the tool collects live?

**Situation.** The system has to keep every item it collects, for years, on free services, and stay
readable without specialist tools.

**Decision.** Plain files in this repository. Each source has a folder, which holds every item's web
page or file and, where the source gives one, its record of it, or for a funded project its record alone, and
each kind has one folder holding a card for each item read, or for a strategy or a funded project its record
alone; the funded projects' folder holds one folder for each source. One log beside the folders has a row for
each item the run tried, for each answer the model gave while reading an item, for each request the model
service turned away for too many requests and each reply with no text, and for each item it checked: set
aside, card written, record written or failed, or, for an event that gets no card or a funded project that
gets no record, why. A call, a report or a strategy read once more for a later kind has its own rows, each
naming the kind, and so does each item found in it. It also has a row for each source, saying how the run
ended for it, a row for each card left out of the feed, and on every calls run a row for each report whose
format cannot be told. No server, no database engine, no committed
index. The cards and the records are derived from the stored files and kept beside them, because a reading
costs a request to the model and may not come out the same twice; a funded project's record from IATI costs
no request, and is kept for the quarterly map to read. The answer each card was made from (the second answer
when it can be used, otherwise the first; for an item found in a document already held, that document's
answer for the item's kind) is kept in the log, so a card can be checked against it, or made again from what
was stored for the item and that answer while the instructions, the model, the topic list, the topics its
source names and the way the text is made stay the same. The feed is rebuilt from the cards on every run that
reaches its end, and kept beside them so a feed reader can fetch it. Nothing else derived is kept.

**Rationale.** The history of the repository becomes the audit log, its permissions become the
access control, and nothing in it can be withdrawn by a supplier. The log is one table,
written as it happens: where each call came from, when it was collected, whether it was saved and,
once read, each answer the model gave and whether its card was written. It takes the place of a note
beside each call. It is not a derived index. Each answer is a row of its own, written the moment it
arrives, before the reading judges it: the word `first answer` or `second answer`, and the answer
exactly as the model sent it, in the last column. A request turned away for too many requests and a
reply with no text each have a row of their own, `turned away` or `no text`, with the reason. A
reading that then fails keeps its answers too. A
person can read the model's own reasoning behind each fact, or why a reading failed. An answer is the
model's own output, which cannot be made again, so keeping it is not keeping a copy of derived data.
The identifier, title and link the log repeats are taken from what the source sent when a row is
written, and never updated. A source's row holds its search address as the link, and the row of a
card left out of the feed holds the card's web address. The run's row for a source holds one of
three words:
`successful`, `failed` or `nothing new`. It also holds the numbers the run counted: how many calls
were fetched, how many were new and how many failed. When the source itself could not be read, the
row holds the error. The store writes it once, when the run is done with that source, and never
updates it. The log is never rebuilt from the files. A call's files are named by a code made from
its identifier, not by the identifier itself. Some identifiers cannot be file names (web addresses,
or names that carry slashes), and a name cannot change once a call is saved. The log pairs each code
with the call's identifier, title and link, so a person can find a call's files there. What plain
files give up is querying: there is no way to ask the store a question except by reading files,
which is why searching the whole archive belongs to a separate page that reads the same files. A row
for every finished run gives up one thing. The log grows on a day that brought no new call, so the
archive's history does not show by itself which days brought one. The numbers in the run's row show
it. Keeping every answer gives up two things. The log grows faster: with answers of the length seen
so far, it passes 512 KB, the size up to which GitHub shows a file as a table, about a month after
the daily reading starts. And the file the run reads to know which calls are stored also carries the
answers.

**Technical detail.** Collected items, cards and the feed live on the `data` branch, which shares no
history with the code. One module of the data layer writes everything under the data folder, the
cards and the feed included, and owns every path there.

### Is a page read before or after it is stored?

**Situation.** The one uncertain step is reading a funder's page. If reading and collecting happen
together, a change to the reading means going back to the source, and the source may have changed or
gone.

**Decision.** Write what a source served to disk before the reading step sees it: the call's web
page, exactly as downloaded, and, where the source gives one, its record of the call, every value as
sent. Every later
step works from that copy. The log holds where each call came from, its link and the time it was
collected.

**Rationale.** Any step can be run again over the same text, a card can be checked against what was
really served, and once a call is saved its page is never asked for again. What it gives up is
space, and it means the stored copy may hold contact details that a page published. Those stay in
the copy, where they are useful for applying, and never appear on a card.

**Technical detail.** An item's files are written first and its row in the log last, and an item
counts as stored once it has its kind's saved row, `saved` for a call, `report saved` for a
report, `strategy saved` for a strategy, `project saved` for a funded project and `event saved` for an event,
so one kind's run never takes another's items; a report a funded project links has the `report saved` row, so
the reports run reads it. A run that stops partway therefore never leaves a call marked as saved with a file
missing, and the next run does that call again. A run stores a call only when it has no `saved` row, and checks
and reads it only when it has neither a card nor a `set aside` row. So a run with nothing new, nothing failing
and nothing left to read rewrites nothing but the feed, which comes out byte for byte the same. It adds the
run's row for each source, and every other stored byte stays as it was. BUG-002 in the bug history is where
that rule came from. A call that keeps failing adds its rows each run: the answers the model gave, if any, then
its failed row. That is deliberate: recording each try, and how each run ended, is what the log is for. The
fetch may leave out a whole call, by its identifier or its closing date, but never changes one: each saved call
is stored whole, as the source served it. The record is its own file because, for the EU portal, the page holds
none of the call's text. It is not kept inside the log. An EITI call keeps its page alone, because its page
holds its text. A saved call is read from what was stored for it: its record when it has one, otherwise its
page. With one source read from its page, a page alone means EITI's reading; a second such source would need
its route stored with each call. A report's record is stored under the name of its form, a WordPress item or a
feed entry, so its reading needs no route. The records of 33 calls came to 1.2 MB, and GitHub shows a log as a
table only up to 512 KB. An answer is about 4 KB, against about 43 KB for a record, which is why the answers
are kept in the log and the records are not. Three rare cases of an answer, none seen, show in the log this
way. An answer longer than 131,072 characters, the most the log's reader takes in one value, is written whole;
its reading ends as usual, and every later run then stops when it reads the log, before collecting anything,
until the code changes. A reply with no text at all is written in the log as `no text`, with which part of the
reply was missing, and leaves an empty `first answer` or `second answer` row; an empty first answer, like any
answer that cannot be used, is asked once more, and when neither answer can be used the reading is logged as
failed and the run goes on. An answer holding a character that cannot be written as UTF-8 text is not written,
and the reading is logged as failed with that error.

### What does a card hold, and how is it named?

**Situation.** A card has two readers: a person on github.com, and the code that reads cards back.

**Decision.** A card is one Markdown file. On top, between two `---` lines, sits the record, one
field per line, each value written in JSON. A field that holds a sentence is written over several
lines, its parts indented under it, and so is the funder's name with its mark. The record also holds
the call's topics, each with its mark, which the half for people leaves out. Below is the half for
people: the title, then each fact. The publisher's own sentence sits under the summary, who can
apply and where, and the source's own line under the dates and the budget. A sentence or a funder's
name not found has a warning under it, and an empty field says "not stated". The link and the
model and instructions that read it come last. A report's card holds its title, its type and the
day it was posted, then its six facts, each with its sentence. An event's card holds its title, its type and
how it is held, then its four dates, its place, its organiser and its summary, each with its sentence. A strategy
has no card: it is read for the quarterly map and the quarterly sector report, never by CLI as a card, so its file
holds its record alone, with its type, its organisation, its period and its seven facts, each with its sentence. A
funded project has no card either, for the quarterly map: its file holds its record alone, from IATI the facts its
record gives, its title and status as they are and each other fact with its field written out as one plain line, its
grade and its topics, or from a document already held the facts the model names, each with its sentence. A card or a
record is named by the day the item was saved, its title made into a short name, and the first ten characters of the
item's code; an item found in a document already held is named by the day of that reading, and an edition of a page
that shows one event at a time by the code of the page's address and the edition's start date. Each kind's cards, or
records, sit in one folder, and a funded project's record in its source's folder inside it, and an item with its
card or record is never read again.

**Rationale.** The block on top is what GitHub shows as a table and what the code reads back.
Written in JSON, a colon or a quotation mark in a value cannot break it. The day saved puts the
cards in the order the calls were found. The title gives a name a person can recognise, and the code
keeps two calls with the same title apart. What it gives up: a card is never updated. A call changed
at its source keeps the card of the day it was read, as its stored copy keeps the page of the day it
was saved.

**Technical detail.** Each fact and its line are set apart by a blank line, because github.com joins
lines that touch and takes a line after a quote into the quote. A card counts as written once its
file exists, and its row in the log follows it. Only small letters, digits and hyphens reach a
card's name.

### How is the feed built?

**Situation.** A feed reader collects a feed by itself, and shows as new any entry it has not seen
before.

**Decision.** One RSS 2.0 file, `data/feed.xml`, rebuilt on each calls run from every call card and
report card it can read back, with one entry per card, calls first, each kind in the order of its cards'
names. A call's entry holds the title and the closing date, a link to the card on github.com, the summary, a category for each of the call's
topics and for each mark they carry, primary before secondary, and the call's code as its identity.
A report's entry holds the title and the day it was published, the link to its card, a summary from
three of its facts, the organisation, who it was for and the results, its categories as a call's are,
and the report's code as its identity.
The feed holds no date of the build, and no entry is marked closed. A reader fetches it from its raw
address on the `data` branch. A card that cannot be read back is left out of the feed and gets a row
in the log, `left out of the feed`, with the card's web address and the reason. The feed is built
from the other cards, and the run ends with a failure once its work is done.

**Rationale.** With no date of the build and a fixed order, the same cards give the same file, so a
morning with no new card changes nothing. The code never changes, so a reader shows each call once.
If a reader refuses the raw address, GitHub's own page hosting can serve the same file. What it
gives up: a closed call stays in the feed, and urgent calls are not floated to the top. An entry
shows the summary without its sentence or its warning; the card it links to shows both. One card
that cannot be read back no longer costs the whole feed. The card is not repaired or rewritten, so
it stays out, and its row is written again, on every run until it is fixed by hand.

**Technical detail.** The feed is built last, so a run stopped by an error leaves it as it was until
the next run that reaches its end. Python's own XML tree writer writes the file. The project's
checker refuses that module by name, because its readers are unsafe on XML from outside; one line
allows it in the module that only writes. IATI's project files are XML from outside, and Python's own
reader reads them in the one module that reads them: its engine, from version 2.7.2, reads no entity
from outside the file and stops one that multiplies the text past its limit (Python's own page on XML
security names that version), and the run checks it before it reads a file. The checker's refusal is
lifted in that module too.

### Where is the dashboard built, and where does it live?

**Situation.** The cards are plain files with a stable shape, which a page can read directly, and the
log holds every try, every failure and every item set aside. Browsing the cards as folders on github.com
means knowing roughly where to look.

**Decision.** Each calls run builds one HTML page, after the feed, from every call card and report card
it can read back and from every row of the log, its own rows included. It writes the page in `site/`,
beside the data folder and never under it, and GitHub Pages publishes it from the run itself. The page
is not committed to either branch. It shows four views, an overview, the calls, the reports and the
log; each card opens in place with each fact, its sentence and its warning, and each log row has its
reason. A card the run cannot read back is left out of the page as it is left out of the feed.

**Rationale.** The page is built from the cards and the log, so keeping it would keep a second copy of
what the `data` branch already holds. Built at each run, it is never older than the last run. Each
fact, with its label, its sentence and its warning, comes from the code that writes the cards, so the
page and the card say the same words. The Python code decides every word, label, number, order and group
the page shows, and the choices each filter offers, so each word has one place; a test reads the script
and fails when it uses a name the data does not hold. Because the page holds no date of the build, the
script decides what depends on the reader's own day: a call's state, the days to its deadline, the
deadline filter's counts, and whether a report is new and how long ago it was published. That logic runs
in a test: the page's script is run with Node, pinned exactly in the development tools (it was already
locked as a part of the type checker), on a fixed day, against a small stand-in for the page's elements
written in the test. No browser and no other package is needed. What it gives up: an older version of the page is not kept, and a run that stops before its end
leaves the last published page in place. Strategies, funded projects and events are not on it.

A report card keeps the instructions word it was written with, and the code keeps every such word ever
written, so a card written by an older version is shown on the page and in the feed as written, with
the warnings its own version gave. A card with a word the code has never written cannot be read back,
and is left out with its row, as any other such card is.

The page holds every row of the log, so it grows with the log; its size is the measure to watch as the
log grows.

**Technical detail.** The data travels in one JSON block inside the page, with every `<` written as its
escape, so no text from a card or the log can end the script. The page holds no date of the build, so
each call comes with the days it opens and closes, and the script picks open, forthcoming or closed by
the reader's own day; a deadline's own day is still open, as the fetch keeps a given day. Each status
the log can hold belongs to one group, errors, results, set aside or other, and a status in no group
stops the build with the status named, so a new status cannot pass unseen. A link from a source is
clickable only when it is http or https.

A report shows the format of the copy its text was read from: its own, or that of the document it was
found in, which for an EU call is the portal's record of the call. When the format cannot be told,
because no saved row names that copy or its saved copies are of more than one kind, the page says it is
not stated and every calls run that meets the report writes a `no format stated` row with the reason,
so the reader sees why and the run goes on. Two meanings given to one word stop the build with the word named;
a topic a card keeps that is no longer on the list is shown by its key, which is such a word.

The daily run hands the page to GitHub Pages only after the step that commits the data succeeds, so
the page never shows what the `data` branch lacks. A second job then publishes it. The first job reads
text from outside sources and holds the model's key, so it keeps only the right to push the data; the
second job alone holds the rights Pages needs, and runs no code of the project's. The repository's Pages
source must be set to GitHub Actions. A run by hand writes the page in `site/` beside whichever data
folder it is given.

## 5. Reading with a model

### How many steps use a language model?

**Situation.** Turning a page of prose into fields needs judgement that plain rules cannot supply.
Everything else the system does is mechanical.

**Decision.** One step uses a language model: the reading. It asks the model once, and once more
when the answer cannot be used or a sentence it quotes is not in the stored text. Reading a document
already held for the reports, strategies, funded projects or events it names is the same step: one reading, at most
two answers, one command line for each item found. A funded project from IATI is not read by the model. No agent
framework, and no model anywhere else, including the tagging of cards and the quarterly reading.

**Rationale.** One step with at most two answers is cheap and easy to reason about, and every other
step then gives the same answer every time it runs. The second try is the same conversation: the
instructions and the text, the model's first answer, and a message the code writes naming each
problem and its rule. The message holds no text of the call, so the model's job does not change: it
answers the same instructions again. What it gives up is convenience: the places where a model would
be quicker, such as sorting items into topics, are done by rules instead.

**Technical detail.** The first request sends one stored item as plain text under fixed
instructions, kept in their own file and versioned, and the record notes which version and which
model read it. A request the model service turns away for too many requests is written in the log
as `turned away`, with the reason, and sent once more after one full minute, since the free service
counts requests by the minute: both strategies trials were turned away at the 16th request, far
under the size allowed, on a day whose allowance was not spent. It is sent only once more, since a
refusal after a full minute is a limit longer than a minute, such as the day's. Turned away again,
or for any other reason, it is raised as it is. A request that fails in a run is written in the log
as a failed reading, and the item is read again the next run. Nothing else tries a failed request
again within a run; that is brought back once the log shows readings lost to a dropped connection.
A text that holds the line closing it, or a command line, is a failed reading, with no request.

### When is the key for the reading step set?

**Situation.** The reading step sends the text of a stored item to a language model, and that
request needs a key.

**Decision.** The key is saved as a repository secret only after the reading gives each card its
topics and checks the funder's name.

**Rationale.** A card is never updated, and a card without its topics or without the funder's mark
cannot be read back, so one such card would be left out of the feed on every later run. What it
gives up: until the secret is saved, every reading in a run fails and is written in the
log, and the run ends with a failure. Collecting and storing go on.

**Technical detail.** The key is never written into a file of this repository. Each run's workflow
hands it to the command from the secret `GEMINI_API_KEY`, in the step that runs the command, and
nowhere else.

### What has to travel with a value read from a page?

**Situation.** A model can produce a plausible fact that the page never stated, and a wrong deadline
on a funding card is worse than no card at all.

**Decision.** Each value read from the prose travels with the sentence it was read from, and that
sentence is looked for in the stored copy. The funder's name has no sentence, so the name itself is
looked for the same way. A sentence that cannot be found goes back to the model once. If it is still
not found, it stays with its value, marked as not found, and is never repaired. A name that cannot
be found stays as given, marked, and does not go back to the model. A date or the budget that the
source gives in a labelled field is copied rather than read, and its sentence is that field written
out as one line.

**Rationale.** It makes a card checkable in seconds by a person who has never seen the tool. What it
gives up: the title, the type and the link are taken as given, because they are not read out of a
sentence; the type is one word from a fixed list. The check shows whether a sentence, or the
funder's name, is in the stored copy. It cannot show that the sentence supports the value beside
it, or that the call names that party as the one offering it.

No check yet requires a figure in the budget to appear in the budget's own sentence. A check of that
kind, tried in earlier work, refused honest summaries on real pages, and the only fault it ever caught
had been typed in by hand. It returns, in that narrow form, once a card is seen whose budget states a
figure its sentence does not. Where the source gives the budget in a field, the budget and its line
are written together from that field.

**Technical detail.** The comparison is made after whitespace is collapsed, against the text taken
from the stored copy rather than the live page, so a page edited after collection cannot change the
result.

### What happens when the reading meets a fault?

**Situation.** A model can quote a sentence that is not in the stored text, write an answer the code
cannot read, or leave a field empty. Refusing such a record would hide the fault: nothing would
reach the card, and nobody would see what went wrong.

**Decision.** A fault is marked and noted, never hidden by refusing the record. A sentence not found
after the second try stays on the record, marked as not found, and so does a funder's name not
found. The reading writes a note for each problem in either answer and for each sentence and name
not found. Each empty field among the funder, who can apply and where, each empty fact of a report,
a strategy, an event or a funded project found in a document already held, how an event is held when the answer
leaves it out, and each year of a strategy's period left
empty, gets a note saying what the answer did: the model marked it not stated, did not mention it, or, for the
funder, gave no name. A funded project's record from IATI, which no model reads, has notes of its own: its
grade, each five-digit sector code the kept sector list does not name, and each of these facts its record does
not state: a description, a description's type, a place, an organisation's name, a commitment, a budget's kind
and a budget's status. An opening date or a budget that the source's page has no field for gets a note saying so. A
call whose record has no description is read from its conditions alone, and gets a note saying
so. Five faults make no record. Two are an answer that cannot be used on either try and a request
the model service turns away again after its one more try, or turns away for another reason; the
error names the problems of each answer already received. The third is an EITI call page that cannot
be read, which fails its reading before any request, as the sources entry says. The fourth is a text
holding the line closing it or a command line, a failed reading with no request. The fifth is a report a
project links whose category in IATI's record is of another kind, which fails that report.

**Rationale.** A marked fault can be seen and judged by the person reading the card; a refused
record cannot. A name not found is not sent back to the model, so the model's job stays the one
reading; the warning lets the person reading the card judge the name. What it gives up: a card can
carry a sentence the source never wrote, or a funder's name it never gave, with its warning beside
it. The notes say only what the code saw, never why the model chose it; the model's answer, kept in
the log, shows its own reasoning beside its choice.

**Technical detail.** Each sentence, and the funder's name, carries a mark, `found`, and a quote
with no words is never found. The notes are
plain lines written by the code. Each problem note names the answer it came from, first or second,
so a fault the second answer put right reads differently from one kept on the record.

### How does a card hold the dates of a call?

**Situation.** A funding call opens on one date and closes on another, its deadline. Some calls have
no deadline and stay open. A reader has to tell a call that has not opened yet from one that takes
applications now.

**Decision.** A card holds one opening date and one deadline. The opening date is empty when the
source gives none, and the deadline is empty when the call stays open. Each of the two dates carries
a sentence beside it. A call in two stages keeps its first deadline, and the line beside it names
both stages with their dates.

**Rationale.** With one deadline that may be empty, every card says exactly one of two things: the
call closes on a date, or it stays open. What it gives up: only the sentence says in what way a call
stays open, and a call with several deadlines keeps one of them as its date. The opening date
carries a sentence for the same reason as the deadline: a person can check each date against its
sentence.

**Technical detail.** The deadline and its sentence are one block that every card has. A second
block holds the opening date and its sentence. Every card names that block too, and leaves the whole
block empty when the source gives no opening date.

### Which facts are copied from the source, and which does the model name?

**Situation.** The EU portal gives each call's title, opening date, deadlines and budget in labelled
fields of its own record, and states them in a sentence only now and then: of 33 calls the portal
served, the prose states an opening date in 5, a deadline in 6 and the call's own budget in none.
In trials, a model asked to name these facts copied them wrongly or wrote flags its instructions
never offered. EITI's list gives each call's title, and its page gives the call's closing date in
one date tag; neither gives an opening date or a budget.

**Decision.** The code copies the title, the two dates and the budget from the record's fields, and
writes each date and the budget out as one plain line that serves as its sentence. The model names
the rest: the type, the funder, the summary, who can apply and where. Where the prose also states a
date, the field's value and line are kept. The budget names the call's whole amount, then in
brackets what one winning project can get, with the euro sign after each amount. Where the topics
of one call share one amount, the portal gives each topic's line the whole of it, and the budget
says it is shared and by how many topics. For an EITI call the title comes from its list and the
deadline from its page, and the opening date and the budget are written as not stated and left
empty. A funded project from IATI has every fact copied from its record's fields, its title and status as
they are and each other fact with its field written out as one plain line, and none named by the model.

**Rationale.** A fact the source already gives in a field needs no judgement, so copying it cannot
misread it. What it gives up: where the prose and the field disagree, the card shows the field and
says nothing of the prose. The euro sign is not in the stored record: the portal's own page prints
it beside each amount.

**Technical detail.** The four lines come first in the text the model reads. Those that carry a
sentence, the two dates and the budget, or for a call read from its page the deadline alone, are
checked like any other sentence, and are always found. For a call read from its page, the four lines
are followed by all the page's visible text, its menus included, and not the contents of its scripts
and styles.

### How does a card get its topics?

**Situation.** CLI keeps its own list of topics, each marked primary, a field it works in to win
revenue, or secondary, one it watches for intelligence, so that the feed can be filtered by them.
The EU portal's search words bring back many calls outside CLI's field, each of which would cost a
request to the model and add a card no one at CLI needs.

**Decision.** Before any request to the model, the code checks each item against the topic list and
gives it its topics, by the same rule for calls, reports, strategies and events, and by a rule of its own for a
funded project from IATI. A report's or a strategy's titles are its title and its labels, and its description
is its own text; an event's title is its name and its description its page's words; a report, a strategy, a
funded project or an event found in a document already held is checked on its
title and the sentences quoted for it. The rule for a call follows. A call gets every topic its source names
on the watch list; every topic whose name, or one of the words listed with it, appears as a whole phrase in
the call's title or the title of the call it belongs to; and the topics of two different phrases standing
within ten words of each other in its description. A weak word counts in the titles only. A cancelling name,
such as "democratic republic", is taken out before matching wherever it appears, its plural included. A title
that names another sector, such as tourism, and holds no phrase of the list outside a cancelling name cancels
the matches in the titles. A call with no topic is set aside: it gets a `set aside` row in the log with the
reason, what its titles gave and that its description held no two phrases near each other, and no card. A call
set aside is never checked again. The topics come in the list's order, each once, and the card's record keeps
each with the mark the list gave it that day. The feed carries each topic and each mark as an RSS category,
and does not change the order of the entries. A funded project from IATI is checked on its title, its funder's
own labels for its sectors and IATI's names for its five-digit sector codes, as its titles, and on its
descriptions, read whole and not by nearness. Every phrase in either gives its topic, except a weak word in
the descriptions when they hold no phrase that is not weak and the titles hold none; a general word in the
descriptions, on a project with sector codes, none of them in CLI's field, when the titles hold no phrase and
the descriptions fewer than two different phrases that are not weak; and every phrase when the title names
another sector and holds none. A project with no topic is set aside with its reason. A kept one is graded sure
when its title holds a phrase, or its title and descriptions hold two different phrases that are not weak, and
likely otherwise. In the projects' rule and the grade, two phrases are different when they differ in form, a
phrase inside a longer one included.

**Rationale.** The rule was measured on 235 EU calls, 230 of them judged by hand as in CLI's field,
borderline, or not. It keeps 44: 14 in the field, 24 borderline and 6 not, so 86% of what it keeps
is in the field or borderline. It finds 14 of the 15 calls in the field, and 38 of the 59 in the
field or borderline. A rule anyone can check does this work, and the model's job does not change.
Both sides are compared in one form, so a title and a topic cannot miss each other by how they are
written. A card is never updated, so it keeps the marks of its day, and its record and its entry in
the feed agree. The list is read after the calls are collected, so a list that cannot be read costs
that morning's cards and never what was collected. A projects run reads it first, since its phrases choose
which projects are taken, so a list that cannot be read stops that run before anything is collected. The
funded projects' rule was measured on the 1,034 projects read as the run reads them, the English title and every
description, as their entry says; its general words were drawn
from the wrong matches of a judged set, where such a word stood alone in the descriptions of a project coded
in another sector. What it gives up: on the judged calls, one call
in CLI's field in fifteen is set aside, 20 of the 44 borderline calls are set aside, and about one
card in seven is for a call outside it. A change to the list reaches only the calls checked after
it: a call set aside stays set aside, and cards made before and after a change carry topics from
different lists. "democracy" is both one of the words for civic-space and a search word on the watch
list, so the number of calls given civic-space moves with the watch list. An EITI call is checked on
its list's title alone, and every EITI card carries extractives-eiti because EITI is on the watch
list, not because the call says so; counted across cards, that topic shows the watch list rather
than movement in the sector. On data.org's 44 stories and 14 reports, the same rule kept 3 of the 10
items of the last 24 months and set aside 7; a report's labels and its text added no item its title
did not already keep.

**Technical detail.** The list is `config/tags.toml`: seven lists the check reads (the weak words,
the cancelling names, the other sectors and the names not matched as phrases, such as "governance", and for
funded projects only the general words, the starts of the sector codes of CLI's field, 151, 16062 and 220,
and the codes whose names are left out of the titles, 15150, Democratic participation and civil society),
then one table per topic, under its name, with the words the dashboard shows it by, its mark and, for most
topics, its words, and for some the examples and the note the dashboard's help gives. It is read whole, and
a missing list, a topic with no words to be shown by, a mark other than primary or secondary or a key it does
not know is refused, naming where. A topic a source names that is not on the list, a weak or general word that is not a phrase of
the list and a name not matched that is not a topic's name are refused when the list is read, after the calls
are collected, or in a projects run before anything is collected. A code left out of the titles is also left
out of the codes the general words are weighed by. IATI's names for the codes are read from
`config/iati-sectors.json`. In the one form, case is ignored, a hyphen (the non-breaking hyphen too) is read as a
space and a run of spacing as one space. A whole phrase has no letter or digit just before or after
it, so "fact checking" is found in "fact-checking" but not inside a longer word. Two phrases are
different when their forms differ and they stand at different places, neither inside a longer phrase
found there, so one mention of "investigative journalism" counts once. For an EU call, the title of
the call it belongs to is the record's `callTitle`, and the description is its `descriptionByte`. In
the feed, each category's `domain` says whether it names a topic or a mark.

### Why does the model answer with one command line?

**Situation.** A model can be asked to fill a shape the provider enforces, or to write its answer
as text that the code reads.

**Decision.** The model writes its reasoning, then one line that begins with a fixed word and names
each fact with a flag. The code finds that line, reads its flags, and builds the record through the
template.

**Rationale.** The record's shape lives in this repository, so any model that can write a line can
be used. What it gives up: the code reads that one line and nothing else, and a line it cannot read
goes back to the model once, with the rule it broke, and is never repaired by the code.

**Technical detail.** Each free-text value is written as a JSON string, so a publisher's own quotation
marks reach the record unbroken. A flag the instructions never offered, a flag given twice and a flag
with no value are refused.
