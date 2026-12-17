import subprocess, sys, unittest
from datetime import date
from plazo import parse, to_ics, PlazoError

T = date(2026, 12, 17)


class Spanish(unittest.TestCase):
    def test_full_sentence_peninsular(self):
        d = parse("El plazo finaliza el 24 de diciembre de 2026 a las 23:59 h (hora peninsular).", today=T)
        self.assertEqual(d.iso, "2026-12-24T23:59:00+01:00")
        self.assertEqual(d.utc, "2026-12-24T22:59:00Z")
        self.assertFalse(d.time_assumed or d.year_assumed or d.zone_assumed)

    def test_range_uses_end(self):
        d = parse("Promoción válida del 1 al 24 de diciembre de 2026", today=T)
        self.assertEqual(d.iso, "2026-12-24T23:59:59+01:00")
        self.assertTrue(d.time_assumed)

    def test_two_full_dates_uses_last(self):
        d = parse("desde el 01/12/2026 hasta el 06/01/2027 a las 12:00 horas", today=T)
        self.assertEqual(d.iso, "2027-01-06T12:00:00+01:00")
        self.assertIn("2 dates found", d.notes[0])

    def test_abbreviated_month_and_accents(self):
        self.assertEqual(parse("hasta el 31 dic. 2026, 18.30 h", today=T).iso, "2026-12-31T18:30:00+01:00")
        self.assertEqual(parse("Último día: 5 de ENERO de 2027 a las 10:00", today=T).iso, "2027-01-05T10:00:00+01:00")

    def test_summer_time(self):
        self.assertEqual(parse("15 de julio de 2027 a las 20:00 h", today=T).iso, "2027-07-15T20:00:00+02:00")

    def test_dst_boundaries_2027(self):
        # 2027: summer time starts 28 Mar 01:00 UTC, ends 31 Oct 01:00 UTC
        self.assertTrue(parse("28/03/2027 04:00", today=T).iso.endswith("+02:00"))
        self.assertTrue(parse("28/03/2027 01:00", today=T).iso.endswith("+01:00"))
        self.assertTrue(parse("30/10/2027 23:00", today=T).iso.endswith("+02:00"))
        self.assertTrue(parse("31/10/2027 05:00", today=T).iso.endswith("+01:00"))

    def test_canary_islands(self):
        d = parse("24/12/2026 a las 23:59 (hora de Canarias)", today=T)
        self.assertEqual(d.iso, "2026-12-24T23:59:00+00:00")
        self.assertEqual(d.zone, "Atlantic/Canary")

    def test_midnight_and_noon(self):
        self.assertEqual(parse("hasta la medianoche del 20 de diciembre de 2026", today=T).iso, "2026-12-20T23:59:59+01:00")
        self.assertEqual(parse("hasta el mediodía del 20 de diciembre de 2026", today=T).iso, "2026-12-20T12:00:00+01:00")

    def test_2400_is_end_of_day(self):
        self.assertEqual(parse("22/12/2026 a las 24:00 h", today=T).iso, "2026-12-22T23:59:59+01:00")

    def test_year_missing_rolls_forward(self):
        d = parse("hasta el 6 de enero", today=T)
        self.assertEqual(d.iso[:10], "2027-01-06")
        self.assertTrue(d.year_assumed)
        self.assertEqual(parse("hasta el 20 de diciembre", today=T).iso[:10], "2026-12-20")

    def test_short_year(self):
        self.assertEqual(parse("cierre 24-12-26", today=T).iso[:10], "2026-12-24")


class English(unittest.TestCase):
    def test_us_style(self):
        self.assertEqual(parse("Ends December 24, 2026 at 11:59 PM CET", today=T).iso, "2026-12-24T23:59:00+01:00")

    def test_am(self):
        self.assertEqual(parse("Closes 3 Jan 2027, 9am UTC", today=T).iso, "2027-01-03T09:00:00+00:00")
        self.assertEqual(parse("Closes 3 Jan 2027, 12 am UTC", today=T).iso, "2027-01-03T00:00:00+00:00")

    def test_explicit_offset_and_iso(self):
        self.assertEqual(parse("deadline 2026-12-22T21:00 GMT+1", today=T).iso, "2026-12-22T21:00:00+01:00")
        self.assertEqual(parse("Deadline: Dec 21 2026 12:00 GMT-8", today=T).utc, "2026-12-21T20:00:00Z")


class Errors(unittest.TestCase):
    def test_no_date(self):
        with self.assertRaises(PlazoError):
            parse("Participa ya, ¡muchos premios!")
        with self.assertRaises(PlazoError):
            parse("   ")

    def test_impossible_date(self):
        with self.assertRaises(PlazoError):
            parse("31 de febrero de 2027")


class Ics(unittest.TestCase):
    def test_ics_event(self):
        ics = to_ics(parse("24/12/2026 23:59", today=T), "Sorteo, cesta; Navidad")
        self.assertIn("DTSTART:20261224T225900Z\r\n", ics)
        self.assertIn("SUMMARY:Sorteo\\, cesta\\; Navidad", ics)
        self.assertIn("TRIGGER:-PT24H", ics)
        self.assertEqual(ics, to_ics(parse("24/12/2026 23:59", today=T), "Sorteo, cesta; Navidad"))  # deterministic


class IcsInjection(unittest.TestCase):
    def test_control_chars_cannot_add_properties(self):
        ics = to_ics(parse("24/12/2026 23:59", today=T), "a\rATTENDEE:x@example.com\r\nX:1\x00\x1b")
        lines = ics.split("\r\n")
        self.assertFalse(any(l.startswith(("ATTENDEE", "X:")) for l in lines))
        self.assertTrue(all("\r" not in l and "\x00" not in l and "\x1b" not in l for l in lines))


class Cli(unittest.TestCase):
    def run_cli(self, *args, stdin=None):
        return subprocess.run([sys.executable, "-m", "plazo", *args], input=stdin, capture_output=True, text=True, encoding="utf-8")

    def test_cli_text_and_flags(self):
        r = self.run_cli("--today", "2026-12-17", "hasta el 6 de enero")
        self.assertEqual(r.returncode, 0)
        self.assertIn("2027-01-06T23:59:59+01:00", r.stdout)
        self.assertIn("year assumed", r.stdout)

    def test_cli_stdin_json_and_failure(self):
        r = self.run_cli("--json", "--today", "2026-12-17", stdin="24/12/2026 23:59\nsin fecha\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn('"iso": "2026-12-24T23:59:00+01:00"', r.stdout)
        self.assertIn("no date found", r.stderr)


if __name__ == "__main__":
    unittest.main()
