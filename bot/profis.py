"""Profi-Bots fuer NecroBull (nur Paper Trading, keine Anlageberatung, es werden KEINE Orders gesendet).

Jeder Bot startet mit 1.000 USDT Spielgeld und handelt BTC nach oeffentlich bekannten Regeln von
professionellen Tradern oder nach der Funktionsweise der fertigen OKX-Bots. Die genannten Personen und
Firmen haben mit diesem Projekt nichts zu tun, nachgebaut sind nur ihre veroeffentlichten Regeln.

Unterschied zu den alten 15-Minuten-Regeln: Entscheidungen fallen auf 4-Stunden-, Tages- und Wochenkerzen.
Darum sind die Kursziele gross (mehrere Prozent statt wenige Zehntel) und die Gebuehren fallen kaum ins Gewicht.

Aufbau
- Reihe, Markt     Kerzen und Indikatoren (nur Vergangenheit)
- Konto            Geld, Gebuehren, Slippage, Funding, Drawdown-Bremse
- Regel-Klassen    entscheiden am Ende einer Kerze ueber Einstieg, Stop, Ziel, Ausstieg
- spiele()         spielt eine Trader-Regel durch (kein Blick in die Zukunft)
- grid/dca/...     Ablaeufe der fertigen OKX-Bots
- rechne_alle()    alle Bots, Ergebnis als Daten fuer die Website
Nur Python-Standardbibliothek, laeuft auf dem Mac und bei GitHub."""
import bisect, math
from collections import deque
from datetime import datetime
from zoneinfo import ZoneInfo

H4, TAG, WOCHE = 14400, 86400, 604800

# ================================================================ Risikomanagement (gilt fuer alle Trader-Bots)
START = 1000.0            # USDT je Bot
RISIKO_PCT = 2.0          # hoechster Verlust pro Trade in % des Kontos, wenn der Stop greift
MAX_HEBEL = 2.0           # Positionswert hoechstens so viel mal Konto
GEB_TAKER = 0.05          # % je Seite, OKX Perpetual Standard
GEB_MAKER = 0.02          # % je Seite, OKX Perpetual Limit-Order
GEB_SPOT = 0.10           # % je Seite, OKX Spot
GEB_SPOT_M = 0.08         # % je Seite, OKX Spot Limit-Order
SLIP = 0.02               # % je Seite, Annahme fuer Marktorders
FUNDING_ERSATZ = 0.0001   # je 8 Std, falls keine echte Rate bekannt ist (Long zahlt)
BREMSE_JE = 10.0          # Drawdown-Bremse der Turtles: je 10 % Rueckgang vom Hoechststand ...
BREMSE_FAKTOR = 0.8       # ... 20 % kleinere Positionen
GEGEN_TREND = 0.5         # halbes Risiko, wenn 50- und 200-Tage-Linie dagegen sprechen
SPERRE_VOR, SPERRE_NACH = 1800, 3600   # Termin-Sperre in Sekunden (wie GESETZ Notstopp: 30 Min vorher bis 60 Min nachher)
FUND_HEISS, FUND_KALT = 0.0005, -0.0002  # Funding-Sperre (wie Telegram-Steuerung): kein Long ab +0,05 %, kein Short ab -0,02 %


# ================================================================ Kerzen
class Reihe:
    """Kerzenreihe mit Indikatoren. bars = [(t_open, o, h, l, c), ...], sec = Laenge einer Kerze."""

    def __init__(s, bars, sec):
        s.sec = sec; s.t = [int(b[0]) for b in bars]
        s.o = [float(b[1]) for b in bars]; s.h = [float(b[2]) for b in bars]
        s.l = [float(b[3]) for b in bars]; s.c = [float(b[4]) for b in bars]
        s.n = len(bars); s._m = {}

    def fertig(s, ts):
        """Index der letzten abgeschlossenen Kerze zum Zeitpunkt ts (-1 = keine)."""
        return bisect.bisect_right(s.t, ts - s.sec) - 1

    def _hol(s, key, fn):
        if key not in s._m: s._m[key] = fn()
        return s._m[key]

    def sma(s, n):
        def f():
            out, q = [None] * s.n, 0.0
            for i, x in enumerate(s.c):
                q += x
                if i >= n: q -= s.c[i - n]
                if i >= n - 1: out[i] = q / n
            return out
        return s._hol(("sma", n), f)

    def ema(s, n):
        def f():
            a, e, out = 2.0 / (n + 1), None, []
            for x in s.c:
                e = x if e is None else e + a * (x - e)
                out.append(e)
            return out
        return s._hol(("ema", n), f)

    def _tr(s):
        return s._hol(("tr",), lambda: [s.h[0] - s.l[0]] + [max(s.h[i], s.c[i - 1]) - min(s.l[i], s.c[i - 1]) for i in range(1, s.n)] if s.n else [])

    def atr(s, n=14):
        """Durchschnittliche Schwankung einer Kerze (Wilder)."""
        def f():
            out, a = [], None
            for i, x in enumerate(s._tr()):
                a = x if a is None else (a * min(i, n - 1) + x) / min(i + 1, n)
                out.append(a)
            return out
        return s._hol(("atr", n), f)

    def _roll(s, w, n, sign):
        out, q = [None] * s.n, deque()
        for i, x in enumerate(w):
            while q and sign * w[q[-1]] <= sign * x: q.pop()
            q.append(i)
            if q[0] <= i - n: q.popleft()
            if i >= n - 1: out[i] = w[q[0]]
        return out

    def hh(s, n): return s._hol(("hh", n), lambda: s._roll(s.h, n, 1))      # hoechstes Hoch der letzten n Kerzen
    def ll(s, n): return s._hol(("ll", n), lambda: s._roll(s.l, n, -1))     # tiefstes Tief
    def hc(s, n): return s._hol(("hc", n), lambda: s._roll(s.c, n, 1))      # hoechster Schlusskurs
    def lc(s, n): return s._hol(("lc", n), lambda: s._roll(s.c, n, -1))     # tiefster Schlusskurs

    def rsi(s, n=14):
        def f():
            out, g, v = [50.0] * s.n, 0.0, 0.0
            for i in range(1, s.n):
                d = s.c[i] - s.c[i - 1]; m = min(i, n)
                g = (g * (m - 1) + max(d, 0.0)) / m; v = (v * (m - 1) + max(-d, 0.0)) / m
                out[i] = 50.0 if i < n else 100.0 if v == 0 else 100 - 100 / (1 + g / v)
            return out
        return s._hol(("rsi", n), f)

    def boll(s, n=20, k=2.0):
        """(Mitte, oben, unten, Bandbreite)."""
        def f():
            mi, ob, un, br = [None] * s.n, [None] * s.n, [None] * s.n, [None] * s.n
            for i in range(n - 1, s.n):
                w = s.c[i - n + 1:i + 1]; m = sum(w) / n
                sd = math.sqrt(sum((x - m) ** 2 for x in w) / n)
                mi[i], ob[i], un[i], br[i] = m, m + k * sd, m - k * sd, 2 * k * sd / m
            return mi, ob, un, br
        return s._hol(("boll", n, k), f)

    def supertrend(s, n=10, k=3.0):
        """(Richtung 1/-1, Linie)."""
        def f():
            a = s.atr(n); ri, li = [1] * s.n, [0.0] * s.n; ub = lb = None; r = 1
            for i in range(s.n):
                m = (s.h[i] + s.l[i]) / 2; u, l_ = m + k * a[i], m - k * a[i]
                if i:
                    ub = u if u < ub or s.c[i - 1] > ub else ub
                    lb = l_ if l_ > lb or s.c[i - 1] < lb else lb
                    if r == 1 and s.c[i] < lb: r = -1; ub = u
                    elif r == -1 and s.c[i] > ub: r = 1; lb = l_
                else: ub, lb = u, l_
                ri[i], li[i] = r, lb if r == 1 else ub
            return ri, li
        return s._hol(("st", n, k), f)

    def vol(s, n=90):
        """Schwankung pro Jahr aus den letzten n Tagesrenditen (nur fuer Tageskerzen)."""
        def f():
            r = [0.0] + [math.log(s.c[i] / s.c[i - 1]) for i in range(1, s.n)]; out = [None] * s.n
            for i in range(n, s.n):
                w = r[i - n + 1:i + 1]; m = sum(w) / n
                out[i] = math.sqrt(sum((x - m) ** 2 for x in w) / (n - 1) * 365)
            return out
        return s._hol(("vol", n), f)

    def macdh(s):
        """MACD-Histogramm 12/26/9."""
        def f():
            e, out = None, []
            for a, b in zip(s.ema(12), s.ema(26)):
                z = a - b; e = z if e is None else e + 0.2 * (z - e); out.append(z - e)
            return out
        return s._hol(("macdh",), f)


def buendeln(bars, sec, versatz=0):
    """Fasst feinere Kerzen zu groesseren zusammen (UTC-Raster)."""
    out, k = [], None
    for b in bars:
        x = (int(b[0]) - versatz) // sec
        if x != k: k = x; out.append([x * sec + versatz, b[1], b[2], b[3], b[4]])
        else:
            z = out[-1]
            if b[2] > z[2]: z[2] = b[2]
            if b[3] < z[3]: z[3] = b[3]
            z[4] = b[4]
    return out


def kerzen_aus_ticks(ticks, sec):
    """ticks: sortierte Liste (ts, Preis)."""
    return buendeln([(t, p, p, p, p) for t, p in ticks], sec)


class Markt:
    """Alle Zeitebenen aus 4-Stunden-Kerzen."""

    def __init__(s, k4):
        s.k4 = Reihe(k4, H4)
        s.k1 = Reihe(buendeln(k4, TAG), TAG)
        s.kw = Reihe(buendeln(k4, WOCHE, 4 * TAG), WOCHE)      # der 01.01.1970 war ein Donnerstag, +4 Tage = Montag


# ================================================================ Konto
class Konto:
    def __init__(s, funding=None):
        s.bar = START; s.spitze = START; s.dd = 0.0; s.geb = s.fund = 0.0
        s.trades = []; s.kurve = []; s.skip = {}; s.offen = []; s.naechste = []; s.kurs = None
        s.fz = [t for t, _ in funding] if funding else []
        s.fr = [r for _, r in funding] if funding else []

    def rate(s, ts, d=1):
        """Funding-Rate zum Zeitpunkt. Ist keine echte Rate bekannt, zahlen Longs den Ersatzwert und Shorts bekommen nichts (vorsichtig)."""
        i = bisect.bisect_left(s.fz, ts - 1800)
        return s.fr[i] if i < len(s.fz) and abs(s.fz[i] - ts) <= 1800 else FUNDING_ERSATZ if d > 0 else 0.0

    def merke(s, ts, wert):
        s.spitze = max(s.spitze, wert); s.dd = max(s.dd, 100 * (s.spitze - wert) / s.spitze); s.kurve.append((ts, wert))

    def bremse(s, wert):
        return BREMSE_FAKTOR ** int(100 * (s.spitze - wert) / s.spitze / BREMSE_JE) if s.spitze > 0 else 1.0


class Pos:
    __slots__ = ("d", "menge", "ein", "t", "stop", "ziele", "stop0", "ein0", "geb", "fund", "teile", "best", "info", "erl", "menge0", "aus_wert", "risiko", "ziel0")
    def wert(s, p): return s.erl + s.menge * (p - s.ein) * s.d


class Lage:
    """Was eine Regel am Kerzenende sehen darf."""
    __slots__ = ("m", "i4", "i1", "iw", "neu1", "neuw", "p", "ts")


# ================================================================ Ablauf fuer Trader-Bots
def spiele(regel, m, fein, start_ts, funding=None, sperren=None, faktor=None):
    """fein: feine Kerzen (t_open, o, h, l, c). sperren: [(von, bis)] ohne neue Einstiege.
    faktor(ts, richtung) -> (Risiko-Faktor, Grund)."""
    K = Konto(funding); pos = None; orders = []; R = RISIKO_PCT * regel.risiko
    x = Lage(); x.m = m; k4, k1, kw = m.k4, m.k1, m.kw
    i4 = i1 = iw = -9; naechst = 0; lf = None; slip = SLIP / 100.0
    sp = sorted(sperren or []); sv = [a for a, _ in sp]
    regel.start(m)

    def gesperrt(ts):
        i = bisect.bisect_right(sv, ts) - 1
        return i >= 0 and ts <= sp[i][1]

    def zaehle(g): K.skip[g] = K.skip.get(g, 0) + 1

    def schliesse(ts, preis, grund, markt=True):
        nonlocal pos
        q = pos.menge; px = preis * (1 - pos.d * slip) if markt else preis
        g = q * px * (GEB_TAKER if markt else GEB_MAKER) / 100.0; gew = q * (px - pos.ein) * pos.d
        K.bar += gew - g; K.geb += g; pos.geb += g; pos.erl += gew; pos.menge = 0.0
        netto = pos.erl - pos.geb - pos.fund
        K.trades.append(dict(t=pos.t, d=pos.d, ein=pos.ein, aus=px, t_aus=ts, wert=pos.menge0 * pos.ein, netto=netto, geb=pos.geb, fund=pos.fund,
                             grund=grund, r=netto / pos.risiko if pos.risiko else 0.0, stop=pos.stop0, ziel=pos.ziel0, eq=K.bar))
        pos = None; regel.zu(K.trades[-1])

    def oeffne(ts, preis, d, stop, ziel, info):
        nonlocal pos
        px = preis * (1 + d * slip); dist = (px - stop) * d
        if dist <= px * 0.002: return False
        f, grund = (1.0, None) if faktor is None else faktor(ts, d)
        if f <= 0: zaehle(grund or "Sperre"); return False
        menge = min(K.bar * R / 100.0 * K.bremse(K.bar) * f / dist, K.bar * MAX_HEBEL / px)
        if menge * px < 10: return False
        g = menge * px * GEB_TAKER / 100.0; K.bar -= g; K.geb += g
        p = Pos(); p.d, p.menge, p.ein, p.t, p.stop, p.stop0, p.ein0 = d, menge, px, ts, stop, stop, px
        p.ziele = ziel; p.ziel0 = ziel; p.geb, p.fund, p.erl, p.teile, p.best, p.info, p.menge0, p.aus_wert = g, 0.0, 0.0, 1, px, info or {}, menge, 0.0
        p.risiko = menge * dist; pos = p
        return True

    def aufstocken(ts, preis, stop):
        px = preis * (1 + pos.d * slip); dist = (px - stop) * pos.d; eq = K.bar + pos.menge * (preis - pos.ein) * pos.d
        q = min(pos.menge0 / pos.teile, max(0.0, eq * MAX_HEBEL / px - pos.menge))
        if dist <= px * 0.002 or q * px < 10: return
        g = q * px * GEB_TAKER / 100.0; K.bar -= g; K.geb += g; pos.geb += g
        pos.ein = (pos.ein * pos.menge + px * q) / (pos.menge + q); pos.menge += q; pos.menge0 += q; pos.teile += 1
        if (stop - pos.stop) * pos.d > 0: pos.stop = stop

    for t, o, h, l, c in fein:
        if t < start_ts: continue
        if t >= naechst:                                   # eine 4-Stunden-Kerze ist fertig
            naechst = (t // H4 + 1) * H4
            a4, a1, aw = k4.fertig(t), k1.fertig(t), kw.fertig(t)
            x.neu1, x.neuw = a1 != i1, aw != iw; i4, i1, iw = a4, a1, aw
            x.i4, x.i1, x.iw, x.p, x.ts = i4, i1, iw, o, t
            K.merke(t, K.bar + (pos.menge * (o - pos.ein) * pos.d if pos else 0.0))
            if regel.tf == "4h" or (regel.tf == "1d" and x.neu1) or (regel.tf == "1w" and x.neuw):
                orders = []
                for a in regel.bar(x, pos) or []:
                    if a[0] == "raus" and pos: schliesse(t, o, a[1])
                    elif a[0] == "stop" and pos:
                        if (a[1] - pos.stop) * pos.d > 0: pos.stop = a[1]     # Stop wird nur nachgezogen, nie gelockert
                    elif a[0] == "markt" and not pos:
                        if gesperrt(t): orders.append(("order", a[1], o, a[2], a[3], a[4])); zaehle("Termin")
                        else: oeffne(t, o, a[1], a[2], a[3], a[4])
                    elif a[0] in ("order", "plus"): orders.append(a)
        if t // 28800 != lf:                               # Funding um 00, 08 und 16 Uhr UTC
            lf = t // 28800
            if pos and pos.t < lf * 28800:
                f = pos.menge * o * K.rate(lf * 28800, pos.d) * pos.d; K.bar -= f; K.fund += f; pos.fund += f
        if pos:                                            # erst der Stop (vorsichtig), dann das Ziel
            d = pos.d; grund = "Stop" if (pos.stop - pos.ein) * d <= 0 else "Gewinn gesichert"
            if (o - pos.stop) * d <= 0: schliesse(t, o, grund)
            elif ((l if d > 0 else h) - pos.stop) * d <= 0: schliesse(t, pos.stop, grund)
            elif pos.ziele and ((h if d > 0 else l) - pos.ziele) * d >= 0:
                schliesse(t, pos.ziele if (pos.ziele - o) * d > 0 else o, "Ziel", markt=False)
            else: pos.best = max(pos.best, h) if d > 0 else min(pos.best, l)
        if orders:
            for a in list(orders):
                d, lev, stop = a[1], a[2], a[3]
                if ((h if d > 0 else l) - lev) * d < 0: continue
                px = o if (o - lev) * d > 0 else lev
                if a[0] == "plus":
                    if pos and pos.d == d: orders.remove(a); aufstocken(t, px, stop)
                    continue
                if pos: continue
                if gesperrt(t): continue                    # nach der Sperre wird neu geprueft
                if (px - lev) * d > 0.5 * abs(lev - stop): orders.remove(a); zaehle("zu weit weg"); continue   # nicht hinterherlaufen
                orders.remove(a)
                if oeffne(t, px, d, stop, a[4], a[5]):
                    if ((l if d > 0 else h) - pos.stop) * d <= 0: schliesse(t, pos.stop, "Stop"); orders = []
                    else: orders = list(regel.nachkauf(pos))
                    break
    if fein:
        t, c = fein[-1][0], fein[-1][4]; K.kurs = c
        K.merke(t, K.bar + (pos.menge * (c - pos.ein) * pos.d if pos else 0.0))
        x.p, x.ts = c, t; x.i4, x.i1, x.iw = k4.fertig(t), k1.fertig(t), kw.fertig(t)
        if pos:
            K.offen = [dict(d=pos.d, t=pos.t, ein=pos.ein, stop=pos.stop, ziel=pos.ziele, menge=pos.menge, wert=pos.menge * c, geb=pos.geb + pos.fund,
                            pnl=pos.menge * (c - pos.ein) * pos.d - pos.geb - pos.fund, teile=pos.teile)]
        elif i4 > 0:
            K.naechste = [(a[1], a[2], "sofort") for a in orders if a[0] == "order"] or regel.naechste(x)
    return K


class Regel:
    """Basis: bar() liefert am Kerzenende Aktionen:
    ('markt', richtung, stop, ziel, info) / ('order', richtung, ausloeser, stop, ziel, info) / ('plus', richtung, ausloeser, stop)
    / ('stop', preis) / ('raus', grund)"""
    tf = "1d"; risiko = 1.0
    def start(s, m): pass
    def bar(s, x, p): return []
    def zu(s, trade): pass
    def nachkauf(s, p): return []
    def naechste(s, x): return []        # [(richtung, kurs, 'Tagesschluss' | '4h-Schluss' | 'sofort')]


class Turtle(Regel):
    """Richard Dennis: Ausbruch aus der n-Tage-Spanne, Ausstieg an der m-Tage-Gegenseite, Stop 2 N, bis zu 3 Nachkaeufe je 0,5 N."""
    risiko = 0.5
    def __init__(s, n, m, skip): s.n, s.m, s.skip = n, m, skip
    def start(s, m): s.gewinn = {1: False, -1: False}
    def zu(s, tr): s.gewinn[tr["d"]] = tr["netto"] > 0
    def bar(s, x, p):
        k, i = x.m.k1, x.i1
        if i < 60: return []
        N = k.atr(20)[i]
        if p: return [("stop", k.ll(s.m)[i] if p.d > 0 else k.hh(s.m)[i])] + s.nachkauf(p)
        out = []
        for d in (1, -1):
            n = 55 if s.skip and s.gewinn[d] else s.n        # nach einem Gewinn wartet System 1 auf den 55-Tage-Ausbruch
            lev = k.hh(n)[i] if d > 0 else k.ll(n)[i]
            out.append(("order", d, lev, lev - d * 2 * N, None, {"N": N}))
        return out
    def nachkauf(s, p):
        N = p.info["N"]
        return [("plus", p.d, p.ein0 + p.d * 0.5 * N * j, p.ein0 + p.d * 0.5 * N * j - p.d * 2 * N) for j in range(p.teile, 4)]


class Jones(Regel):
    """Paul Tudor Jones: nur in Richtung der 200-Tage-Linie, Chance zu Risiko 5:1, danach Stop auf Einstand."""
    tf = "4h"
    def bar(s, x, p):
        k, i, D, j = x.m.k4, x.i4, x.m.k1, x.i1
        if j < 200 or i < 22: return []
        d = 1 if D.c[j] > D.sma(200)[j] else -1; c = k.c[i]
        if p:
            if p.d != d: return [("raus", "200-Tage-Linie gekreuzt")]
            r = abs(p.ein0 - p.stop0)
            return [("stop", p.ein0 + p.d * 0.1 * r)] if (p.best - p.ein0) * p.d >= 2 * r else []
        if (c - (k.hh(20)[i - 1] if d > 0 else k.ll(20)[i - 1])) * d <= 0: return []
        st = c - d * 2.5 * k.atr(14)[i]
        return [("markt", d, st, c + 5 * (c - st), None)]
    def naechste(s, x):
        k, i, D, j = x.m.k4, x.i4, x.m.k1, x.i1; up = D.c[j] > D.sma(200)[j]
        return [(1, k.hh(20)[i], "4h-Schluss")] if up else [(-1, k.ll(20)[i], "4h-Schluss")]


class Linie50(Regel):
    """Grayscale Research: ueber der 50-Tage-Linie investiert, darunter Cash."""
    def bar(s, x, p):
        k, i = x.m.k1, x.i1
        if i < 50: return []
        c, m = k.c[i], k.sma(50)[i]
        if p: return [("raus", "unter 50-Tage-Linie")] if c < m else []
        return [("markt", 1, c - 3 * k.atr(14)[i], None, None)] if c > m else []
    def naechste(s, x): return [(1, x.m.k1.sma(50)[x.i1], "Tagesschluss")]


class DualThrust(Regel):
    """Michael Chalek: Tagesstart plus/minus halbe Spanne der letzten 4 Tage, Gegenseite ist der Stop."""
    def bar(s, x, p):
        k, i = x.m.k1, x.i1
        if i < 60: return []
        rg = max(k.hh(4)[i] - k.lc(4)[i], k.hc(4)[i] - k.ll(4)[i]); up, dn = x.p + 0.5 * rg, x.p - 0.5 * rg
        if p: return [("stop", dn if p.d > 0 else up)]
        return [("order", 1, up, dn, None, None), ("order", -1, dn, up, None, None)]


class Keltner(Regel):
    """Linda Raschke (Keltner-Kanal): 4h-Schluss ausserhalb EMA 20 +/- 2 ATR, raus an der EMA 20."""
    tf = "4h"
    def bar(s, x, p):
        k, i = x.m.k4, x.i4
        if i < 60: return []
        e, a, c = k.ema(20)[i], k.atr(20)[i], k.c[i]
        if p: return [("raus", "zurück an der Mittellinie")] if (c - e) * p.d < 0 else []
        d = 1 if c > e + 2 * a else -1 if c < e - 2 * a else 0
        return [("markt", d, c - d * 2 * a, None, None)] if d else []
    def naechste(s, x):
        k, i = x.m.k4, x.i4; e, a = k.ema(20)[i], k.atr(20)[i]
        return [(1, e + 2 * a, "4h-Schluss"), (-1, e - 2 * a, "4h-Schluss")]


class Aberration(Regel):
    """Keith Fitschen: Schluss ausserhalb der 80-Tage-Bollinger-Baender (2 Sigma), raus am 80-Tage-Schnitt."""
    tf = "4h"; n = 480
    def bar(s, x, p):
        k, i = x.m.k4, x.i4
        if i < s.n: return []
        mi, ob, un, _ = k.boll(s.n, 2.0); c = k.c[i]
        if p: return [("raus", "zurück am 80-Tage-Schnitt")] if (c - mi[i]) * p.d < 0 else []
        d = 1 if c > ob[i] else -1 if c < un[i] else 0
        return [("markt", d, c - d * 3 * k.atr(20)[i], None, None)] if d else []
    def naechste(s, x):
        if x.i4 < s.n: return []
        _, ob, un, _ = x.m.k4.boll(s.n, 2.0); return [(1, ob[x.i4], "4h-Schluss"), (-1, un[x.i4], "4h-Schluss")]


class Elder(Regel):
    """Alexander Elder (Triple Screen): Woche gibt die Richtung (MACD-Histogramm), Tag den Ruecksetzer, Einstieg per Ausbruch."""
    def bar(s, x, p):
        k, i, w, j = x.m.k1, x.i1, x.m.kw, x.iw
        if j < 40 or i < 60: return []
        H = w.macdh(); d = 1 if H[j] > H[j - 1] else -1; a = k.atr(14)[i]
        if p:
            if p.d != d: return [("raus", "Wochentrend gedreht")]
            return [("stop", p.best - p.d * 2.5 * a)] if (p.best - p.ein0) * p.d >= abs(p.ein0 - p.stop0) else []
        hh, ll = k.hh(5)[i], k.ll(5)[i]; st = 100 * (k.c[i] - ll) / (hh - ll) if hh > ll else 50
        if d > 0 and st < 30: return [("order", 1, k.h[i], min(k.l[i], k.h[i] - 2 * a), None, None)]
        if d < 0 and st > 70: return [("order", -1, k.l[i], max(k.h[i], k.l[i] + 2 * a), None, None)]
        return []


class Squeeze(Regel):
    """John Bollinger: Baender so eng wie seit 125 Kerzen (3 Wochen) nicht mehr, dann dem Ausbruch folgen."""
    tf = "4h"
    def _eng(s, k, i):
        br = k.boll(20, 2.0)[3]
        mb = k._hol(("minbr",), lambda: k._roll([z if z is not None else 9.0 for z in br], 125, -1))
        return any(br[j] <= mb[j] * 1.0001 for j in range(i - 5, i))
    def bar(s, x, p):
        k, i = x.m.k4, x.i4
        if i < 150: return []
        mi, ob, un, _ = k.boll(20, 2.0); c = k.c[i]
        if p: return [("raus", "zurück am Mittelband")] if (c - mi[i]) * p.d < 0 else []
        if not s._eng(k, i): return []
        d = 1 if c > ob[i] else -1 if c < un[i] else 0
        return [("markt", d, c - d * 2 * k.atr(14)[i], None, None)] if d else []
    def naechste(s, x):
        k, i = x.m.k4, x.i4; _, ob, un, _ = k.boll(20, 2.0)
        return [(1, ob[i], "4h-Schluss"), (-1, un[i], "4h-Schluss")] if s._eng(k, i + 1) else []


class Kullamaegi(Regel):
    """Kristjan Kullamaegi: Trend (10 > 20 > 50 Tage), kurze Pause, Ausbruch aus der 10-Tage-Spanne, Rest an der 20-Tage-Linie."""
    def _richtung(s, k, i):
        a, b, e = k.sma(10), k.sma(20), k.sma(50)
        for d in (1, -1):
            if (a[i] - b[i]) * d > 0 and (b[i] - e[i]) * d > 0 and (b[i] - b[i - 5]) * d > 0: return d
        return 0
    def bar(s, x, p):
        k, i = x.m.k1, x.i1
        if i < 60: return []
        if p:
            if (k.c[i] - k.sma(20)[i]) * p.d < 0: return [("raus", "20-Tage-Linie gebrochen")]
            return [("stop", p.ein0)] if (p.best - p.ein0) * p.d >= 2 * abs(p.ein0 - p.stop0) else []
        d = s._richtung(k, i)
        if not d: return []
        lev = k.hh(10)[i] if d > 0 else k.ll(10)[i]
        return [("order", d, lev, lev - d * 1.5 * k.atr(14)[i], None, None)]


class Ichimoku(Regel):
    """Goichi Hosoda: ueber der Wolke mit Tenkan > Kijun long, darunter short, raus an der Kijun-Linie."""
    def _werte(s, k, i):
        mid = lambda n, j: (k.hh(n)[j] + k.ll(n)[j]) / 2
        te, ki, j = mid(9, i), mid(26, i), i - 26; a, b = (mid(9, j) + mid(26, j)) / 2, mid(52, j)
        return te, ki, max(a, b), min(a, b)
    def bar(s, x, p):
        k, i = x.m.k1, x.i1
        if i < 80: return []
        te, ki, ob, un = s._werte(k, i); c = k.c[i]
        if p: return [("raus", "Kijun-Linie gebrochen")] if (c - ki) * p.d < 0 else []
        d = 1 if c > ob and te > ki and c > ki else -1 if c < un and te < ki and c < ki else 0
        return [("markt", d, c - d * max(2 * k.atr(14)[i], abs(c - ki)), None, None)] if d else []
    def naechste(s, x):
        te, ki, ob, un = s._werte(x.m.k1, x.i1)
        return ([(1, max(ob, ki), "Tagesschluss")] if te > ki else []) + ([(-1, min(un, ki), "Tagesschluss")] if te < ki else [])


class Brandt(Regel):
    """Peter Brandt: Ausbruch aus einer mindestens 60 Tage alten Spanne, Ziel 4:1, Nachziehen mit der 8-Tage-Linie."""
    def _spanne(s, k, i):
        hi, lo = k.hh(60)[i], k.ll(60)[i]
        return (hi, lo) if hi and (hi - lo) / lo <= 0.35 else None
    def bar(s, x, p):
        k, i = x.m.k1, x.i1
        if i < 80: return []
        c = k.c[i]
        if p:
            r = abs(p.ein0 - p.stop0); lauf = (p.best - p.ein0) * p.d
            if lauf >= 2 * r and (c - k.sma(8)[i]) * p.d < 0: return [("raus", "8-Tage-Linie gebrochen")]
            return [("stop", p.ein0)] if lauf >= 1.5 * r else []
        q = s._spanne(k, i - 1)
        if not q: return []
        d = 1 if c > q[0] else -1 if c < q[1] else 0
        if not d: return []
        st = c - d * 1.5 * k.atr(14)[i]
        return [("markt", d, st, c + 4 * (c - st), None)]
    def naechste(s, x):
        q = s._spanne(x.m.k1, x.i1)
        return [(1, q[0], "Tagesschluss"), (-1, q[1], "Tagesschluss")] if q else []


class Supertrend(Regel):
    """OKX Signal-Bot mit dem TradingView-Signal Supertrend (10, 3) auf 4 Stunden."""
    tf = "4h"
    def bar(s, x, p):
        k, i = x.m.k4, x.i4
        if i < 60: return []
        r, l = k.supertrend(10, 3.0); d = r[i]
        if p and p.d == d: return [("stop", l[i])]
        out = [("raus", "Signal gedreht")] if p else []
        if d != r[i - 1]: out.append(("markt", d, l[i], None, None))
        return out
    def naechste(s, x):
        r, l = x.m.k4.supertrend(10, 3.0); return [(-r[x.i4], l[x.i4], "4h-Schluss")]


class Muenze(Regel):
    """Tom Basso: Muenzwurf-Einstieg, aber sauberes Risikomanagement (Trailing 3 ATR). Dient als Kontrollgruppe."""
    def bar(s, x, p):
        k, i = x.m.k1, x.i1
        if i < 30: return []
        a, c = k.atr(10)[i], k.c[i]
        if p:
            p.info["b"] = max(p.info["b"], c) if p.d > 0 else min(p.info["b"], c)
            return [("stop", p.info["b"] - p.d * 3 * a)]
        d = 1 if (int(x.ts) // TAG * 2654435761) % 4294967296 < 2147483648 else -1
        return [("markt", d, c - d * 3 * a, None, {"b": c})]


# ================================================================ Neun-Modelle-Bot (Swiss Finance Institute)
def ensemble(m, fein, start_ts, funding=None, ziel=0.25, mx=2.0, band=0.20):
    """Zarattini, Pagani, Barbon (2025): neun Donchian-Modelle (5 bis 360 Tage), nur Long, Ausstieg an der Kanalmitte,
    Groesse nach Schwankung (Ziel 25 % pro Jahr). Umgeschichtet wird nur, wenn sich die Zielgroesse um mehr als 20 % aendert."""
    ls = (5, 10, 20, 30, 60, 90, 150, 250, 360); K = Konto(funding); k = m.k1
    an, st = [0] * 9, [0.0] * 9; q = ein = 0.0; lt = lf = None; naechst = 0; T = None

    def modelle(i):
        for j, n in enumerate(ls):
            if i < n: continue
            hi, lo, cl = k.hc(n)[i], k.lc(n)[i], k.c[i]; mid = (hi + lo) / 2
            if an[j]:
                st[j] = max(st[j], mid)
                if cl < st[j]: an[j] = 0
            elif cl >= hi: an[j] = 1; st[j] = mid
    i0 = k.fertig(start_ts)
    for i in range(1, i0): modelle(i)                      # Zustand der Modelle vor dem Start
    for t, o, h, l, c in fein:
        if t < start_ts: continue
        if t // 28800 != lf:
            lf = t // 28800
            if q and T["t"] < lf * 28800: f = q * o * K.rate(lf * 28800); K.bar -= f; K.fund += f; T["fund"] += f
        if t >= naechst: naechst = (t // H4 + 1) * H4; K.merke(t, K.bar + q * (o - ein))
        i = k.fertig(t)
        if i == lt: continue
        lt = i; modelle(i); eq = K.bar + q * (o - ein)
        w = sum(an) / 9.0 * min(mx, ziel / (k.vol(90)[i] or 1.0)); ist = q * o / eq
        if abs(w - ist) > band * max(w, ist, 0.02) or (w == 0 and q):
            neu = w * eq / o; g = abs(neu - q) * o * (GEB_TAKER + SLIP) / 100; K.bar -= g; K.geb += g
            if not T: T = dict(t=t, geb=0.0, fund=0.0, eq=eq, mx=0.0, kq=0.0, ku=0.0, vq=0.0, vu=0.0)      # k = gekauft, v = verkauft
            T["geb"] += g
            if neu < q: K.bar += (q - neu) * (o - ein); T["vq"] += q - neu; T["vu"] += (q - neu) * o
            elif neu > q: ein = (ein * q + o * (neu - q)) / neu; T["kq"] += neu - q; T["ku"] += (neu - q) * o
            q = neu; T["mx"] = max(T["mx"], q * o)
            if q == 0:
                netto = K.bar - T["eq"]
                K.trades.append(dict(t=T["t"], d=1, ein=T["ku"] / T["kq"], aus=T["vu"] / T["vq"], t_aus=t, wert=T["mx"], netto=netto, geb=T["geb"], fund=T["fund"], grund="alle Modelle raus", r=netto / 20.0, stop=None, ziel=None, eq=K.bar)); T = None
    if fein:
        t, c = fein[-1][0], fein[-1][4]; K.kurs = c; K.merke(t, K.bar + q * (c - ein)); aktiv = [st[j] for j in range(9) if an[j]]
        if q: K.offen = [dict(d=1, t=T["t"], ein=ein, stop=min(aktiv) if aktiv else c, ziel=None, menge=q, wert=q * c, geb=T["geb"] + T["fund"], pnl=K.bar + q * (c - ein) - T["eq"], teile=sum(an))]
        frei = sorted(k.hc(n)[lt] for j, n in enumerate(ls) if not an[j] and lt >= n)
        if frei: K.naechste = [(1, frei[0], "Tagesschluss")]
    return K


# ================================================================ Fertige OKX-Bots
def _trend(k1, i, d):
    """Trendfilter der OKX-Bots: Kurs auf der richtigen Seite von 50- und 200-Tage-Linie."""
    return i >= 200 and (k1.c[i] - k1.sma(50)[i]) * d > 0 and (k1.c[i] - k1.sma(200)[i]) * d > 0


def grid(m, fein, start_ts, funding=None, futures=False, schritt=5.0, tage=30, puffer=0.03, sl=0.02, pause=3):
    """OKX Spot-Grid / Futures-Grid. Bereich = Spanne der letzten 30 Tage, Abstand der Linien rund 5 %.
    Eigene Absicherung: startet nur in Trendrichtung und stoppt sofort, wenn die 50-Tage-Linie bricht."""
    K = Konto(funding); k1 = m.k1; G = None; warte = start_ts; naechst = 0; lf = None; bruch = (None, False)
    gm, gt, sl_ = (GEB_MAKER if futures else GEB_SPOT_M) / 100, (GEB_TAKER if futures else GEB_SPOT) / 100, SLIP / 100

    def wert(p): return K.bar + (sum(z["q"] * (p - z["p"]) for z in G["lots"]) * G["d"] if G else 0.0)

    def start(t, p):
        nonlocal G
        i = k1.fertig(t); d = 1 if _trend(k1, i, 1) else -1 if futures and _trend(k1, i, -1) else 0
        if not d: return
        lo, hi = min(k1.ll(tage)[i], p) * (1 - puffer), max(k1.hh(tage)[i], p) * (1 + puffer)
        n = max(3, int(round(math.log(hi / lo) / math.log(1 + schritt / 100)))); f = (hi / lo) ** (1.0 / n)
        G = dict(L=[lo * f ** j for j in range(n + 1)], n=n, d=d, lots=[], t=t, last=p, usd=wert(p) * K.bremse(wert(p)) / n)
        for j in range(n):                                  # Startbestand wie beim OKX-Bot
            if d > 0 and G["L"][j] >= p or d < 0 and G["L"][j + 1] <= p: kaufe(t, p, j, True)

    def kaufe(t, p, j, markt=False):
        q = G["usd"] / p; px = p * (1 + G["d"] * sl_) if markt else p; g = q * px * (gt if markt else gm); K.bar -= g; K.geb += g
        G["lots"].append(dict(j=j, p=px, q=q, t=t, g=g, f=0.0))

    def zu(t, p, z, grund, markt=False):
        d = G["d"]; px = p * (1 - d * sl_) if markt else p; g = z["q"] * px * (gt if markt else gm); gew = z["q"] * (px - z["p"]) * d
        K.bar += gew - g; K.geb += g; G["lots"].remove(z); netto = gew - g - z["g"] - z["f"]
        K.trades.append(dict(t=z["t"], d=d, ein=z["p"], aus=px, t_aus=t, wert=z["q"] * z["p"], netto=netto, geb=g + z["g"], fund=z["f"], grund=grund, r=netto / 20.0, stop=None, ziel=None, eq=K.bar))

    def voll(j): return any(z["j"] == j for z in G["lots"])

    for t, o, h, l, c in fein:
        if t < start_ts: continue
        if t >= naechst: naechst = (t // H4 + 1) * H4; K.merke(t, wert(o))
        if t // 28800 != lf:
            lf = t // 28800
            if futures and G:
                r = K.rate(lf * 28800, G["d"])
                for z in G["lots"]:
                    if z["t"] < lf * 28800: f = z["q"] * o * r * G["d"]; K.bar -= f; z["f"] += f; K.fund += f
        if not G:
            if t >= warte: start(t, o)
            if not G: continue
        i = k1.fertig(t)
        if bruch[0] != (i, G["d"]): bruch = ((i, G["d"]), (k1.c[i] - k1.sma(50)[i]) * G["d"] < 0)
        for p1 in ((o, l, h, c) if c >= o else (o, h, l, c)):
            p0, L, n, d = G["last"], G["L"], G["n"], G["d"]
            if p1 < p0:
                for j in range(n, -1, -1):
                    if p1 <= L[j] < p0:
                        if d > 0 and j < n and not voll(j): kaufe(t, L[j], j)
                        if d < 0:
                            for z in [z for z in G["lots"] if z["j"] == j]: zu(t, L[j], z, "Grid-Gewinn")
            elif p1 > p0:
                for j in range(n + 1):
                    if p0 < L[j] <= p1:
                        if d > 0:
                            for z in [z for z in G["lots"] if z["j"] == j - 1]: zu(t, L[j], z, "Grid-Gewinn")
                        if d < 0 and j > 0 and not voll(j - 1): kaufe(t, L[j], j - 1)
            G["last"] = p1
            schlecht = bruch[1] or (p1 < L[0] * (1 - sl) if d > 0 else p1 > L[-1] * (1 + sl)); gut = p1 > L[-1] * (1 + sl) if d > 0 else p1 < L[0] * (1 - sl)
            if schlecht or gut:
                for z in list(G["lots"]): zu(t, p1, z, "Trend gebrochen" if bruch[1] else "Stop-Loss" if schlecht else "Bereich verlassen", True)
                warte = t + (pause * TAG if schlecht else 0); G = None
                break
    if fein:
        t, c = fein[-1][0], fein[-1][4]; K.kurs = c; K.merke(t, wert(c))
        if G:
            L, d, n = G["L"], G["d"], G["n"]; linie = k1.sma(50)[k1.fertig(t)]; stop = max(L[0] * (1 - sl), linie) if d > 0 else min(L[-1] * (1 + sl), linie)    # was zuerst kommt: Trendbruch oder Bereichsende
            for z in G["lots"]:
                K.offen.append(dict(d=d, t=z["t"], ein=z["p"], stop=stop, ziel=L[z["j"] + 1] if d > 0 else L[z["j"]], menge=z["q"], wert=z["q"] * c, geb=z["g"] + z["f"],
                                    pnl=z["q"] * (c - z["p"]) * d - z["g"] - z["f"], teile=1))
            unten = [x for j, x in enumerate(L) if x < c and (d < 0 or not voll(j))]; oben = [x for j, x in enumerate(L) if x > c and (d > 0 or not voll(j - 1))]
            if d > 0 and unten: K.naechste = [(1, unten[-1], "sofort")]
            if d < 0 and oben: K.naechste = [(-1, oben[0], "sofort")]
            K.grid = [_ganz(x) for x in L]
        else:
            i = k1.fertig(t)
            K.naechste = [(1, max(k1.sma(50)[i], k1.sma(200)[i]), "Tagesschluss")] + ([(-1, min(k1.sma(50)[i], k1.sma(200)[i]), "Tagesschluss")] if futures else [])
    return K


def dca(m, fein, start_ts, funding=None, tp=8.0, step=4.0, volm=1.25, maxs=3, sl=4.0, rsi=55, einsatz=0.6, pause=2):
    """OKX DCA-Bot (Martingale): kauft in Ruecksetzern bis zu 3-mal nach, verkauft alles 8 % ueber dem Durchschnitt.
    Eigene Absicherung: nur 60 % des Kontos, nur im Aufwaertstrend, Stop-Loss und Ausstieg beim Bruch der 50-Tage-Linie."""
    K = Konto(funding); k4, k1 = m.k4, m.k1; Z = None; warte = start_ts; naechst = 0; summe = sum(volm ** j for j in range(maxs + 1))
    gm, gt, sl_ = GEB_SPOT_M / 100, GEB_SPOT / 100, SLIP / 100

    def wert(p): return K.bar + (Z["q"] * (p - Z["avg"]) if Z else 0.0)

    def nach(t, p, markt):
        usd = Z["basis"] * volm ** Z["n"]; px = p * (1 + sl_) if markt else p; q = usd / px; g = usd * (gt if markt else gm); K.bar -= g; K.geb += g; Z["g"] += g
        Z["avg"] = (Z["avg"] * Z["q"] + px * q) / (Z["q"] + q); Z["q"] += q; Z["n"] += 1; Z["usd"] += usd; Z["tp"] = Z["avg"] * (1 + tp / 100)
        Z["next"] = px * (1 - step / 100) if Z["n"] <= maxs else None

    def zu(t, p, grund, markt):
        nonlocal Z, warte
        px = p * (1 - sl_) if markt else p; g = Z["q"] * px * (gt if markt else gm); gew = Z["q"] * (px - Z["avg"]); K.bar += gew - g; K.geb += g; netto = gew - g - Z["g"]
        K.trades.append(dict(t=Z["t"], d=1, ein=Z["avg"], aus=px, t_aus=t, wert=Z["usd"], netto=netto, geb=g + Z["g"], fund=0.0, grund=grund, r=netto / 20.0, stop=Z["sl"], ziel=Z["tp"], eq=K.bar))
        Z = None; warte = t + (pause * TAG if grund != "Ziel" else 0)

    for t, o, h, l, c in fein:
        if t < start_ts: continue
        neu = t >= naechst
        if neu: naechst = (t // H4 + 1) * H4; K.merke(t, wert(o))
        if not Z:
            if neu and t >= warte and _trend(k1, k1.fertig(t), 1) and k4.rsi(14)[k4.fertig(t)] < rsi:
                w = wert(o); boden = o * (1 - step / 100) ** maxs * (1 - sl / 100)
                Z = dict(q=0.0, avg=0.0, n=0, usd=0.0, basis=w * einsatz * K.bremse(w) / summe, t=t, g=0.0, sl=boden); nach(t, o, True)
            continue
        i = k1.fertig(t)
        if neu and k1.c[i] < k1.sma(50)[i]: zu(t, o, "Trend gebrochen", True); continue
        while Z["next"] and l <= Z["next"]: nach(t, Z["next"], False)
        if l <= Z["sl"]: zu(t, Z["sl"], "Stop-Loss", True)
        elif h >= Z["tp"]: zu(t, max(o, Z["tp"]), "Ziel", False)
    if fein:
        t, c = fein[-1][0], fein[-1][4]; K.kurs = c; K.merke(t, wert(c)); i = k1.fertig(t)
        if Z:
            K.offen = [dict(d=1, t=Z["t"], ein=Z["avg"], stop=max(Z["sl"], k1.sma(50)[i]), ziel=Z["tp"], menge=Z["q"], wert=Z["q"] * c, geb=Z["g"], pnl=Z["q"] * (c - Z["avg"]) - Z["g"], teile=Z["n"])]
            if Z["next"]: K.naechste = [(1, Z["next"], "sofort")]
        elif not _trend(k1, i, 1): K.naechste = [(1, max(k1.sma(50)[i], k1.sma(200)[i]), "Tagesschluss")]
    return K


def arbitrage(m, fein, start_ts, funding=None, hebel=0.75, rein=0.00003, raus=0.0):
    """OKX Smart Arbitrage: BTC am Spot kaufen und gleich viel per Perpetual shorten. Der Kurs ist dann egal,
    verdient wird die Funding-Rate. Laeuft nur, solange der 7-Tage-Schnitt der Rate positiv genug ist."""
    K = Konto(funding); q = ein = 0.0; T = None; lf = None; naechst = 0; g_ = (GEB_SPOT + GEB_TAKER + 2 * SLIP) / 100
    def schnitt(ts):
        j = bisect.bisect_right(K.fz, ts); w = K.fr[max(0, j - 21):j]; return sum(w) / len(w) if len(w) >= 9 else None
    for t, o, h, l, c in fein:
        if t < start_ts: continue
        if t >= naechst: naechst = (t // H4 + 1) * H4; K.merke(t, K.bar)
        if t // 28800 == lf: continue
        lf = t // 28800
        if q and T["t"] < lf * 28800: f = q * o * K.rate(lf * 28800); K.bar += f; K.fund -= f; T["f"] += f
        a = schnitt(t)
        if a is None: continue
        if not q and a >= rein: q = K.bar * hebel / o; ein = o; g = q * o * g_; K.bar -= g; K.geb += g; T = dict(t=t, g=g, f=0.0)
        elif q and a <= raus:
            g = q * o * g_; K.bar -= g; K.geb += g; netto = T["f"] - g - T["g"]
            K.trades.append(dict(t=T["t"], d=0, ein=ein, aus=o, t_aus=t, wert=q * ein, netto=netto, geb=g + T["g"], fund=-T["f"], grund="Funding zu niedrig", r=netto / 20.0, stop=None, ziel=None, eq=K.bar)); q = 0.0
    if fein:
        t, c = fein[-1][0], fein[-1][4]; K.kurs = c; K.merke(t, K.bar); K.f7 = schnitt(t)
        if q: K.offen = [dict(d=0, t=T["t"], ein=ein, stop=None, ziel=None, menge=q, wert=q * c, geb=T["g"], pnl=T["f"] - T["g"], teile=1)]
    return K


# ================================================================ Liste der Bots
def _b(id_, name, von, gruppe, kurz, ein, aus, risiko, quelle, bau): return dict(id=id_, n=name, von=von, g=gruppe, kurz=kurz, ein=ein, aus=aus, ri=risiko, q=quelle, bau=bau)

R2 = "Höchstens 2 % vom Konto pro Trade."
BOTS = [
    _b("turtle20", "Turtle schnell", "Richard Dennis", "trader", "Folgt neuen 20-Tage-Hochs und 20-Tage-Tiefs.",
       "Long, sobald BTC über dem 20-Tage-Hoch handelt. Short unter dem 20-Tage-Tief. Nach einem Gewinn wartet er auf das 55-Tage-Hoch oder -Tief.",
       "Long endet am 10-Tage-Tief, Short am 10-Tage-Hoch. Stop: zwei Tagesschwankungen.", "1 % je Kauf, bis zu 3 Nachkäufe, wenn der Trade gut läuft.",
       "https://bitsgap.com/academy/strategies/turtle-trading", lambda a: spiele(Turtle(20, 10, True), **a)),
    _b("turtle55", "Turtle langsam", "Richard Dennis", "trader", "Folgt nur den ganz großen Ausbrüchen (55 Tage).",
       "Long über dem 55-Tage-Hoch, Short unter dem 55-Tage-Tief.", "Long endet am 20-Tage-Tief, Short am 20-Tage-Hoch. Stop: zwei Tagesschwankungen.",
       "1 % je Kauf, bis zu 3 Nachkäufe, wenn der Trade gut läuft.", "https://bitsgap.com/academy/strategies/turtle-trading", lambda a: spiele(Turtle(55, 20, False), **a)),
    _b("jones", "200-Tage-Regel", "Paul Tudor Jones", "trader", "Über der 200-Tage-Linie nur Long, darunter nur Short. Ziel ist 5-mal so groß wie das Risiko.",
       "4-Stunden-Schluss über dem Hoch (oder unter dem Tief) der letzten 20 Kerzen, nur in Richtung der 200-Tage-Linie.",
       "Ziel 5:1. Nach doppeltem Risiko im Plus wandert der Stop auf den Einstieg.", R2, "https://trendfollowing.com/paul-tudor-jones", lambda a: spiele(Jones(), **a)),
    _b("linie50", "50-Tage-Trend", "Grayscale Research", "trader", "Ist BTC über dem 50-Tage-Schnitt, ist der Bot investiert. Darunter hält er Cash.",
       "Tagesschluss über der 50-Tage-Linie.", "Tagesschluss unter der 50-Tage-Linie.", R2 + " Kein Short.",
       "https://research.grayscale.com/reports/the-trend-is-your-friend-managing-bitcoins-volatility-with-momentum-signals", lambda a: spiele(Linie50(), **a)),
    _b("neun", "Neun Modelle", "Zarattini, Pagani, Barbon", "trader", "Neun Ausbruch-Modelle (5 bis 360 Tage) stimmen ab. Je mehr zustimmen, desto größer die Position.",
       "Ein Modell kauft, wenn der Tagesschluss der höchste seines Zeitraums ist.", "Ein Modell steigt aus, wenn der Kurs unter die Mitte seines Zeitraums fällt.",
       "Größe richtet sich nach der Schwankung (Ziel 25 % pro Jahr). Kein Short.", "https://concretumgroup.com/catching-crypto-trends-a-tactical-approach-for-bitcoin-and-altcoins/",
       lambda a: ensemble(a["m"], a["fein"], a["start_ts"], a.get("funding"))),
    _b("dual", "Dual Thrust", "Michael Chalek", "trader", "Handelt starke Tagesbewegungen in beide Richtungen.",
       "Der Kurs läuft vom Tagesstart um die halbe Spanne der letzten 4 Tage weg.", "Der Stop liegt auf der Gegenseite und wird jeden Tag nachgezogen.", R2, None, lambda a: spiele(DualThrust(), **a)),
    _b("keltner", "Keltner-Kanal", "Linda Raschke", "trader", "Steigt ein, wenn BTC mit Schwung aus seinem normalen Kanal ausbricht.",
       "4-Stunden-Schluss mehr als 2 Schwankungen über oder unter dem 20er-Schnitt.", "Der Kurs kommt zum 20er-Schnitt zurück.", R2, None, lambda a: spiele(Keltner(), **a)),
    _b("aberration", "Aberration", "Keith Fitschen", "trader", "Folgt großen Trends, wenn der Kurs seine 80-Tage-Bänder verlässt.",
       "Schluss außerhalb der 80-Tage-Bollinger-Bänder.", "Der Kurs kommt zum 80-Tage-Schnitt zurück.", R2, None, lambda a: spiele(Aberration(), **a)),
    _b("elder", "Drei Filter", "Alexander Elder", "trader", "Die Woche gibt die Richtung vor, der Tag den günstigen Einstieg.",
       "Rücksetzer gegen den Wochentrend, dann Ausbruch über das Vortageshoch (Short: unter das Vortagestief).", "Der Wochentrend dreht oder der nachgezogene Stop greift.", R2, None, lambda a: spiele(Elder(), **a)),
    _b("squeeze", "Squeeze", "John Bollinger", "trader", "Wartet auf eine sehr ruhige Phase und folgt dann dem Ausbruch.",
       "Die Bänder sind so eng wie seit 3 Wochen nicht, dann schließt eine 4-Stunden-Kerze außerhalb.", "Der Kurs kommt zum Mittelband zurück.", R2, None, lambda a: spiele(Squeeze(), **a)),
    _b("kulla", "Ausbruch nach Pause", "Kristjan Kullamägi", "trader", "Kauft Ausbrüche in einem starken Trend, nachdem BTC kurz Luft geholt hat.",
       "10-, 20- und 50-Tage-Linie zeigen in eine Richtung, dann bricht der Kurs aus der 10-Tage-Spanne aus.", "Tagesschluss jenseits der 20-Tage-Linie.", R2, None, lambda a: spiele(Kullamaegi(), **a)),
    _b("ichimoku", "Ichimoku-Wolke", "Goichi Hosoda", "trader", "Der japanische Klassiker: Trend, Tempo und Unterstützung in einem Bild.",
       "Tagesschluss über der Wolke mit steigendem Tempo (Short: darunter).", "Tagesschluss jenseits der Kijun-Linie (26 Tage).", R2, None, lambda a: spiele(Ichimoku(), **a)),
    _b("brandt", "Klassischer Ausbruch", "Peter Brandt", "trader", "Wartet Wochen auf den Ausbruch aus einer langen Seitwärtsspanne.",
       "Tagesschluss außerhalb einer mindestens 60 Tage alten Spanne.", "Ziel 4:1. Läuft es gut, wird mit der 8-Tage-Linie nachgezogen.", R2, "https://completetradersedge.com/peter-brandt-classical-chartist-bitcoin-factor-trading-commodity/", lambda a: spiele(Brandt(), **a)),
    _b("spotgrid", "Spot-Grid", "OKX-Bot", "okx", "Kauft in Stufen von etwa 5 % tiefer und verkauft jede Stufe 5 % höher.",
       "Nur im Aufwärtstrend. Der Bereich ist die Spanne der letzten 30 Tage.", "Jede Stufe wird eine Linie höher verkauft. Bricht die 50-Tage-Linie, verkauft er alles.",
       "Gleich große Stufen, kein Hebel, Stop unter dem Bereich.", "https://www.okx.com/learn/trading-bot", lambda a: grid(a["m"], a["fein"], a["start_ts"], a.get("funding"))),
    _b("futgrid", "Futures-Grid", "OKX-Bot", "okx", "Wie Spot-Grid, kann aber auch fallende Kurse handeln (Short-Grid).",
       "Aufwärtstrend: Long-Grid. Abwärtstrend: Short-Grid. Dazwischen Pause.", "Jede Stufe endet eine Linie weiter. Bricht die 50-Tage-Linie, schließt er alles.",
       "Gleich große Stufen, kein Hebel, Stop außerhalb des Bereichs.", "https://www.okx.com/learn/trading-bot", lambda a: grid(a["m"], a["fein"], a["start_ts"], a.get("funding"), futures=True)),
    _b("dca", "DCA (Martingale)", "OKX-Bot", "okx", "Kauft Rücksetzer in bis zu 4 Teilen und verkauft alles 8 % über dem Durchschnitt.",
       "Aufwärtstrend und ein kleiner Rücksetzer (RSI unter 55).", "8 % über dem Durchschnittspreis. Sonst Stop-Loss oder Trendbruch.", "Nur 60 % vom Konto im Einsatz, Stop 4 % unter dem letzten Kauf.",
       "https://www.okx.com/learn/trading-bot", lambda a: dca(a["m"], a["fein"], a["start_ts"], a.get("funding"))),
    _b("signal", "Signal-Bot", "OKX-Bot", "okx", "Folgt dem TradingView-Signal Supertrend auf 4-Stunden-Kerzen.",
       "Der Supertrend dreht auf Long oder Short.", "Der Supertrend dreht zurück. Die Linie ist zugleich der Stop.", R2, "https://www.okx.com/help/what-are-okxs-crypto-trading-bots-and-how-do-i-utilize-it", lambda a: spiele(Supertrend(), **a)),
    _b("arbitrage", "Arbitrage", "OKX-Bot", "okx", "Kauft BTC und shortet gleich viel. Der Kurs ist egal, er kassiert nur Funding.",
       "Die Funding-Rate ist im 7-Tage-Schnitt positiv.", "Die Funding-Rate fällt auf null oder darunter.", "Kaum Kursrisiko, dafür kleine Gewinne.", "https://www.okx.com/learn/trading-bot",
       lambda a: arbitrage(a["m"], a["fein"], a["start_ts"], a.get("funding"))),
    _b("muenze", "Münzwurf", "Tom Basso", "kontrolle", "Kontrollgruppe: Der Zufall entscheidet Long oder Short. Wer schlechter ist, hat keinen Vorteil.",
       "Münzwurf jeden Tag, an dem keine Position offen ist.", "Nachgezogener Stop: drei Tagesschwankungen.", R2, None, lambda a: spiele(Muenze(), **a)),
]


def trendfaktor(m, funding=None):
    """Risiko-Faktor aus der Weltlage: halbes Risiko gegen den grossen Trend, kein Einstieg bei ueberhitztem Funding."""
    k = m.k1; fz = [t for t, _ in funding] if funding else []; fr = [r for _, r in funding] if funding else []
    def f(ts, d):
        j = bisect.bisect_right(fz, ts) - 1
        if j >= 0 and ts - fz[j] <= 28800 * 1.5:
            if d > 0 and fr[j] >= FUND_HEISS or d < 0 and fr[j] <= FUND_KALT: return 0.0, "Funding"
        i = k.fertig(ts)
        if i >= 200 and (k.c[i] - k.sma(50)[i]) * d < 0 and (k.c[i] - k.sma(200)[i]) * d < 0: return GEGEN_TREND, None
        return 1.0, None
    return f


def rechne(bot, m, fein, start_ts, funding=None, sperren=None):
    """Ein Bot, gibt das Konto zurueck."""
    a = dict(m=m, fein=fein, start_ts=start_ts, funding=funding)
    if bot["g"] == "trader" or bot["id"] == "signal": a.update(sperren=sperren, faktor=trendfaktor(m, funding))
    return bot["bau"](a)


# ================================================================ Daten fuer die Website
def _duenn(kurve, n=110):
    if len(kurve) <= n: return kurve
    f = (len(kurve) - 1) / float(n - 1); return [kurve[int(round(i * f))] for i in range(n)]


STELLEN = 1               # Nachkommastellen fuer Kurse: BTC 1, kleinere Muenzen mehr (siehe muenzen.py)


def _r(v, n=None): return None if v is None else round(v, STELLEN if n is None else n)
def _ganz(v): return round(v) if STELLEN < 2 else round(v, STELLEN)


def _seit(kurve, s):
    """Um wie viel $ hat sich das Konto in den letzten s Sekunden veraendert? Zwischen zwei Punkten gerade verbunden, None wenn es das Konto noch nicht so lange gibt."""
    if not kurve or kurve[0][0] > kurve[-1][0] - s: return None
    z, w = kurve[-1][0] - s, kurve[-1][1]; i = bisect.bisect_right([t for t, _ in kurve], z) - 1; (t0, a), (t1, b) = kurve[i], kurve[min(i + 1, len(kurve) - 1)]
    return round(w - (a + (b - a) * (z - t0) / (t1 - t0) if t1 > t0 else a), 2)


BERLIN = ZoneInfo("Europe/Berlin")


def _monate(K, n=13):
    """Ergebnis je Kalendermonat nach deutscher Zeit, fuer den Pokal des Monats: [Monat als 202612, Konto am Anfang, Konto am Ende, beendete Trades]. Der letzte Eintrag ist der laufende Monat."""
    M, vor = {}, START
    for t, v in K.kurve:
        d = datetime.fromtimestamp(t, BERLIN); k = d.year * 100 + d.month; M.setdefault(k, [vor, v, 0])[1] = v; vor = v
    for t in K.trades:
        d = datetime.fromtimestamp(t["t_aus"], BERLIN); k = d.year * 100 + d.month
        if k in M: M[k][2] += 1
    return [[k, round(M[k][0], 2), round(M[k][1], 2), M[k][2]] for k in sorted(M)[-n:]]


def kompakt(b, K, langzeit=None, max_trades=40):
    """Ein Bot als kleines Datenpaket (Zahlen gerundet)."""
    T = K.trades; gw = [t["netto"] for t in T if t["netto"] > 0]; vl = [t["netto"] for t in T if t["netto"] <= 0]; eq = K.kurve[-1][1] if K.kurve else START
    return dict(id=b["id"], n=b["n"], von=b["von"], g=b["g"], kurz=b["kurz"], ein=b["ein"], aus=b["aus"], ri=b["ri"], q=b["q"], eq=round(eq, 2), p=round(eq - START, 2), pc=round(100 * (eq / START - 1), 2),
                nt=len(T), w=len(gw), dd=round(K.dd, 1), geb=round(K.geb, 2), fu=round(K.fund, 2), sg=_r(sum(gw) / len(gw), 2) if gw else None, sv=_r(sum(vl) / len(vl), 2) if vl else None,
                br=round(K.bremse(eq), 2), skip=K.skip, d1=_seit(K.kurve, 86400), d7=_seit(K.kurve, 7 * 86400), mo=_monate(K), k=[[int(t), round(v, 1)] for t, v in _duenn(K.kurve)],
                off=[dict(d=o["d"], t=int(o["t"]), e=_r(o["ein"]), s=_r(o["stop"]), z=_r(o["ziel"]), w=_r(o["wert"], 2), p=_r(o["pnl"], 2), m=round(o["menge"], 8), x=o["teile"], g=_r(o["geb"], 2)) for o in K.offen],
                nx=[[d, _ganz(l), a] for d, l, a in K.naechste if l], grid=getattr(K, "grid", None), lz=langzeit,
                tr=[[int(t["t"]), t["d"], _r(t["ein"]), _r(t["aus"]), int(t["t_aus"]), _r(t["wert"], 0), _r(t["netto"], 2), t["grund"], _r(t["stop"]), _r(t["ziel"]), _r(t["r"], 2)] for t in T[-max_trades:]])


def rechne_alle(m, fein, start_ts, funding=None, sperren=None, langzeit=None):
    out = []
    for b in BOTS:
        try: out.append(kompakt(b, rechne(b, m, fein, start_ts, funding, sperren), (langzeit or {}).get(b["id"])))
        except Exception as e: print("Bot uebersprungen: %s (%s)" % (b["n"], e))        # ein kaputter Bot stoppt die anderen nicht
    return out


def marken(m, px, ts):
    """Wichtige Kursmarken fuer den Chart: [(Name, Kurs)]."""
    k, w = m.k1, m.kw; i, j = k.fertig(ts), w.fertig(ts); out = []
    if i < 60: return out
    out += [("Hoch gestern", k.h[i]), ("Tief gestern", k.l[i]), ("20-Tage-Hoch", k.hh(20)[i]), ("20-Tage-Tief", k.ll(20)[i]), ("55-Tage-Hoch", k.hh(55)[i]), ("55-Tage-Tief", k.ll(55)[i]), ("50-Tage-Linie", k.sma(50)[i])]
    if j > 0: out += [("Hoch letzte Woche", w.h[j]), ("Tief letzte Woche", w.l[j])]
    if i >= 200: out.append(("200-Tage-Linie", k.sma(200)[i]))
    if i >= 364: out += [("Jahreshoch", k.hh(365)[i]), ("Jahrestief", k.ll(365)[i])]
    gesehen, erg = [], []
    for n, v in out:                                        # gleiche Kurse nur einmal nennen
        g = next((e for e in erg if abs(e[1] / v - 1) < 0.0005), None)
        if g: g[0] += " / " + n
        else: erg.append([n, _ganz(v)])
    return erg
