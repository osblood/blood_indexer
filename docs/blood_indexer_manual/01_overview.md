# Overview & Capabilities

**`hindex` is a search engine for your own texts: it finds words in everything that you put in it, also when you type them wrong.** It runs on your own machine, as one app of 2.6 MB.

> **Part of Hero OS.** [Hero OS](https://bloodos.twin.tf/hero-os/) is all our apps together: one place to work for people and agents, on a machine that is yours. `hindex` is one of them.

## Why we made it

You look for "bakery" in a book of 800 pages. You do not read it all: you go to the list at the back. Without such a list, an app has to read all your letters and notes again for each question.

`hindex` makes that list, with every word and where it stands. This is called a **full-text index**. One service does it for all apps of your Hero, so each app does not need a search engine of its own. Our service in Rust, `hero_indexer`, stands on the search engine Tantivy. For Blood, the language of this app, we wrote an engine ourselves.

## What it does

| You want | How |
|---|---|
| texts about something | give some words, and the best text comes first |
| exactly this | a phrase, with the words in that order |
| what you cannot spell | *serch* finds *search* |
| what you are still typing | the first letters are enough |
| a price from 10 to 100, or a date | from and to |
| a pattern | a regular expression: a short way to write what a word looks like |

And you mix them: it must have this word, it is better with that one, and never with a third. You say beforehand which fields a text has, such as a title, a date and a price. You can do all of it in the window **Indexer**, which has six screens:

<!-- mdbooklet:image width="100%" align="center" caption="Blood Indexer Databases Overview in Hero Navigator (hnav): live KPI cards, index list, and selected database schema inspector." -->
![Databases Overview](img/01_databases_overview.png)

## How it fits together

<!-- mdbooklet:image width="100%" align="center" caption="From a new text to a text that you find" -->
![Apps, agents and a window ask hindex through the router; new texts wait in memory until a commit puts them on the disk](svg/parts.svg)

1. Apps, agents and the window ask through the router. A service on the same machine can also ask straight, over a socket.
2. `hindex` cuts a new text into words, and notes where each word stands. That waits in memory.
3. A **commit** puts it on your disk. From then on it is safe, and a search finds it.
4. A search reads the lists, and not the texts. It gives each text a score, and sends the best ones back.
5. Each index has a folder of its own. It does not open a port on your network.

More in [Architecture & Performance](04_architecture.md).

## What makes it different

- **All or nothing.** When one of many texts is wrong, none goes in, and it tells you which one. After a crash there is never half a commit.
- **You can go on searching while it writes.** Each search looks at the index as it was when the search began.
- **Less work for the processor than our Rust service, for many searches.** One frequent word took 278 microseconds and 2,363 in Rust, with 200,000 texts and 8 callers at once. We measured that on 31 December 2026 in containers on the same four processors, while other work ran. Two words that must both be there cost the same in both.
- **The same calls as our Rust service.** An app that used that one can use this one. It has to put its texts in again.

**Tantivy can do more.** It knows the forms of words in other languages than English, and it can show the piece of a text in which a word was found. And this finds words, not meaning. To find a *parka* when you ask for a *warm coat*, you need [hembed](https://bloodos.twin.tf/apps/hembed/) and [hdb](https://bloodos.twin.tf/apps/hdb/).

## How far it is

- **It works:** all 18 methods are there. We compared 63,181 answers with those of the Rust one. None differed, but for a list that we know and wrote down.
- **A crash loses what was not committed.** A normal stop commits first.
- **It starts empty.** It does not read the files of the Rust one.
- **English only, for the forms of words:** *boats* finds *boat*. In other languages it finds the word as it stands.
- **The fields of an index are fixed.** To change them, you make a new index and put the texts in again.

## Where to go

| You want to | Read |
|---|---|
| start it, and do a first search | [Getting Started](02_getting_started.md) |
| choose the fields of an index | [Schema Design & Databases](03_feature_guides/01_schema_and_databases.md) |
| put texts in, change them, take them out | [Documents & Index Maintenance](03_feature_guides/02_documents_and_maintenance.md) |
| ask better questions | [Search Workbench & Query Guide](03_feature_guides/03_search_and_queries.md) |
| know how it works, and all numbers | [Architecture & Performance](04_architecture.md) |
| look up a command, make a backup, repair it | [CLI & Service Operations](05_cli_and_operations.md) |
