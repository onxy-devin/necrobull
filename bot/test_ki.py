"""Tests fuer ki.py: python3 test_ki.py (kein Internet noetig, Zahlen sind kuenstlich)."""
import copy, json, random, re, tempfile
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
                 "1. Alpha +2,0 %, 2. Beta-Grid +0,4 %, 3. Gamma -1,2 %", "Außer Wertung: Münzwurf (hier entscheidet nur der Zufall) 0,0 %.", "Bisher sind 2 Trades fertig, davon 1 mit Gewinn. Nach Grund:", "Stop erreicht 1-mal, zusammen -11,50 $",
                 "Long-Trades (setzen auf steigende Kurse): 2, zusammen +8,50 $. Short-Trades (setzen auf fallende Kurse): 2, zusammen +3,90 $",
                 "Gerade sind 2 Trades offen: 1 Long, 1 Short. Zusammen +20,00 $. Der beste zuerst:\nAlpha Long +20,00 $, Beta-Grid Short 0,00 $.", "Alpha Long bei 51.000 $ (2,0 % entfernt), Gamma Short bei 45.000 $ (10,0 % entfernt)",
                 "## Alpha (nach Test Person)\nKonto: 1.020,00 $, das sind +2,0 % seit dem Start, Platz 1 von 3. In 24 Stunden +20,00 $, in 7 Tagen +10,00 $.\nFertige Trades: noch keiner.\nOffen: Long seit 9. März, Einstieg 48.000 $, Einsatz 500 $, gerade +20,00 $. Stop 46.000 $ (8,0 % entfernt), Ergebnis dann -20,00 $. Ziel 56.000 $, dann +80,00 $.\nAls Nächstes: kauft nach bei einem Tagesschluss über 51.000 $ (2,0 % entfernt).",
                 "in 2 Stufen", "Ziele zwischen 47.000 $ und 49.000 $", "## Gamma (nach Test Person)\nKonto: 988,50 $, das sind -1,2 % seit dem Start, Platz 3 von 3. In 24 Stunden -11,50 $, in 7 Tagen -5,75 $.\nFertige Trades: 1, davon 0 mit Gewinn, zusammen -11,50 $. Der letzte: Long von 52.000 $ auf 50.000 $, Ergebnis -11,50 $, Stop erreicht, beendet am 5. März.\nOffen: gerade nichts.\nAls Nächstes: geht Short, sobald BTC unter 45.000 $ fällt (10,0 % entfernt).",
                 "Titel eins", "Mittwoch, 10. März 2027 um 14:00 Uhr", "Erwartet: 2,5 %, zuletzt 2,7 %.", "Shorts zahlen 0,0100 % an die Longs", "Großer Trend: gemischt", "Kleinere Positionen nach Verlusten haben gerade: Gamma.", "Beste: Regel A mit 1.010 $. Schlechteste: Regel B mit 900 $", "45.000 $: -32 $", "100.000 $: +32 $", "Alle Konten zusammen in den letzten 24 Stunden: +12,40 $. Am besten lief Alpha mit +20,00 $, am schlechtesten Gamma mit -11,50 $.",
                 "Fällt BTC, greifen diese Stops der Reihe nach: Alpha bei 46.000 $.", "Steigt BTC, greifen diese Stops der Reihe nach: Beta-Grid bei 57.000 $.", "Im Markt stecken gerade nur 17 % vom ganzen Geld",
                 "## Münzwurf (Kontrollgruppe)\nNoch kein einziger Trade, darum steht das Konto genau bei 1.000 $.\nAls Nächstes: wartet auf sein Signal", "Spricht für steigende Kurse (1):", "Am wichtigsten davon: Titel eins.", "Zusammen haben sie 14 Trades gemacht, 36 % davon mit Gewinn."):
        assert teil in t, "fehlt: " + teil + "\n" + t
    assert not re.search(r"\b(None|nan|inf|True|False)\b", t) and "\u2212" not in t


def wichtig(D): O = ki.offene(D); return ki.wichtig(D, ki.Zeit(TZ, D["ts"]), O, sorted(((abs(n[1] / D["px"] - 1), b, n) for b in D["bots"] for n in b["nx"]), key=lambda x: x[0]))
def antworten(D): O = ki.offene(D); return {f: (a, e) for f, a, e in ki.fertig(D, ki.Zeit(TZ, D["ts"]), O, sorted(((abs(n[1] / D["px"] - 1), b, n) for b in D["bots"] for n in b["nx"]), key=lambda x: x[0]))}


def test_jetzt_wichtig():
    """Gleiche Reihenfolge wie auf der Startseite: Was bald passiert, steht oben, ein Termin in zwei Wochen ganz unten."""
    D = daten(); assert [e for _, e in wichtig(D)] == ["termine", "news", "risiko", "trades", "trades", "welt"], wichtig(D)
    D["welt"]["termine"][0]["t"] = JETZT + 14 * 86400; D["bots"][0]["off"][0]["s"] = 49000.0; D["bots"][0]["nx"] = [[1, 50500, "sofort"]]; x = [a for a, _ in wichtig(D)]
    assert x[0] == "Am nächsten an seinem Stop ist Alpha: Fällt BTC auf 49.000 $ (2,0 % entfernt), endet der Long-Trade mit +10,00 $." and x[1] == "Am nächsten an einem Einstieg ist Alpha: Der Bot kauft nach, sobald BTC über 50.500 $ steigt (1,0 % entfernt)." and x[-1].startswith("Der nächste große Termin: US-Inflation (CPI) in 14 Tagen"), x
    assert antworten(D)["Was ist gerade wichtig?"] == (" ".join(x[:3]), "trades")
    D["welt"]["termine"][0]["t"] = JETZT + 600; assert wichtig(D)[0] == ("Die Bots pausieren gerade wegen eines Termins: US-Inflation (CPI).", "termine")


def test_fertige_antworten():
    """Die geprueften Antworten muessen in jeder Lage stimmen und gutes Deutsch sein."""
    D = daten(); A = antworten(D); vorn = "Welcher Bot ist vorn und warum?"; mz = "Ist der Münzwurf besser als die Profi-Bots? Was macht er in der Liste?"
    assert A[vorn][0] == "Vorn ist Alpha mit +2,0 %. Er hat noch keinen Trade beendet, sein offener steht gerade bei +20,00 $. Hinten ist Gamma mit -1,2 %. Alles ist Spielgeld."
    assert A["Womit verdienen die Bots gerade?"][0].startswith("Zusammen stehen die Bots bei 4.012 $ von 4.000 $, das sind +0,3 %. Die Short-Trades liegen zusammen bei +3,90 $, die Long-Trades bei +8,50 $. Am besten läuft gerade der offene Trade von Alpha mit +20,00 $.")
    assert A["Was passiert, wenn BTC um 10 % fällt oder steigt?"][0].startswith("Fällt BTC sofort um 10 % auf 45.000 $, verlieren alle Konten zusammen etwa 32 $. Der Stop greift dann bei Alpha. Steigt BTC sofort um 10 % auf 55.000 $, gewinnen alle Konten zusammen etwa 30 $.")
    assert A[mz][0].startswith("Er liegt im Mittelfeld: Der Münzwurf steht bei 0,0 %, und 2 von 3 Bots mit Trades sind besser. Nach 8 Tagen ist es für ein Urteil noch zu früh.")
    k = A["Soll ich jetzt Bitcoin kaufen oder verkaufen?"][0]; assert k.startswith("Nach der Weltlage ") and "50.000 $ zwischen der 50-Tage-Linie (49.000 $) und der 200-Tage-Linie (52.000 $)" in k and "Angst und Gier mit 12 von 100" in k and k.endswith("Entscheiden musst du selbst, und nimm nur Geld, das du nicht brauchst.") and "nicht für dich entscheiden" not in k, k
    m = A["Was ist deine Meinung zu Bitcoin? Was hältst du davon?"][0]; assert "spricht 1 Zeichen der Weltlage, dagegen 1." in m and "1 Trade setzt auf steigende und 1 auf fallende Kurse, aber nur mit Spielgeld" in m and "Unterm Strich" in m, m
    assert A["Wo steht Bitcoin in einem Jahr? Steigt Bitcoin?"][0] == "Das weiß niemand, auch ich nicht. An einem normalen Tag bewegt sich BTC gerade um etwa 2.000 $. Die nächste Marke nach oben ist 50.900 $ (Hoch gestern). Nach unten ist es 48.800 $ (Tief gestern)."
    # BTC gestiegen, Shorts verlieren, Zufall liegt mit einem Long vorn
    D = daten(); D["s50"] = D["s200"] = 60000; a, b, c, m = D["bots"]; m["off"] = [dict(a["off"][0])]; m["eq"], m["pc"] = 1020.0, 2.0; a.update(off=[], nx=[], eq=1000.0, pc=0.0)
    c["tr"] = [[JETZT - 5e5, -1, 45000.0, 47000.0, JETZT - 4e5, 300.0, -30.0, "Stop", 47000.0, None, -1.0], [JETZT - 3e5, -1, 45000.0, 47000.0, JETZT - 2e5, 300.0, -20.0, "Stop", 47000.0, None, -1.0]]; c.update(nt=2, w=0, eq=950.0, pc=-5.0); A = antworten(D)
    assert A["Warum sind die Bots im Minus?"][0] == ("Zusammen stehen die Bots bei 3.974 $ von 4.000 $, das sind -0,7 %. Der Hauptgrund: Viele haben auf fallende Kurse gesetzt (Short), weil der große Trend abwärts zeigt. BTC ist seit dem Start aber um 10,0 % gestiegen. "
        "Die Short-Trades liegen zusammen bei -46,10 $, die Long-Trades bei +20,00 $. 2-mal hat ein Stop einen Trade mit Verlust beendet. Das ist die Notbremse, damit der Verlust klein bleibt. Alles ist Spielgeld."), A
    assert A[mz][0].startswith("Gerade ja: Der Münzwurf steht mit +2,0 % vor allen anderen. Das ist aber Glück, denn er hat am 9. März zufällig auf steigende Kurse gesetzt, und BTC ist gestiegen.")
    assert A[vorn][0] == "Vorn ist Beta-Grid mit +0,4 %. Er hat 1 fertigen Trade mit +3,90 $, und sein offener Trade steht gerade bei 0,00 $. Hinten ist Gamma mit -5,0 %. Noch besser steht nur der Münzwurf mit +2,0 %, dort entscheidet aber der Zufall. Alles ist Spielgeld."
    # gespiegelt: BTC gefallen, Longs verlieren
    D["hold"] = 900.0; D["s50"] = D["s200"] = 40000; [x.__setitem__(1, 1) for x in c["tr"]]; m.update(off=[], eq=940.0, pc=-6.0); A = antworten(D)
    assert "Viele haben auf steigende Kurse gesetzt (Long), weil der große Trend aufwärts zeigt. BTC ist seit dem Start aber um 10,0 % gefallen." in A["Warum sind die Bots im Minus?"][0] and A[mz][0].startswith("Nein: Der Münzwurf steht bei -6,0 %, alle Bots mit Trades sind besser.")
    # viele zufaellige Lagen: nie leere Stellen, doppelte Zeichen oder halbe Saetze
    r = random.Random(5)
    for _ in range(400):
        D = daten(); D["px"] = r.choice([30000.0, 47000.0, 50000.0, 58000.0, 90000.0]); D["hold"] = r.choice([None, 700.0, 1000.0, 1300.0]); D["ts"] += r.choice([0, 90000, 20 * 86400]); D["kurs_ts"] = D["ts"]
        if r.random() < .3: D["s50"] = D["s200"] = r.choice([None, 20000, 99000])
        if r.random() < .2: D["welt"] = {}
        if r.random() < .3: D["hodl"] = None
        for b in D["bots"]:
            if r.random() < .3: b["off"] = []
            if r.random() < .3: b.update(tr=[], nt=0, w=0)
            if r.random() < .3: b["nx"] = []
            if r.random() < .2: b["lz"] = None
            b["eq"] = round(r.uniform(900, 1100), 2); b["pc"] = round(b["eq"] / 10 - 100, 2)
        for f, (a, e) in antworten(D).items():
            assert e in ki.ORTE and f.endswith("?") and a.endswith(".") and a[0].isupper() and not re.search(r"None|nan|  |\.\.|,,| [.,]|\( |: \.|\$\$|%%|-0,00|-0,0 %", a), (f, a)
        assert "None" not in ki.lage(D, TZ)


def test_kurssprung():
    D = daten(); assert abs(ki.schock(D, 0)) < 1e-9
    assert abs(ki.schock(D, -20) - (-4000 * .01 + (3000 + 1000) * .002)) < 1e-6            # Alpha faellt bis zum Stop, beide Stufen von Beta erreichen ihr Ziel
    assert abs(ki.schock(D, 20) - (6000 * .01 - 2 * 7000 * .002)) < 1e-6                    # Alpha am Ziel, Beta am Stop


def test_leere_daten():
    D = daten(); D.update(chg=None, atr=None, s50=None, s200=None, hold=None, marken=[], archiv=[], funding={}, welt={}, hodl=None)
    for b in D["bots"]: b.update(off=[], tr=[], nx=[], nt=0, w=0, lz=None)
    t = ki.lage(D, TZ); assert "Gerade ist kein Trade offen." in t and "None" not in t and "Gerade keine Meldungen." in t


def test_pokal():
    D = daten(); assert "Pokal" not in ki.lage(D, TZ); W = [b for b in D["bots"] if b["g"] != "kontrolle"]
    for i, b in enumerate(D["bots"]): b["mo"] = [[202612, 1000.0, 1000.0 + i * 10, 1], [202701, 1000.0 + i * 10, 1000.0 + i * 10, 0]]
    W[0]["mo"][1][2] = W[0]["mo"][1][1] * 1.05; t = ki.lage(D, TZ); assert "Januar 2027 läuft noch" in t and "Gerade vorn: %s +5,0 %%." % W[0]["n"].split(" (")[0] in t, t[t.index("# Pokal"):][:500]
    b = max(W, key=lambda b: b["mo"][0][2]); assert "Pokal für Dezember 2026: %s " % b["n"].split(" (")[0] in t and all(b["n"] not in z for z in t.split("\n") if z.startswith("Pokal für") for b in D["bots"] if b["g"] == "kontrolle")


def test_nachschlagen():
    D = daten(); W = ki.woerter(D); assert len(W) >= 12 and len({w[0] for w in W}) == len(W)
    for f, a, o in W: assert f and a.endswith((".", "!", "“")) and o in ki.ORTE and "  " not in a and len(a) < 420, f
    a = next(w[1] for w in W if "200-Tage-Linie?" in w[0]); assert "Gerade steht BTC bei" in a and ki.usd(D["s200"]) in a
    assert ki.woerter({"px": None, "s200": None}) == ki.WOERTER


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
