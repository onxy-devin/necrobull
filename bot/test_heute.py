"""Tests fuer die Startseite "Heute" (bot/heute.py), ohne Internet und ohne den echten Ordner. Start: python bot/test_heute.py"""
import json, re, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.dont_write_bytecode = True
import heute as H

T = 1798369300                                                                   # 27.12.2026, 12:01 Uhr


def ordner(weg=()):
    p = Path(tempfile.mkdtemp()); (p / "reisen").mkdir(); w = [[20] * 12, [15] * 12, [8] * 12, [3] * 12, [20] * 12]; warm = [[30] * 12, [24] * 12, [8] * 12, [2] * 12, [28] * 12]
    F = {"daten.json": {"px": 50000.4, "chg": -1.26, "welt": {"news": [{"t": T - 9 * 86400, "q": "Alt", "ti": "Alte Meldung", "w": 1}, {"t": T - 3600, "q": "Neu", "ti": "Neue </script> Meldung", "w": 1}], "termine": [{"t": T + 7200, "ti": "Zinsentscheid", "w": 1}, {"t": T + 60, "ti": "Unwichtig", "w": 0}],
          "lage": [{"id": "fng", "v": "15 von 100", "s": "Extreme Angst."}, {"id": "spx", "v": "7.431", "t1": .71}, {"id": "ndq", "v": "25.187", "t1": None}, {"id": "gold", "v": "3.647", "t1": -.2}]}},
         "muenzen.json": {"m": {"btc": {"px": 1, "chg": 9, "eq": 18822.81, "st": 19000, "vorn": ["Futures-Grid", .38]}, "eth": {"px": 2259.1, "chg": 4.37}}},
         "aktien.json": {"br": [["Klein", 3, 0, .9, 0, 0], ["Software", 192, .01, .2, .1, .5], ["Banken", 80, .01, .05, .1, .5]], "news": [[T - 4 * 86400, "A", "Zu alt", "u", "q"]], "termine": [[T - 5, "Vorbei", "x"], [T + 86400, "US-Inflation", "Höher ist schlecht."]]},
         "reisen.json": {"laender": {"KE": {"n": "Kenia"}, "MU": {"n": "Mauritius"}, "ES": {"n": "Spanien"}}, "orte": [{"n": "Palma", "l": "ES", "w": w}, {"n": "Diani Beach", "l": "KE", "w": warm}, {"n": "Watamu", "l": "KE", "w": warm}, {"n": "Mauritius", "l": "MU", "w": warm}]},
         "reisen/hotels.json": {"sp": ["z", "d", "n"], "w": [[1, 3], [11, 22], ["Hotel A", "Hotel B"]]},
         "reisen/verlauf.json": {"w": {"11": [T // 86400 + 30, [100, 200, 1, 200, 5, 150]], "22": [T // 86400 + 30, [100, 200, 5, 90]], "99": [T // 86400 + 30, [100, 200, 5, 20]]}}}
    for n, d in F.items():
        if n not in weg: (p / n).write_text(json.dumps(d), encoding="utf-8")
    return p


def test_zahlen():
    o = H.daten(ordner(), T); k, a, r = o["krypto"], o["aktien"], o["reisen"]
    assert [m[:4] for m in k["m"]] == [["btc", "Bitcoin", 50000.4, -1.26], ["eth", "Ethereum", 2259.1, 4.37]], k["m"]                    # Bitcoin kommt frisch aus daten.json
    t = [z[1] for z in k["z"]]; assert t == ["Alle Bots zusammen: −0,9\u00a0%", "Neue </script> Meldung", "Zinsentscheid", "Angst und Gier: 15 von 100"], t
    assert "Sonntag, 27. Dezember um 14:01 Uhr" in k["z"][2][2] and "Futures-Grid mit +0,4\u00a0%" in k["z"][0][2]
    assert [m[0] for m in a["m"]] == ["spx", "gold"] and a["z"][0][1] == "Stärkste Branche: Software" and "+20\u00a0%" in a["z"][0][2] and len(a["z"]) == 2 and a["z"][1][1] == "US-Inflation", a
    assert r["z"][0][1] == "Im Januar ist es hier warm" and r["z"][0][2] == "Diani Beach (Kenia) 30°, Mauritius 30°.", r["z"][0]                 # ab dem 21. der naechste Monat, je Land ein Ort
    assert r["z"][1][0] == "reisen.html#hotels/22" and r["z"][1][1] == "Hotel B ist 55\u00a0% billiger" and "90\u00a0€ statt 200\u00a0€" in r["z"][1][2], r["z"][1]


def test_preise():
    assert H.preise([100, 200, 5, 90]) == (200, 90) and H.preise([100, 200]) is None and H.preise([100, 200, 5, 0]) is None and H.preise([100, 200, 1, 90]) is None
    assert H.preise([100, 100, 3, 0, 4, 120, 1, 80]) == (100, 80)                      # an vier Tagen gab es kein Angebot, die zaehlen nicht


def test_luecken():
    for weg in (("daten.json",), ("muenzen.json",), ("aktien.json",), ("reisen.json",), ("reisen/hotels.json",), ("daten.json", "muenzen.json", "aktien.json", "reisen.json", "reisen/hotels.json", "reisen/verlauf.json")):
        o = H.daten(ordner(weg), T); s = H.html(o); assert len(s) > 90000 and o["ts"] == T
    assert o["krypto"] is None and o["aktien"] is None and o["reisen"] == {"z": []}


def test_seite():
    o = H.daten(ordner(), T); s = H.html(o); assert not re.search(r"/\*(CSS|HANDY|APP)\*/|__(DATEN|SCHRIFT_TAFEL|SCHRIFT_TEXT)__", s) and "Neue <\\/script> Meldung" in s and "Neue </script>" not in s and s.count("<script>") == s.count("</script>") == 4
    assert "three" not in s[:4000].lower() and len(s) < 380000 and 'href="krypto.html"' in s and o["bau"] == H.bau()


def test_spiel():
    s = H.html_spiel(); assert not re.search(r"/\*(CSS|HANDY|APP|THREE)\*/|__(DIENST|SCHRIFT_TAFEL|SCHRIFT_TEXT)__", s) and s.count("<script>") == s.count("</script>") == 3 and all(x in s for x in ("var NBLauf", "var NBFigur", "var Haus", "var NBKlang", "Bullenlauf")) and len(s) < 1300000


def test_zusatzseite():
    s = H.html_extra(); assert not re.search(r"/\*(CSS|HANDY|APP)\*/|__(DIENST|SCHRIFT_TAFEL|SCHRIFT_TEXT)__", s) and s.count("<script>") == s.count("</script>") == 2 and '<main id="extra"></main>' in s and "<title>NecroBull</title>" in s and "K.paket" in s


def test_orte_ab_muenchen():
    """Haus des Tages: jeden Tag ein anderes Land, nicht zu weit weg. Wetter: Muenchen und zwei warme Orte am Meer aus zwei Laendern."""
    p = Path(tempfile.mkdtemp()); (p / "reisen").mkdir(); kalt, mild = [[4] * 12, [0] * 12, [3] * 12, [9] * 12, None], [[23] * 12, [17] * 12, [8] * 12, [2] * 12, [20] * 12]
    O = [("kreta", "Kreta", "GR", 35.3, 24.8, mild, "sfk", 90), ("kos", "Kos", "GR", 36.8, 27.1, mild, "sk", 80), ("teneriffa", "Teneriffa", "ES", 28.3, -16.6, mild, "sfw", 120), ("sylt", "Sylt", "DE", 54.9, 8.3, kalt, "s", 70), ("rom", "Rom", "IT", 41.9, 12.5, mild, "k", 120), ("bali", "Bali", "ID", -8.4, 115.2, mild, "snk", 120), ("dorf", "Dorf am Meer", "HR", 43.5, 16.4, mild, "s", 5), ("krieg", "Warnstadt", "XX", 45.0, 30.0, mild, "s", 200)]
    L = {"GR": "Griechenland", "ES": "Spanien", "DE": "Deutschland", "IT": "Italien", "ID": "Indonesien", "HR": "Kroatien", "XX": "Warnland"}; h = [(i % 8, 100 + i, "Haus %d" % i, 4.8, 60, "photo-o/1.jpg", 3 + 2 * (i % 2), 70 + i, 4097) for i in range(48)] + [(1, 900, "ohne Bild", 4.9, 60, "", 5, 70, 0), (1, 901, "schlecht", 4.1, 60, "photo-o/2.jpg", 5, 70, 0), (1, 902, "Hotel", 4.9, 60, "photo-o/3.jpg", 0, 70, 0)]
    (p / "reisen.json").write_text(json.dumps({"laender": {k: {"n": v, "hin": [3 if k == "XX" else 0, "x", 1]} for k, v in L.items()}, "orte": [{"id": i, "n": n, "l": l, "p": [a, b], "w": w, "art": t, "nh": z} for i, n, l, a, b, w, t, z in O]}), encoding="utf-8")
    (p / "reisen/hotels.json").write_text(json.dumps({"sp": ["z", "d", "n", "r", "c", "b", "a", "p", "e", "la", "lo"], "w": [list(x) for x in zip(*[(*q, O[q[0]][3] - (.4 if i % 5 else .1) + i % 3 * .01, O[q[0]][4] + .2) for i, q in enumerate(h)])]}), encoding="utf-8")
    gesehen, orte = [], set()
    for k in range(12):
        t = T + k * 86400; o = H.daten(p, t); w = o["wetter"]; assert w[0][:2] == ["", "München"] and len(w) == 3 and {x[0] for x in w[1:]} <= {"kreta", "kos", "teneriffa"} and w == H.wetterorte(p, t) and w[0][5] == 519 and all(x[5] == 15 and x[4] == 23 for x in w[1:]) and all(abs(x[2] - next(q[3] for q in O if q[0] == x[0]) + .4) < .05 for x in w[1:]), w; orte |= {x[0] for x in w}
        l = o["haus"]; assert len(l) == 8 and all(x[0] < 900 for x in l) and not any("Bali" in x[2] or "Warn" in x[2] for x in l) and len({x[2].split(", ")[-1] for x in l[:5]}) == 5, [x[2] for x in l]; gesehen.append(l[0]); assert k == 0 or l[0][2] != gesehen[-2][2]; assert "urlaub" not in o
    assert len({x[0] for x in gesehen}) == 12 and len(orte) == 4 and any(x[2] == "Kreta, Griechenland" for x in gesehen), gesehen
    assert H.wetterorte(Path(tempfile.mkdtemp()), T) == [H.MUENCHEN] and H.haus_des_tages(Path(tempfile.mkdtemp()), T) == []


def test_pokal():
    p = ordner(); D = json.loads((p / "daten.json").read_text(encoding="utf-8")); D["bots"] = [dict(id=i, n=n, g=g, mo=[[202612, 1000, e, 1], [202701, e, e, 0]]) for i, n, g, e in (("a", "Ruhig", "trader", 1004), ("b", "Flink (OKX)", "okx", 1021), ("m", "Münzwurf", "kontrolle", 1300))]; (p / "daten.json").write_text(json.dumps(D), encoding="utf-8")
    from datetime import datetime
    t = datetime(2027, 1, 2, 9, tzinfo=H.BERLIN).timestamp(); k = H.krypto(p, t); assert k["pokal"] == "Flink" and k["z"][1][1:] == ["Der Pokal für Dezember geht an Flink", "+2,1\u00a0% in einem Monat, mehr als jeder andere Bot."], k["z"]
    assert "pokal" not in H.krypto(p, t + 3 * 86400) and "pokal" not in H.krypto(ordner(), t)


def test_woche():
    """Nur am Sonntag und am Montagvormittag. T ist Sonntag, der 27.12.2026, 12:01 Uhr."""
    p = ordner(); k4 = [[T - T % 14400 - 14400 * i, 0, 0, 0, 100 - i] for i in range(60, 0, -1)]
    bot = lambda i, d7, g="trader", tr=(): dict(id=i, n=i.upper() + " (Zusatz)", g=g, d7=d7, tr=[[0, 1, 1, 1, t, 0, v, "", 0, 0, 0] for t, v in tr])
    D = {"px": 100, "kurs_ts": T, "k4": k4, "bots": [bot("a", 5.5, tr=[(T - 86400, 3), (T - 9 * 86400, 1)]), bot("b", -8.25, tr=[(T - 3600, -2)]), bot("m", 90, "kontrolle")], "welt": {"termine": [{"t": T + 86400, "ti": "Zinsentscheid", "w": 1}, {"t": T + 90000, "ti": "Klein", "w": 0}, {"t": T + 9 * 86400, "ti": "Zu weit weg", "w": 1}]}}
    (p / "daten.json").write_text(json.dumps(D), encoding="utf-8"); (p / "daten-eth.json").write_text(json.dumps({**D, "px": 50}), encoding="utf-8")
    sp = ["s", "n", "m", "sek", "kap", "r5"]; Z = [["S%d" % i, "Firma %d" % i, 9, i % 4, 100 if i % 7 == 0 else 1, .01 * (i % 4)] for i in range(80)] + [["X", "Riese", 9, 0, 500, .5], ["Y", "Zweite Notierung", 9 | 64, 0, 500, -.9], ["Z", "Nicht bei TR", 8, 1, 500, -.8]]
    (p / "aktien.json").write_text(json.dumps({"sp": sp, "w": [list(q) for q in zip(*Z)], "sektoren": ["Technik", "Energie", "Finanzen", "Konsum"], "termine": [[T + 2 * 86400, "US-Inflation", ""]]}), encoding="utf-8")
    w = H.daten(p, T)["woche"]; k = w["krypto"]; assert (w["von"], w["bis"]) == ("2026-12-21", "2026-12-27") and k["summe"] == 87.25 and k["n"] == 3 and k["best"] == ["A", 5.5, "a"] and k["schwach"] == ["B", -8.25, "b"] and k["trades"] == [2, 1], k
    assert k["m"][0] == ["Bitcoin", round(100 * (100 / 57 - 1), 2)] and k["m"][1][0] == "Ethereum" and len(k["m"]) == 2 and len(k["t"]) == 7 and k["t"][6] is not None, k          # vor sieben Tagen war die 43. Kerze von hinten gerade fertig
    a = w["aktien"]; assert a["s"][0][0] == "Konsum" and a["s"][-1][0] in ("Technik", "Energie") and a["hoch"] == ["Riese", 50.0, "X"] and a["tief"][2] != "Y" and a["tief"][2] != "Z", a
    assert [n for _, n in w["bald"]] == ["Zinsentscheid", "US-Inflation"] and "hotels" not in w, w["bald"]
    assert H.woche(p, T + 18 * 3600) and H.woche(p, T + 24 * 3600) is None and H.woche(p, T - 86400) is None and H.woche(Path(tempfile.mkdtemp()), T)["bald"] == []
    assert H.preis_woche([100, 200, 1, 210, 7, 105]) == -.5 and H.preis_woche([100, 200, 3, 90]) is None and H.preis_woche([100, 200, 9, 0]) is None


if __name__ == "__main__":
    L = [(n, f) for n, f in list(globals().items()) if n.startswith("test_")]
    for n, f in L: f(); print("ok", n)
    print("%d Tests bestanden" % len(L))
