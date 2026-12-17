# plazo

Read the **deadline** out of Spanish or English terms-and-conditions text and get an exact timestamp.

```
$ python -m plazo "Fecha límite: 24 de diciembre de 2026 a las 23:59 h (hora peninsular)"
2026-12-24T23:59:00+01:00
```

Giveaway rules, job ads, grant calls and course sign-ups write deadlines as prose:
*"del 1 al 24 de diciembre"*, *"hasta las 12:00 h del 6 de enero (hora de Canarias)"*,
*"Ends December 24, 2026 at 11:59 PM CET"*. `plazo` turns that into ISO 8601 with the right
UTC offset, tells you what it had to assume, and can write a calendar event with a reminder.

`plazo` means *deadline* in Spanish.

## Install

No dependencies. Python 3.10 or newer.

```
pip install git+https://github.com/gitwithkamran/plazo
```

or copy the `plazo/` folder into your project.

## Use

```
python -m plazo "Promoción válida del 1 al 24 de diciembre de 2026"
2026-12-24T23:59:59+01:00   (time assumed, zone assumed)

python -m plazo --json "Closes 3 Jan 2027, 9am UTC"
{"iso": "2027-01-03T09:00:00+00:00", "utc": "2027-01-03T09:00:00Z", "zone": "UTC", ...}

python -m plazo --ics "Sorteo cesta de Navidad" "24/12/2026 23:59" > sorteo.ics   # event + 24 h reminder

python -m plazo --today 2026-12-17 < examples/deadlines.txt   # one text per line
```

```python
from plazo import parse, to_ics
d = parse("hasta el 6 de enero", today=date(2026, 12, 17))
d.iso            # '2027-01-06T23:59:59+01:00'
d.year_assumed   # True
```

Exit code is 1 if any line has no date.

## What it understands

| Text | Read as |
|---|---|
| `24 de diciembre de 2026`, `24 dic. 2026`, `24/12/2026`, `24-12-26`, `2026-12-24` | day first, as written in Spain |
| `December 24, 2026`, `Dec 24 2026`, `3 Jan 2027` | English month names |
| `del 1 al 24 de diciembre`, `desde el 01/12 hasta el 06/01/2027` | the **last** date is the deadline (a note says so) |
| `23:59 h`, `18.30 h`, `11:59 PM`, `9am`, `medianoche`, `mediodía`, `24:00` | time; midnight and 24:00 mean end of that day |
| `hora peninsular`, `CET/CEST`, `Madrid` | Spain mainland and Balearics, summer time applied |
| `hora de Canarias`, `WET/WEST` | Canary Islands |
| `UTC`, `GMT`, `GMT+1`, `UTC-8` | fixed offsets |

Summer time follows the EU rule (last Sunday of March to last Sunday of October, 01:00 UTC),
so no time-zone database is needed and results are the same on every machine.

## What it assumes (and tells you)

- **No time** → 23:59:59 that day (`time_assumed`).
- **No year** → the next time that date comes round after `today` (`year_assumed`).
- **No zone** → `--zone` (default `Europe/Madrid`) (`zone_assumed`).

Always check the official terms when the flags are set; `plazo` reads text, it does not know the organiser's intent.

## Limits

- Only Spain's zones, UTC and explicit offsets have names; other places need `--zone +HH:MM`.
- Numeric dates are read day first (`03/01/2027` is 3 January). US month-first numbers are not supported.
- Relative dates ("en 7 días", "next Friday") are not read.
- It picks the last date in the text. If the deadline is not the last date mentioned, pass only the sentence that holds it.

## How it was tested

20 unit tests (`python -m unittest discover -s tests -t .`) cover Spanish and English forms, ranges,
the 2027 summer-time switch hours, Canary Islands, 12 am/pm, 24:00, missing year, invalid dates,
deterministic `.ics` output and the CLI (arguments, stdin, JSON, exit code). CI runs them on Linux
and Windows with Python 3.10, 3.12 and 3.13. All examples here are synthetic.

Not tested: text in other languages, scanned PDFs (extract the text first), historical dates before the current EU rule.

## Licence

MIT
