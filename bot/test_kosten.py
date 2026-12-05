"""Tests fuer kosten.py (ohne Internet). Aufruf: python bot/test_kosten.py"""
import json, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kosten as KO

KO.CACHE = Path(tempfile.mkdtemp()) / "funding.json"
# 1) Abruf mit zwei Seiten (after-Parameter) und Zusammenfuehren, realizedRate hat Vorrang, leere realizedRate faellt auf fundingRate zurueck
seiten = {}
def fake(url):
    seiten[url] = 1
    if "after=" not in url:
        return {"data": [{"fundingTime": str(3000 * 1000), "fundingRate": "0.0001", "realizedRate": "0.00012"},
                         {"fundingTime": str(2000 * 1000), "fundingRate": "0.0002", "realizedRate": ""}]}
    assert "after=%d" % (2000 * 1000) in url, url
    return {"data": [{"fundingTime": str(1000 * 1000), "fundingRate": "-0.0003", "realizedRate": "-0.0003"}]}
KO._holen = fake
f = KO.lade_funding(1000)
assert f == [(1000, -0.0003), (2000, 0.0002), (3000, 0.00012)], f
assert len(seiten) == 2
# 2) ab_ts erreicht -> keine weitere Seite
seiten.clear()
f = KO.lade_funding(2500)
assert len(seiten) == 1 and f[0][0] == 2000
# 3) Fehler -> Zwischenspeicher (frisch) wird benutzt, alter Zwischenspeicher nicht
def kaputt(url):
    raise OSError("kein Netz")
KO._holen = kaputt
assert KO.lade_funding(500) == [(2000, 0.0002), (3000, 0.00012)]       # Stand der letzten erfolgreichen Abfrage (Test 2)
c = json.loads(KO.CACHE.read_text()); c["ts"] = int(time.time()) - 5 * 86400; KO.CACHE.write_text(json.dumps(c))
assert KO.lade_funding(500) is None
KO.CACHE.unlink()
assert KO.lade_funding(500) is None
# 4) uebersicht: Summen, Hinweise, Was-waere-wenn
def konto(n, nt, br, geb, sl, fu, p, vol):
    return dict(n=n, nt=nt, br=br, geb=geb, sl=sl, fu=fu, p=p, vol=vol, fn=nt, fl=0.0, fs=0.0)       # p = Konto-Gewinn inkl. offener Position
orig = [konto("A", 20, 30.0, 8.0, 3.0, 1.0, 18.0, 5000), konto("B", 20, 10.0, 8.0, 3.0, 1.0, -2.0, 5000),
        konto("C", 20, -5.0, 8.0, 3.0, 1.0, -17.0, 5000), konto("D", 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)]
ko = KO.uebersicht(dict(param=dict(gebuehr=0.05, slip=0.02), orig=orig, lern=[]), [(100, 0.0001), (200, 0.0002)], 0)
o = ko["orig"]
assert (o["br"], o["geb"], o["sl"], o["fu"], o["p"]) == (35.0, 24.0, 9.0, 3.0, -1.0) and o["trades"] == 60 and o["gesamt"] == -1.0
# offene Position: Konto-Gewinn weicht vom Netto der beendeten Trades ab -> eigener Posten
ko2 = KO.uebersicht(dict(param=dict(gebuehr=0.05, slip=0.02), orig=[konto("E", 10, 5.0, 1.0, 1.0, 0.0, 2.5, 1000)], lern=[]), None, 0)
assert ko2["orig"]["p"] == 3.0 and ko2["orig"]["gesamt"] == 2.5
h = {b["n"]: b["h"] for b in o["bots"]}
assert h == {"A": 3, "B": 1, "C": 2, "D": 0}, h                          # Plus / Kosten fressen Gewinn / schon vorher Minus / ohne Trade
assert abs([b for b in o["bots"] if b["n"] == "A"][0]["anteil"] - 100 * 12.0 / 5000) < 1e-9
assert ko["funding_ok"] and ko["f_n"] == 2 and abs(ko["f_schnitt"] - 0.00015) < 1e-12
sz = {s["n"]: s for s in ko["szen"]}
assert abs(sz[KO.SZENARIEN[0][0]]["p"] - (35 - 24 - 9 - 3)) < 1e-9      # aktueller Fall = Summe der Netto-Werte der Bots mit Trades
assert abs(sz[KO.SZENARIEN[-1][0]]["p"] - 35.0) < 1e-9                   # ohne Kosten = Brutto
assert sz[KO.SZENARIEN[1][0]]["p"] > sz[KO.SZENARIEN[0][0]]["p"] > sz[KO.SZENARIEN[2][0]]["p"]   # Maker besser als Taker besser als Spot-Gebuehr
# 5) ohne Funding-Daten
ko = KO.uebersicht(dict(param=dict(gebuehr=0.05, slip=0.02), orig=orig, lern=[]), None, 0)
assert ko["funding_ok"] is False and "f_n" not in ko
print("Alle Kosten-Tests bestanden.")
