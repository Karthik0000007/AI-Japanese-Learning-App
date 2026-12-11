# Data sources

The study content in `data/jlpt_core.json.gz` is built by `tools/build_jlpt.py` from the
sources below. Each source is pinned (a git commit or a dated EDRDG release), so a rebuild
gives the same data. The built file is committed, so neither the app nor the Docker image
downloads anything at runtime.

| What | Source | Licence | Pinned at |
|---|---|---|---|
| Which words are at which JLPT level | Jonathan Waller's JLPT lists, via [jamsinclair/open-anki-jlpt-decks](https://github.com/jamsinclair/open-anki-jlpt-decks) `src/n1.csv`–`n5.csv` | Lists: CC BY (tanos.co.uk). Repo: MIT | commit `1ad66734417aca9dbcca6b2d5ee440cb13ab3ba0` |
| Which kanji are at which JLPT level | Jonathan Waller's lists, via [davidluzgouveia/kanji-data](https://github.com/davidluzgouveia/kanji-data) `kanji.json`, field `jlpt_new` only | Lists: CC BY. Repo: MIT | commit `00fd7079c3890f430759536f91aa5e854ec0ca4f` |
| Part of speech, frequency band, example sentences | [JMdict_e_examp](https://www.edrdg.org/wiki/index.php/JMdict-EDICT_Dictionary_Project) (EDRDG) | CC BY-SA 4.0 | the release current at build time |
| Example sentences (inside JMdict_e_examp) | [Tatoeba](https://tatoeba.org/) | CC BY 2.0 FR | as above |
| Kanji readings, meanings, stroke counts | [KANJIDIC2](https://www.edrdg.org/wiki/index.php/KANJIDIC_Project) (EDRDG) | CC BY-SA 4.0 | the release current at build time |

Only the JLPT level is taken from `kanji-data`. Its WaniKani fields are not used.

> **To check:** the tanos.co.uk site could not be reached while this file was written
> (2026-12-10), so the CC BY licence of Waller's lists is taken from the two repositories
> above, which redistribute them. Confirm it on the site before publishing.

## Counts (build of 2026-12-10)

| Level | Words | Words with an example sentence | Kanji |
|---|---:|---:|---:|
| N5 | 717 | 687 | 79 |
| N4 | 664 | 638 | 166 |
| N3 | 2,138 | 1,993 | 367 |
| N2 | 1,804 | 1,450 | 367 |
| N1 | 2,698 | 2,061 | 1,232 |
| **Total** | **8,021** | **6,829** | **2,211** |

## How the build matches the sources

- **Word list cleanup.** The lists contain notes and alternatives:
  - `かび (～がはえる)` becomes `かび`.
  - `丸い; 円い` becomes `丸い`.
  - `運動 (うんどうする)` becomes `運動` / `うんどう`.
  - Affixes keep their `～` (`～製`) and are matched in JMdict without it.
  - A word that is on two lists keeps the easier level.
- **JMdict match.** Each word is matched on (word, reading). If several entries match, the most common one wins (JMdict priority tags, then the lowest sequence number). About 40 words have no match. They are kept with the list's own meaning, but have no part of speech or example. `data/build_report.txt` (not committed) lists them.
- **Example sentence.** Of the entry's Tatoeba sentences that really contain the word, the build picks the one closest to 14 characters (allowed range 6–32).
- **Furigana.** It is generated with pyopenjtalk and covers kanji only, never okurigana. It is machine-made: an occasional reading is wrong (for example 語 read as かたり instead of ご). A test checks that removing the furigana always gives back the exact sentence.
- **Kanji example word.** This is the most common word at the kanji's level or easier that contains it. A compound (日本) is preferred to the kanji written alone (日).
- **Frequency band (`freq_rank`).** This is JMdict's `nfXX` band (1 = the 500 most common words, 48 = the least common). Other priority tags count as 49, and words with no tag count as 60. New cards are introduced in this order.

## Older imports

`tools/fetch_jmdict.py` and `tools/fetch_kanjidic.py` import the *whole* dictionaries, but
neither has usable JLPT levels (KANJIDIC2 only has the pre-2010 4-level scale). Their rows
get no level and are used only for lookup. Seeding the N5–N1 data also clears the level of any
row that is not in the lists, which repairs databases filled by the old importer.
