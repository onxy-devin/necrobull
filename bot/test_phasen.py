"""Tests fuer phasen.py. Aufruf: python bot/test_phasen.py"""
import random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import phasen as PH, strategie_labor as SL

def ticks(fn, tage=6, seed=3):
    r = random.Random(seed); p = 50000.0; out = []
    for i in range(tage * 1440):
        p *= 1 + fn(i) + r.gauss(0, 0.0004)
        out.append((1_800_000_000 + i * 60, p))
    return out

def phasen_von(tk):
    k = SL.kerzen(tk); d = SL.vorbereiten(k)
    return k, d, PH.klassifiziere(d["c"], d["atr"], SL._adx(d), SL.E(d, 20), SL.E(d, 50))

# 1) starker Aufwaertstrend -> Trend aufwaerts dominiert, nie Trend abwaerts
k, d, ph = phasen_von(ticks(lambda i: 0.0004))
nutz = [p for p in ph if p >= 0]
assert nutz.count(0) > 0.6 * len(nutz) and nutz.count(1) == 0, (nutz.count(0), len(nutz))
# 2) starker Abwaertstrend -> umgekehrt
k, d, ph = phasen_von(ticks(lambda i: -0.0004))
nutz = [p for p in ph if p >= 0]
assert nutz.count(1) > 0.6 * len(nutz) and nutz.count(0) == 0
# 3) Seitwaerts (Rueckkehr zur Mitte) -> kaum Trend
k, d, ph = phasen_von(ticks(lambda i: 0.0))
nutz = [p for p in ph if p >= 0]
assert (nutz.count(2) + nutz.count(3)) > 0.4 * len(nutz) and (nutz.count(0) + nutz.count(1)) < 0.4 * len(nutz), [nutz.count(c) for c in range(5)]
# 4) Vorlauf: die ersten Kerzen haben keine Phase
assert all(p == -1 for p in ph[:PH.WARMUP])
# 5) KEIN Blick in die Zukunft: Phase der Kerze i aendert sich nicht, wenn spaetere Kerzen fehlen
tk = ticks(lambda i: 0.0003 if (i // 1500) % 2 == 0 else -0.0003, tage=8)
k, d, voll = phasen_von(tk)
for i in (150, 260, 400, 520, len(k) - 1):
    kk = k[:i + 1]; dd = SL.vorbereiten(kk)
    teil = PH.klassifiziere(dd["c"], dd["atr"], SL._adx(dd), SL.E(dd, 20), SL.E(dd, 50))
    assert teil == voll[:i + 1], "Phase haengt von der Zukunft ab bei Kerze %d" % i
assert len(set(voll)) >= 3, set(voll)
# 6) Hysterese: ein ADX, der zwischen 20 und 25 pendelt, laesst die Phase nicht springen
n = 200
c = [100.0 + 0.1 * i for i in range(n)]; atr = [0.5] * n
e20 = [x - 0.1 for x in c]; e50 = [x - 0.5 for x in c]
adx = [30.0] * 100 + [24.0, 21.0] * 50
ph = PH.klassifiziere(c, atr, adx, e20, e50)
assert set(ph[100:]) == {0}, set(ph[100:])                 # bleibt im Trend, solange ADX nicht unter 20 faellt
adx2 = [30.0] * 100 + [19.0] * 100
assert set(PH.klassifiziere(c, atr, adx2, e20, e50)[110:]) <= {2, 3}
adx3 = [22.0] * 200                                         # nie ein Trend gestartet -> Uebergang
assert set(PH.klassifiziere(c, atr, adx3, e20, e50)[100:]) == {4}
# 7) Regel-Einteilung: jede Regel hat eine Gruppe, bekannte Faelle stimmen
namen = [n for n, _ in SL.STRATEGIEN]
g = {n: PH.gruppe(n) for n in namen}
assert g["EMA-Kreuzung 9/21"] == 0 and g["Ausbruch 20 Kerzen"] == 0 and g["Turtle 20 + EMA 100 + ADX 20"] == 0 and g["Supertrend (ATR 10 x 3) Wechsel"] == 0
assert g["RSI-Umkehr 30/70"] == 1 and g["Bollinger-Rueckkehr (2,0)"] == 1 and g["Gummiband (2,5 ATR von EMA 20)"] == 1 and g["Falscher Ausbruch 20 (Fakeout)"] == 1
assert g["RSI 30/70, nur LONG"] == 1 and g["Verschlingende Kerze"] == 1 and g["Verschlingende Kerze mit Trend"] == 0 and g["RSI 50 mit Trend (EMA 50)"] == 0
assert g["Zufall (Kontrollgruppe)"] == 2 and PH.gruppe("Waechter aktuell (Mindestgewinn 1 %)") == 2
assert sum(1 for v in g.values() if v == 2) == 1 and 15 <= sum(1 for v in g.values() if v == 1) <= 22 and sum(1 for v in g.values() if v == 0) >= 25
# 8) Filter streicht nur, aendert nie: gefilterte Signale sind eine Teilmenge der Original-Signale
k, d, ph = phasen_von(ticks(lambda i: 0.0002 if (i // 1200) % 2 else -0.0002, tage=8))
for name, regel in SL.STRATEGIEN[:25]:
    gr = PH.gruppe(name)
    if gr not in PH.ERLAUBT:
        continue
    f = PH.filtere(regel, ph, PH.ERLAUBT[gr])
    for i in range(60, len(k)):
        a, b = regel(d, i), f(d, i)
        assert b is None or b == a
        if ph[i] not in PH.ERLAUBT[gr]:
            assert b is None
        else:
            assert b == a
print("Alle Phasen-Tests bestanden.")
