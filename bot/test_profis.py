"""Tests fuer profis.py: python3 test_profis.py (keine Internetverbindung noetig, Kurse sind kuenstlich)."""
import math, random
import profis as P


def kuenstlich(tage, seed, start=1700006400):
    """15-Minuten-Kerzen mit wechselnden Trends."""
    rnd = random.Random(seed); p = 40000.0; out = []; drift = 0.0
    for i in range(tage * 96):
        if i % 960 == 0: drift = rnd.choice([-1, 0, 1, 1]) * 0.00025
        o = p; w = [o]
        for _ in range(4): p *= math.exp(rnd.gauss(drift / 4, 0.0016)); w.append(p)
        out.append((start + i * 900, o, max(w), min(w), p))
    return out


def lauf(b, k, bis=None, start=None):
    if bis: k = [x for x in k if x[0] < bis]
    m = P.Markt(P.buendeln(k, P.H4)); fund = [(t, 0.0001 * math.sin(t / 1e6)) for t in range(k[0][0] // 28800 * 28800, k[-1][0], 28800)]
    return P.rechne(b, m, k, start or k[0][0] + 420 * P.TAG, fund, [(k[0][0] + 450 * P.TAG, k[0][0] + 450 * P.TAG + 5400)])


def test_kein_blick_in_die_zukunft():
    k = kuenstlich(620, 1); bis = k[0][0] + 540 * P.TAG + 4500
    for b in P.BOTS:
        ganz, kurz = lauf(b, k), lauf(b, k, bis)
        a = [(t["t"], t["d"], round(t["ein"], 4), t["t_aus"], round(t["netto"], 6)) for t in ganz.trades if t["t_aus"] < bis - 900]
        c = [(t["t"], t["d"], round(t["ein"], 4), t["t_aus"], round(t["netto"], 6)) for t in kurz.trades if t["t_aus"] < bis - 900]
        assert a == c, "%s: Trades aendern sich, wenn die Zukunft fehlt" % b["n"]


def test_konto_geht_auf():
    for seed in (1, 2, 3):
        k = kuenstlich(620, seed)
        for b in P.BOTS:
            K = lauf(b, k); soll = P.START + sum(t["netto"] for t in K.trades) + sum(o["pnl"] for o in K.offen)
            assert abs(soll - K.kurve[-1][1]) < 0.01, "%s: Konto %.4f, Summe der Trades %.4f" % (b["n"], K.kurve[-1][1], soll)
            assert K.kurve[-1][1] > 0


def test_risiko_begrenzt():
    n = 0
    for seed in (4, 5, 6):
        k = kuenstlich(620, seed)
        for b in P.BOTS:
            if b["g"] != "trader" or b["id"] == "neun": continue
            for t in lauf(b, k).trades:
                n += 1; vorher = t["eq"] - t["netto"]; grenze = 0.02 * (5 if b["id"].startswith("turtle") else 1)       # Turtles: 4 Kaeufe mit je 1 %, Stops werden nachgezogen
                assert t["netto"] >= -vorher * grenze * 1.35 - 0.5, "%s verliert %.2f von %.2f (Ein %.0f Aus %.0f)" % (b["n"], t["netto"], vorher, t["ein"], t["aus"])
    assert n > 100


def test_termin_sperre():
    k = kuenstlich(520, 7); m = P.Markt(P.buendeln(k, P.H4)); s0 = k[0][0] + 420 * P.TAG
    frei = P.spiele(P.Keltner(), m, k, s0); assert frei.trades
    zu = [(s0, k[-1][0] + 1)]; K = P.spiele(P.Keltner(), m, k, s0, sperren=zu)
    assert not K.trades and not K.offen and K.skip.get("Termin")


def test_funding_sperre():
    k = kuenstlich(520, 8); m = P.Markt(P.buendeln(k, P.H4)); s0 = k[0][0] + 420 * P.TAG
    heiss = [(t, 0.001) for t in range(k[0][0] // 28800 * 28800, k[-1][0], 28800)]
    K = P.spiele(P.Linie50(), m, k, s0, funding=heiss, faktor=P.trendfaktor(m, heiss)); assert not K.trades and not K.offen


def test_ergebnis_seit():
    k = [(0, 1000.0), (14400, 1010.0), (28800, 990.0), (43200, 1020.0), (50000, 1025.5)]
    assert P._seit(k, 50000 - 14400) == 15.5 and P._seit(k, 50000 - 21600) == 25.5 and P._seit(k, 50000) == 25.5       # genau auf einem Punkt, dazwischen, ab dem Start
    assert P._seit(k, 50001) is None and P._seit([], 10) is None and P._seit([(0, 5.0), (0, 6.0)], 0) == 0.0


def test_indikatoren():
    r = P.Reihe([(i * 86400, i, i + 1, i - 1, i) for i in range(1, 40)], 86400)
    assert r.sma(5)[10] == sum(range(7, 12)) / 5.0 and r.hh(3)[10] == 12 and r.ll(3)[10] == 8 and r.fertig(5 * 86400) == 3
    assert P.buendeln([(0, 1, 5, 1, 2), (14400, 2, 9, 2, 3), (86400, 3, 4, 1, 1)], 86400) == [[0, 1, 9, 1, 3], [86400, 3, 4, 1, 1]]


def test_monate():
    """Pokal des Monats: Anfang und Ende je Kalendermonat nach deutscher Zeit, Trades zaehlen im Monat, in dem sie enden."""
    from datetime import datetime
    t = lambda *a: datetime(*a, tzinfo=P.BERLIN).timestamp()
    class K: kurve = [(t(2026, 12, 5), 1000.0), (t(2026, 12, 31, 23, 59), 1040.0), (t(2027, 1, 1, 0, 0), 1040.0), (t(2027, 1, 20), 936.0), (t(2027, 2, 1, 0, 5), 990.0)]; trades = [{"t_aus": t(2026, 12, 31, 23, 30)}, {"t_aus": t(2027, 1, 1, 0, 30)}, {"t_aus": t(2027, 1, 9)}]
    assert P._monate(K) == [[202612, 1000.0, 1040.0, 1], [202701, 1040.0, 936.0, 2], [202702, 936.0, 990.0, 0]], P._monate(K)
    class L: kurve = []; trades = []
    assert P._monate(L) == []


if __name__ == "__main__":
    for n, f in sorted(globals().items()):
        if n.startswith("test_"): f(); print("ok  ", n)
