"""Tests fuer konten.py mit erfundenen Kursen. Aufruf: python bot/test_konten.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import konten as K

def ticks(preise, t0=1_800_000_000):
    return [(t0 + i * 60, p) for i, p in enumerate(preise)]

def lauf(preise, richtung, stop, ziel, **kw):
    tk = ticks(preise); z = [t for t, _ in tk]
    return K.simuliere([dict(t=tk[0][0], richtung=richtung, stop=stop, ziel=ziel)], tk, z, tk[0][0] - 10, **kw)

K.SLIPPAGE_SEITE_PCT = 0.0; K.RISIKO_PCT = 1.0
# 1) Stop, Risiko-Groesse (Einsatz-Limit abgeschaltet): Verlust = 1 % + Gebuehren
K.MAX_EINSATZ_PCT = 100000
r = lauf([100, 100, 99, 99], "LONG", 99, 102)
t = r["trades"][0]
assert abs(t[5] - 1000.0) < 0.01, t           # Position 1000 USDT = 10 USDT Risiko / 1 % Abstand
assert abs(r["pnl"] - (-10 - 1000 * 0.0005 - 990 * 0.0005 * 0.9999)) < 0.05, r["pnl"]
assert t[8] == 0
# 2) Einsatz-Limit 50 %: Position 500, Verlust 5 USDT + Gebuehren
K.MAX_EINSATZ_PCT = 50
r = lauf([100, 100, 99, 99], "LONG", 99, 102)
assert abs(r["trades"][0][5] - 500.0) < 0.01
assert -6.0 < r["pnl"] < -5.0, r["pnl"]
# 3) Ziel (Short): Gewinn
r = lauf([100, 100, 98, 98], "SHORT", 101, 98)
assert r["trades"][0][8] == 1 and r["pnl"] > 0 and r["gewonnen"] == 1
# 4) Stop-Ausstieg zum schlechteren echten Kurs (Luecke)
r = lauf([100, 100, 97, 97], "LONG", 99, 105)
assert r["trades"][0][3] == 97 and r["pnl"] < -14, r["pnl"]
# 5) offene Position: Marktwert statt realisiert
r = lauf([100, 100, 100.5, 100.5], "LONG", 99, 105)
assert r["offen"] and r["n"] == 0 and r["pnl"] > 0
# 6) Trades vor dem Reset zaehlen nicht
tk = ticks([100, 100, 99, 99]); z = [t for t, _ in tk]
r = K.simuliere([dict(t=tk[0][0], richtung="LONG", stop=99, ziel=102)], tk, z, tk[0][0] + 600)
assert r["n"] == 0 and r["guthaben"] == 1000.0
# 7) Zeitausstieg nach 24 Std
p = [100] * (24 * 60 + 5)
r = lauf(p, "LONG", 90, 110)
assert r["trades"][0][8] == 2
# 8) Tageslimit: nach grossem Tagesverlust keine neuen Trades
K.MAX_EINSATZ_PCT = 100000; K.RISIKO_PCT = 2.0
tk = ticks([100, 99, 99, 100, 99, 99, 100, 99, 99]); z = [t for t, _ in tk]
tr = [dict(t=tk[i][0], richtung="LONG", stop=99, ziel=110) for i in (0, 3, 6)]
r = K.simuliere(tr, tk, z, tk[0][0] - 10)
assert r["n"] == 2 and r["uebersprungen"]["Tageslimit"] == 1, (r["n"], r["uebersprungen"])
# 9) Slippage kostet Geld (bei sonst gleichem Trade)
K.MAX_EINSATZ_PCT = 50; K.RISIKO_PCT = 2.5; K.SLIPPAGE_SEITE_PCT = 0.0
a = lauf([100, 100, 98, 98], "SHORT", 101, 98)["pnl"]
K.SLIPPAGE_SEITE_PCT = 0.05
b = lauf([100, 100, 98, 98], "SHORT", 101, 98)["pnl"]
assert b < a and abs((a - b) - 2 * 0.0005 * 500) < 0.05, (a, b)
# 10) Standard: Risiko 2,5 %, Einsatz 50 %: Position haengt nur vom Limit ab, wenn der Stop eng ist
K.__dict__.update(RISIKO_PCT=2.5, MAX_EINSATZ_PCT=50.0, SLIPPAGE_SEITE_PCT=0.0)
r = lauf([100, 100, 99, 99], "LONG", 99, 102)
assert abs(r["trades"][0][5] - 500.0) < 0.01
# weiter Stop (10 %): Risiko-Limit gilt: Verlust ~25 USDT
r = lauf([100, 100, 90, 90], "LONG", 90, 120)
assert abs(r["trades"][0][5] - 250.0) < 0.5 and -26.5 < r["trades"][0][6] < -24.5, r["trades"][0]
print("Alle Konto-Tests bestanden.")

# ---------------------------------------------------------------- Funding (neu)
K.__dict__.update(RISIKO_PCT=2.5, MAX_EINSATZ_PCT=50.0, SLIPPAGE_SEITE_PCT=0.0, GEBUEHR_SEITE_PCT=0.05)
T0 = 1_800_000_000
def mit_funding(preise, richtung, stop, ziel, fund):
    tk = ticks(preise); z = [t for t, _ in tk]
    return K.simuliere([dict(t=tk[0][0], richtung=richtung, stop=stop, ziel=ziel)], tk, z, tk[0][0] - 10, funding=fund)
flach = [100.0] * 5 + [102.0, 102.0]                 # Ziel (Long) nach 5 Minuten: Position 500 USDT
# 11) Long zahlt bei positiver Rate, Short bekommt
f = [(T0 + 120, 0.0001)]                              # ein Zeitpunkt, waehrend die Position offen ist
r0 = mit_funding(flach, "LONG", 99, 102, None)
r1 = mit_funding(flach, "LONG", 99, 102, f)
assert abs((r0["pnl"] - r1["pnl"]) - 500 * 0.0001) < 0.001, (r0["pnl"], r1["pnl"])
assert r1["funding_n"] == 1 and abs(r1["funding"] - 0.05) < 0.001 and r1["fund_ok"] and not r0["fund_ok"]
assert abs(r1["fund_long"] - 0.05) < 0.001 and r1["fund_short"] == 0
tief = [100.0] * 5 + [98.0, 98.0]
s0 = mit_funding(tief, "SHORT", 101, 98, None); s1 = mit_funding(tief, "SHORT", 101, 98, f)
assert abs((s1["pnl"] - s0["pnl"]) - 500 * 0.0001) < 0.001, (s0["pnl"], s1["pnl"])       # Short bekommt Geld
assert s1["funding"] < 0 and abs(s1["fund_short"] + 0.05) < 0.001
# 12) negative Rate dreht es um
r2 = mit_funding(flach, "LONG", 99, 102, [(T0 + 120, -0.0002)])
assert r2["pnl"] > r0["pnl"] and abs(r2["funding"] + 0.1) < 0.001
# 13) Zeitpunkt vor dem Einstieg oder nach dem Ausstieg zaehlt nicht; Zeitpunkt genau beim Ausstieg zaehlt, genau beim Einstieg nicht
tk = ticks(flach); t_ein = tk[0][0]; t_aus = tk[5][0]
for fz, erwartet in [((t_ein - 60, 0.0001), 0), ((t_aus + 60, 0.0001), 0), ((t_ein, 0.0001), 0), ((t_aus, 0.0001), 1)]:
    assert mit_funding(flach, "LONG", 99, 102, [fz])["funding_n"] == erwartet, fz
# 14) mehrere Zeitpunkte addieren sich
r3 = mit_funding(flach, "LONG", 99, 102, [(T0 + 60, 0.0001), (T0 + 180, 0.0001), (T0 + 240, 0.0001)])
assert r3["funding_n"] == 3 and abs(r3["funding"] - 0.15) < 0.001
# 15) Zeile des Trades hat Funding als letzte Spalte; Bilanz stimmt: brutto - Gebuehr - Slippage - Funding = Gewinn
assert r3["trades"][0][11] == round(r3["funding"], 3)
K.SLIPPAGE_SEITE_PCT = 0.02
r4 = mit_funding(flach, "LONG", 99, 102, [(T0 + 120, 0.0003)])
assert abs(r4["brutto"] - r4["gebuehren"] - r4["slippage"] - r4["funding"] - r4["pnl"]) < 0.02, r4
# 16) offene Position traegt das bisherige Funding
r5 = mit_funding([100, 100, 100, 100], "LONG", 90, 110, [(T0 + 120, 0.001)])
assert r5["offen"] and abs(r5["offen"]["funding"] - 0.25) < 0.01
# 17) Was-waere-wenn: andere Gebuehr
a = mit_funding(flach, "LONG", 99, 102, None)["pnl"]
tk = ticks(flach); z = [t for t, _ in tk]
b = K.simuliere([dict(t=tk[0][0], richtung="LONG", stop=99, ziel=102)], tk, z, tk[0][0] - 10, gebuehr_pct=0.0, slip_pct=0.0)["pnl"]
assert b > a
print("Alle Funding-Tests bestanden.")
