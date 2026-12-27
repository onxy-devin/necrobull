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
    assert "three" not in s[:4000].lower() and len(s) < 260000 and 'href="krypto.html"' in s and o["bau"] == H.bau()


if __name__ == "__main__":
    L = [(n, f) for n, f in list(globals().items()) if n.startswith("test_")]
    for n, f in L: f(); print("ok", n)
    print("%d Tests bestanden" % len(L))
