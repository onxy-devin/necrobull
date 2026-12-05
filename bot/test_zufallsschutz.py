"""Tests fuer zufallsschutz.py. Aufruf: python bot/test_zufallsschutz.py"""
import math, random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import zufallsschutz as ZS

# 1) exakte Binomial-Schwanzwahrscheinlichkeit: n=10, p=0,5, mindestens 8 Siege = 56/1024
pm = ZS.pmf([0.5] * 10)
assert abs(sum(pm) - 1) < 1e-12
assert abs(ZS.tail_ge(pm, 8) - 56 / 1024.0) < 1e-12
assert ZS.tail_ge(pm, 0) == 1.0 and abs(ZS.tail_ge(pm, 10) - 1 / 1024.0) < 1e-12
# 2) ungleiche Chancen (Poisson-Binomial) stimmen bei gleichen Chancen mit Binomial ueberein, und haben Mittelwert = Summe der Chancen
a, b = ZS.pmf_homogen(12, 1 / 3.0), ZS.pmf_ungleich([1 / 3.0] * 12)
assert max(abs(x - y) for x, y in zip(a, b)) < 1e-12
ps = [0.2, 0.5, 0.7, 0.33]
pu = ZS.pmf_ungleich(ps)
assert abs(sum(pu) - 1) < 1e-12 and abs(sum(k * v for k, v in enumerate(pu)) - sum(ps)) < 1e-12
# 3) Holm und Benjamini-Hochberg: Lehrbuch-Beispiel
p = [0.01, 0.04, 0.03, 0.005]
assert all(abs(x - y) < 1e-12 for x, y in zip(ZS.holm(p), [0.03, 0.06, 0.06, 0.02])), ZS.holm(p)
assert all(abs(x - y) < 1e-12 for x, y in zip(ZS.benjamini_hochberg(p), [0.02, 0.04, 0.04, 0.02])), ZS.benjamini_hochberg(p)
assert max(ZS.holm([0.5] * 5)) <= 1.0 and min(ZS.holm([1e-9] * 3)) < 1e-6
# 4) Kalibrierung: Regeln OHNE Vorteil fallen hoechstens in 5 % der Faelle mit p < 0,05 auf
rnd = random.Random(1)
def regel(n, pw, rr=2.0, fee=0.1, risiko=0.5):
    t = [dict(rr=rr, risiko_pct=risiko, ergebnis="Ziel" if rnd.random() < pw else "Stop") for _ in range(n)]
    return t
ps_null = []
for _ in range(3000):
    k = ZS.aus_trades("x", 0, regel(40, 1 / 3.0), 0.1)
    ps_null.append(k["p"])
anteil = sum(1 for v in ps_null if v < 0.05) / len(ps_null)
assert 0.02 < anteil <= 0.055, anteil                                # diskrete Verteilung: etwas unter 5 %
assert sum(1 for v in ps_null if v < 0.5) / len(ps_null) <= 0.55
# 5) Macht: eine Regel mit echtem Vorteil (50 % Treffer bei R:R 2, 100 Trades) wird erkannt, auch unter 183 Tests
def fest(n, siege, rr=2.0, risiko=0.5):
    return [dict(rr=rr, risiko_pct=risiko, ergebnis="Ziel" if i < siege else "Stop") for i in range(n)]
echte = ZS.aus_trades("echt", 0, fest(100, 50), 0.1)
assert echte["p"] < 1e-3 and abs(echte["mean_r"] - (0.5 - 0.2)) < 1e-9, (echte["p"], echte["mean_r"])
stark = ZS.aus_trades("stark", 0, fest(100, 56), 0.1)
kand = [echte, stark] + [ZS.aus_trades("n%d" % i, 0, regel(60, 1 / 3.0), 0.1) for i in range(181)]
ph = ZS.holm([k["p"] for k in kand]); qb = ZS.benjamini_hochberg([k["p"] for k in kand])
assert ZS.urteil(stark, ph[1], qb[1]) == 4                                   # sehr starker Vorteil besteht auch unter 183 Tests
assert ZS.urteil(echte, ph[0], qb[0]) in (3, 4)                              # mittlerer Vorteil: mindestens ein Hinweis
assert sum(1 for k, a, b in zip(kand[2:], ph[2:], qb[2:]) if ZS.urteil(k, a, b) in (3, 4)) <= 1       # Zufallsregeln fast nie
# 6) Urteile: wenig Trades, Vorteil nur vor Kosten
kl = ZS.aus_trades("klein", 0, regel(5, 1.0), 0.1)
assert ZS.urteil(kl, 0.001, 0.001) == 0
teuer = ZS.aus_trades("teuer", 0, fest(100, 50, risiko=0.05), 0.1)       # Risiko 0,05 % -> Gebuehr 2 R je Trade, Gewinn weg
assert teuer["mean_r"] < 0 and ZS.urteil(teuer, 0.001, 0.001) == 2
# 7) offene Trades zaehlen nicht
t = regel(20, 0.5) + [dict(rr=2.0, risiko_pct=0.5, ergebnis="offen")] * 5
assert ZS.aus_trades("o", 0, t, 0.1)["n"] == 20
# 8) Best-of-N: viele Zufallsregeln -> unauffaellig. Eine echte dazu -> auffaellig
nullen = [ZS.aus_trades("n%d" % i, 0, regel(30, 1 / 3.0), 0.1) for i in range(60)]
b0 = ZS.beste_von_n(nullen, sims=800)
assert b0 and b0["p"] > 0.05, b0["p"]
b1 = ZS.beste_von_n(nullen + [ZS.aus_trades("echt", 0, fest(120, 60), 0.1)], sims=800)
assert b1["p"] < 0.05 and b1["beste"] == "echt", b1
assert ZS.beste_von_n(nullen[:1]) is None
b2 = ZS.beste_von_n(nullen, sims=800)
assert b2["p"] == b0["p"], "gleiche Daten muessen gleiche Ergebnisse geben"
# 9) Sharpe
s = ZS.sharpe([1, 2, 3, 4, 5])
assert abs(s["sr"] - 3 / math.sqrt(2.5)) < 1e-12 and s["n"] == 5
assert ZS.sharpe([1, 1, 1, 1, 1]) is None and ZS.sharpe([1, 2]) is None
# 10) Deflated Sharpe: von Hand nachgerechnet; mehr Versuche -> kleinerer Wert; mehr Sharpe -> groesserer Wert
s = dict(sr=0.2, n=100, skew=0.0, kurt=3.0)
alle = [0.1 * x for x in (-2, -1, 0, 1, 2)] + [0.0] * 5          # Varianz bekannt
N = ZS.NV
mu = sum(alle) / len(alle); v = sum((x - mu) ** 2 for x in alle) / (len(alle) - 1)
sr0 = math.sqrt(v) * ((1 - 0.5772156649) * N.inv_cdf(1 - 1 / 100.0) + 0.5772156649 * N.inv_cdf(1 - 1 / (100 * math.e)))
erwartet = N.cdf((0.2 - sr0) * math.sqrt(99) / math.sqrt(1 - 0 + (3 - 1) / 4.0 * 0.04))
assert abs(ZS.deflated_sharpe(s, alle, 100) - erwartet) < 1e-12
assert ZS.deflated_sharpe(s, alle, 1000) < ZS.deflated_sharpe(s, alle, 10)
assert ZS.deflated_sharpe(dict(s, sr=0.4), alle, 100) > ZS.deflated_sharpe(s, alle, 100)
assert ZS.deflated_sharpe(None, alle, 100) is None
# 11) Monte-Carlo
mc = ZS.monte_carlo([1.0] * 20)
assert mc["f5"] == mc["f50"] == mc["f95"] == round((1.01 ** 20 - 1) * 100, 1) and mc["d95"] == 0 and mc["pm"] == 0
mc = ZS.monte_carlo([-1.0] * 15)
assert mc["pm"] == 100 and mc["d50"] > 10
mc = ZS.monte_carlo([2.0, -1.0] * 10)
assert mc["f5"] <= mc["f50"] <= mc["f95"] and mc["d50"] <= mc["d95"]
assert ZS.monte_carlo([1.0] * 5) is None
assert ZS.monte_carlo([2.0, -1.0] * 10) == ZS.monte_carlo([2.0, -1.0] * 10)
print("Alle Zufallsschutz-Tests bestanden.")
