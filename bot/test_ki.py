"""Tests fuer ki.py: python3 test_ki.py (kein Internet noetig, Zahlen sind kuenstlich)."""
import copy, json, re, tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import ki

TZ = ZoneInfo("Europe/Berlin")
JETZT = int(datetime(2027, 3, 10, 14, 0, tzinfo=TZ).timestamp())


def bot(id_, n, g="trader", off=(), tr=(), eq=1000.0, nx=(), br=1.0):
    return {"id": id_, "n": n, "von": "Test Person", "g": g, "kurz": "Kurz.", "ein": "Einstieg.", "aus": "Ausstieg.", "ri": "Höchstens 2 % vom Konto pro Trade.", "eq": eq, "p": eq - 1000, "pc": eq / 10 - 100, "nt": len(tr), "w": sum(x[6] > 0 for x in tr),
            "dd": 1.0, "geb": 0.5, "fu": 0.0, "br": br, "k": [[JETZT - 8 * 86400, 1000.0], [JETZT - 90000, 999.0], [JETZT, eq]], "off": list(off), "nx": [list(x) for x in nx], "d1": round(eq - 1000, 2) if off or tr else 0.0, "d7": round((eq - 1000) / 2, 2) if off or tr else 0.0, "lz": {"pa": 12.3, "dd": 20, "wr": 40}, "tr": [list(x) for x in tr]}


def daten():
    P = 50000.0; pos = lambda d, e, s, z, m: {"d": d, "t": JETZT - 86400, "e": e, "s": s, "z": z, "w": m * P, "p": d * (P - e) * m, "m": m, "x": 1, "g": 0.0}
    B = [bot("a", "Alpha", off=[pos(1, 48000.0, 46000.0, 56000.0, .01)], eq=1020.0, nx=[(1, 51000, "Tagesschluss")]),
         bot("b", "Beta-Grid", "okx", off=[pos(-1, 49000.0, 57000.0, 47000.0, .002), pos(-1, 51000.0, 57000.0, 49000.0, .002)], tr=[(JETZT - 9e4, -1, 51000.0, 49000.0, JETZT - 8e4, 100.0, 3.9, "Grid-Gewinn", None, None, .2)], eq=1003.9),
         bot("c", "Gamma", tr=[(JETZT - 5e5, 1, 52000.0, 50000.0, JETZT - 4e5, 300.0, -11.5, "Stop", 50000.0, None, -1.0)], eq=988.5, nx=[(-1, 45000, "sofort")], br=.8), bot("m", "Münzwurf", "kontrolle")]
    L = [{"id": "t200", "n": "Großer Trend (200 Tage)", "v": "\u22125,0 %", "r": -1, "s": "BTC liegt unter der Linie.", "b": 1}, {"id": "fng", "n": "Angst und Gier", "v": "12 von 100", "r": 1, "s": "Extreme Angst.", "b": 0}]
    return {"ts": JETZT, "stand": "x", "kurs_ts": JETZT, "reset": JETZT - 8 * 86400, "live": JETZT - 7 * 86400, "px": P, "chg": -1.25, "h24": 51000.0, "l24": 49000.0, "hold": 1100.0, "atr": 2000, "s50": 49000, "s200": 52000, "marken": [["Hoch gestern", 50900], ["Tief gestern", 48800]],
            "bots": B, "hodl": {"pa": 47.0, "dd": 84}, "regel": {"start": 1000.0, "risiko": 2.0, "hebel": 2.0, "bremse": 10.0, "vor": 30, "nach": 60}, "funding": {"rate": -0.0001, "next": JETZT + 7200, "ih": 8},
            "welt": {"news": [{"t": JETZT - 3600, "q": "Quelle", "ti": "Titel eins", "w": 1, "s": 1}], "termine": [{"t": JETZT + 86400, "ti": "US-Inflation (CPI)", "tx": "Wichtig.", "w": 1, "p": "2,5 %", "v": "2,7 %"}], "lage": L, "krypto": {"mcap": 1800, "chg": 0.5, "dom": 54.0}},
            "archiv": [["Regel A", 1010.0, 5, 3, 1.0, 0], ["Regel B", 900.0, 9, 2, 8.0, 0]]}


def test_zahlen():
    assert (ki.usd(-1234.5, 2), ki.usd(-0.004, 2), ki.plus(0.0), ki.plus(12.345), ki.pz(-0.04), ki.pz(3.25, 1)) == ("-1.234,50 $", "0,00 $", "0,00 $", "+12,35 $", "0,0 %", "+3,3 %")


def test_text_stimmt():
    D = daten(); t = ki.lage(D, TZ)
    for teil in ("Kurs: 50.000 $. In 24 Stunden -1,3 %", "4 Bots, jeder hat am 2. März mit 1.000 $", "Zusammen haben sie jetzt 4.012 $ von 4.000 $, also +0,3 % oder +12 $", "liegt bei +10,0 %",
                 "Vorn ist Alpha mit +2,0 %, hinten Gamma mit -1,2 %", "1. Alpha +2,0 %, 2. Beta-Grid +0,4 %, 3. Gamma -1,2 %", "Zum Vergleich: Münzwurf (hier entscheidet nur der Zufall) 0,0 %. Nach 8 Tagen ist es für ein Urteil zu früh. Im Test über fast 10 Jahre waren 0 von 3 Bots besser als er.", "Bisher sind 2 Trades fertig, davon 1 mit Gewinn. Nach Grund:", "Stop erreicht 1-mal, zusammen -11,50 $",
                 "Long-Trades (setzen auf steigende Kurse): 2, zusammen +8,50 $. Short-Trades (setzen auf fallende Kurse): 2, zusammen +3,90 $", "BTC ist seit dem Start um 10,0 % gestiegen. Das kostet Short-Trades Geld",
                 "Gerade sind 2 Trades offen: 1 Long, 1 Short. Zusammen +20,00 $. Der beste zuerst:\nAlpha Long +20,00 $, Beta-Grid Short 0,00 $.", "Alpha Long bei 51.000 $ (2,0 % entfernt), Gamma Short bei 45.000 $ (10,0 % entfernt)",
                 "## Alpha (nach Test Person)\nKonto: 1.020,00 $, das sind +2,0 % seit dem Start, Platz 1 von 3. In 24 Stunden +20,00 $, in 7 Tagen +10,00 $.\nFertige Trades: noch keiner.\nOffen: Long seit 9. März, Einstieg 48.000 $, Einsatz 500 $, gerade +20,00 $. Stop 46.000 $ (8,0 % entfernt), Ergebnis dann -20,00 $. Ziel 56.000 $, dann +80,00 $.\nAls Nächstes: kauft nach bei einem Tagesschluss über 51.000 $ (2,0 % entfernt).",
                 "in 2 Stufen", "Ziele zwischen 47.000 $ und 49.000 $", "## Gamma (nach Test Person)\nKonto: 988,50 $, das sind -1,2 % seit dem Start, Platz 3 von 3. In 24 Stunden -11,50 $, in 7 Tagen -5,75 $.\nFertige Trades: 1, davon 0 mit Gewinn, zusammen -11,50 $. Der letzte: Long von 52.000 $ auf 50.000 $, Ergebnis -11,50 $, Stop erreicht, beendet am 5. März.\nOffen: gerade nichts.\nAls Nächstes: geht Short sobald BTC unter 45.000 $ fällt (10,0 % entfernt).",
                 "Titel eins", "Mittwoch, 10. März 2027 um 14:00 Uhr", "Erwartet: 2,5 %, zuletzt 2,7 %.", "Shorts zahlen 0,0100 % an die Longs", "Großer Trend: gemischt", "Kleinere Positionen nach Verlusten: Gamma", "Beste: Regel A mit 1.010 $. Schlechteste: Regel B mit 900 $", "45.000 $: -32 $", "100.000 $: +32 $", "Alle Konten zusammen in den letzten 24 Stunden: +12,40 $. Am besten lief Alpha mit +20,00 $, am schlechtesten Gamma mit -11,50 $.",
                 "Fällt BTC, greifen diese Stops der Reihe nach: Alpha bei 46.000 $.", "Steigt BTC, greifen diese Stops der Reihe nach: Beta-Grid bei 57.000 $.", "Im Markt stecken gerade nur 17 % vom ganzen Geld",
                 "## Münzwurf (Kontrollgruppe)\nKonto: 1.000,00 $, das sind 0,0 % seit dem Start.\nFertige Trades: noch keiner.\nOffen: gerade nichts.\nAls Nächstes: wartet auf sein Signal"):
        assert teil in t, "fehlt: " + teil + "\n" + t
    assert not re.search(r"\b(None|nan|inf|True|False)\b", t) and "\u2212" not in t


def test_jetzt_wichtig():
    """Gleiche Reihenfolge wie auf der Startseite: Was bald passiert, steht oben, ein Termin in zwei Wochen ganz unten."""
    lies = lambda D: ki.lage(D, TZ).split("# Jetzt wichtig")[1].split("\n\n")[0].split("\n- ")[1:]
    D = daten(); assert [x.split(":")[0].split(" (")[0] for x in lies(D)] == ["Nächster großer Termin", "Wichtigste Meldung", "Kleinere Positionen nach Verlusten", "Nächster Einstieg", "Am nächsten an seinem Stop ist Alpha", "Auffällig"]
    D["welt"]["termine"][0]["t"] = JETZT + 14 * 86400; D["bots"][0]["off"][0]["s"] = 49000.0; D["bots"][0]["nx"] = [[1, 50500, "sofort"]]; x = lies(D)
    assert x[0].startswith("Am nächsten an seinem Stop ist Alpha (Long): Stop 49.000 $, 2,0 % entfernt") and x[1].startswith("Nächster Einstieg: Alpha") and x[-1].startswith("Nächster großer Termin (noch weit weg): US-Inflation (CPI) in 14 Tagen"), x
    D["welt"]["termine"][0]["t"] = JETZT + 600; assert lies(D)[0] == "Die Bots pausieren gerade wegen US-Inflation (CPI)."


def test_kurssprung():
    D = daten(); assert abs(ki.schock(D, 0)) < 1e-9
    assert abs(ki.schock(D, -20) - (-4000 * .01 + (3000 + 1000) * .002)) < 1e-6            # Alpha faellt bis zum Stop, beide Stufen von Beta erreichen ihr Ziel
    assert abs(ki.schock(D, 20) - (6000 * .01 - 2 * 7000 * .002)) < 1e-6                    # Alpha am Ziel, Beta am Stop


def test_leere_daten():
    D = daten(); D.update(chg=None, atr=None, s50=None, s200=None, hold=None, marken=[], archiv=[], funding={}, welt={}, hodl=None)
    for b in D["bots"]: b.update(off=[], tr=[], nx=[], nt=0, w=0, lz=None)
    t = ki.lage(D, TZ); assert "Gerade ist kein Trade offen." in t and "None" not in t and "Gerade keine Meldungen." in t


def test_datei_und_adresse():
    with tempfile.TemporaryDirectory() as o:
        ki.schreibe(daten(), Path(o), TZ); k = json.loads((Path(o) / "Strategie-KI.json").read_text(encoding="utf-8"))
        assert k["anweisung"] and k["lage"] and all(m["id"].startswith("@cf/") for m in k["modelle"]) and k["bots"]["b"] == "Beta-Grid" and len(k["lage"]) + len(k["anweisung"]) < 30000
        alt = ki.WEB; ki.WEB = Path(o)
        try:
            assert ki.adresse() is None
            for text, soll in (("https://x.y.workers.dev\n", "https://x.y.workers.dev"), ("http://x", None), ("https://x y", None), ("", None)): (Path(o) / "ki_adresse.txt").write_text(text, encoding="utf-8"); assert ki.adresse() == soll, text
        finally: ki.WEB = alt


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"): f(); print("ok ", n)
