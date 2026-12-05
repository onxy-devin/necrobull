"""Strategie-Labor v2: testet viele Handelsregeln auf deinen echten Kursen und vergleicht sie.
Nur zum Testen (Paper Trading). Schickt KEINE Handy-Alarme. Keine Anlageberatung.
Neue Regel hinzufuegen: eine Funktion bauen, die bei Kerze i 'LONG', 'SHORT' oder None zurueckgibt,
und in STRATEGIEN eintragen. Ausstiege sind fuer alle gleich (fairer Vergleich)."""
import bisect, json, sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lernschleife as L

STOP_ATR, ZIEL_ATR = 1.5, 3.0        # Standard-Ausstieg: Stop 1,5 ATR, Ziel 3 ATR -> R:R 2
MIN_RISIKO_PCT = 0.15                # darunter fressen Gebuehren den Gewinn
KERZE = 900                          # 15-Minuten-Kerzen
MAX_STUNDEN = 24                     # nach 24 Std ohne Stop/Ziel zaehlt der Trade als offen
NY = ZoneInfo("America/New_York")
import time, konten as K
import kosten as KO, zufallsschutz as ZS, phasen as PH
RESET_ISO = "2026-12-05T03:15:00+01:00"      # ab hier zaehlt alles neu (Reset aller Bot-Konten und Statistiken)
RESET_TS = int(datetime.fromisoformat(RESET_ISO).timestamp())


def kerzen(ticks):
    k = {}
    for t, p in ticks:
        b = t // KERZE
        if b not in k:
            k[b] = [p, p, p, p]
        else:
            k[b][1] = max(k[b][1], p); k[b][2] = min(k[b][2], p); k[b][3] = p
    return [(b * KERZE + KERZE, *k[b]) for b in sorted(k)][:-1]     # (Endzeit, o, h, l, c), nur abgeschlossene


def ema(w, n):
    a, e, out = 2.0 / (n + 1), w[0], []
    for x in w:
        e = a * x + (1 - a) * e; out.append(e)
    return out


def rsi(c, n=14):
    out, g, v = [50.0] * len(c), 0.0, 0.0
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]
        up, dn = max(d, 0.0), max(-d, 0.0)
        if i <= n:
            g += up / n; v += dn / n
        else:
            g = (g * (n - 1) + up) / n; v = (v * (n - 1) + dn) / n
        out[i] = 50.0 if i < n else (100.0 if v == 0 else 100 - 100 / (1 + g / v))
    return out


def atr(h, l, c, n=14):
    tr = [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(c))]
    out = []
    for i in range(len(tr)):
        w = tr[max(0, i - n + 1): i + 1]
        out.append(sum(w) / len(w))
    return out


def bollinger(c, n=20, k=2.0):
    mid, up, lo = [], [], []
    for i in range(len(c)):
        w = c[max(0, i - n + 1): i + 1]; mu = sum(w) / len(w)
        sd = (sum((x - mu) ** 2 for x in w) / len(w)) ** 0.5
        mid.append(mu); up.append(mu + k * sd); lo.append(mu - k * sd)
    return mid, up, lo


def stochastik(h, l, c, n=14):
    out = []
    for i in range(len(c)):
        hh = max(h[max(0, i - n + 1): i + 1]); ll = min(l[max(0, i - n + 1): i + 1])
        out.append(50.0 if hh == ll else 100 * (c[i] - ll) / (hh - ll))
    return [sum(out[max(0, i - 2): i + 1]) / len(out[max(0, i - 2): i + 1]) for i in range(len(out))]


def vorbereiten(k):
    o = [x[1] for x in k]; h = [x[2] for x in k]; l = [x[3] for x in k]; c = [x[4] for x in k]
    d = {"t": [x[0] for x in k], "o": o, "h": h, "l": l, "c": c, "atr": atr(h, l, c),
         "rsi": rsi(c), "rsi7": rsi(c, 7), "stoch": stochastik(h, l, c), "_e": {}}
    m = [a - b for a, b in zip(ema(c, 12), ema(c, 26))]
    d["macd"], d["sig"] = m, ema(m, 9)
    d["bbm"], d["bbu"], d["bbl"] = bollinger(c, 20, 2.0)
    _, d["bbu25"], d["bbl25"] = bollinger(c, 20, 2.5)
    d["breite"] = [(u - lo_) / mm if mm else 0 for u, lo_, mm in zip(d["bbu"], d["bbl"], d["bbm"])]
    return d


def E(d, n):
    if n not in d["_e"]:
        d["_e"][n] = ema(d["c"], n)
    return d["_e"][n]


def boersenzeit(d, i):
    z = datetime.fromtimestamp(d["t"][i], NY)
    return z.weekday() < 5 and 570 <= z.hour * 60 + z.minute < 960


# ---------------------------------------------------------------- Regel-Bausteine (Einstieg)
def ema_kreuzung(a, b):
    def f(d, i):
        x, y = E(d, a), E(d, b)
        if x[i - 1] <= y[i - 1] and x[i] > y[i]: return "LONG"
        if x[i - 1] >= y[i - 1] and x[i] < y[i]: return "SHORT"
    return f


def rsi_umkehr(schluessel, lo, hi):
    def f(d, i):
        r = d[schluessel]
        if r[i - 1] < lo <= r[i]: return "LONG"
        if r[i - 1] > hi >= r[i]: return "SHORT"
    return f


def rsi_mitte_trend(d, i):
    e = E(d, 50)
    if d["c"][i] > e[i] and d["rsi"][i - 1] < 50 <= d["rsi"][i]: return "LONG"
    if d["c"][i] < e[i] and d["rsi"][i - 1] > 50 >= d["rsi"][i]: return "SHORT"


def bollinger_rueckkehr(ob, un):
    def f(d, i):
        c = d["c"]
        if c[i - 1] < d[un][i - 1] and c[i] > d[un][i]: return "LONG"
        if c[i - 1] > d[ob][i - 1] and c[i] < d[ob][i]: return "SHORT"
    return f


def bollinger_ausbruch(d, i):
    c = d["c"]
    if c[i - 1] <= d["bbu"][i - 1] and c[i] > d["bbu"][i]: return "LONG"
    if c[i - 1] >= d["bbl"][i - 1] and c[i] < d["bbl"][i]: return "SHORT"


def squeeze_ausbruch(d, i):
    if i < 40: return None
    if d["breite"][i - 1] > sorted(d["breite"][i - 40:i])[8]: return None   # Baender vorher unter den engsten 20 %
    c = d["c"]
    if c[i] > d["bbu"][i]: return "LONG"
    if c[i] < d["bbl"][i]: return "SHORT"


def donchian(n, nur_trend=False):
    def f(d, i):
        if i < n + 1: return None
        r = None
        if d["c"][i] > max(d["h"][i - n:i]): r = "LONG"
        elif d["c"][i] < min(d["l"][i - n:i]): r = "SHORT"
        if r and nur_trend:
            e20, e50 = E(d, 20), E(d, 50)
            if (r == "LONG") != (e20[i] > e50[i]): return None
        return r
    return f


def donchian_falschausbruch(n):
    def f(d, i):
        if i < n + 1: return None
        if d["h"][i] > max(d["h"][i - n:i]) and d["c"][i] < max(d["h"][i - n:i]): return "SHORT"
        if d["l"][i] < min(d["l"][i - n:i]) and d["c"][i] > min(d["l"][i - n:i]): return "LONG"
    return f


def macd_kreuzung(d, i):
    a, b = d["macd"][i - 1] - d["sig"][i - 1], d["macd"][i] - d["sig"][i]
    if a <= 0 < b: return "LONG"
    if a >= 0 > b: return "SHORT"


def macd_mit_trend(d, i):
    r = macd_kreuzung(d, i); e = E(d, 50)
    if r == "LONG" and d["c"][i] > e[i]: return r
    if r == "SHORT" and d["c"][i] < e[i]: return r


def macd_nulllinie(d, i):
    if d["macd"][i - 1] <= 0 < d["macd"][i]: return "LONG"
    if d["macd"][i - 1] >= 0 > d["macd"][i]: return "SHORT"


def trend_ruecksetzer(d, i):
    e20, e50 = E(d, 20), E(d, 50)
    if e20[i] > e50[i] and d["rsi"][i - 1] < 40 <= d["rsi"][i]: return "LONG"
    if e20[i] < e50[i] and d["rsi"][i - 1] > 60 >= d["rsi"][i]: return "SHORT"


def ema20_beruehrung(d, i):
    e20, e50 = E(d, 20), E(d, 50)
    if e20[i] > e50[i] and d["l"][i] <= e20[i] < d["c"][i] and d["c"][i] > d["o"][i]: return "LONG"
    if e20[i] < e50[i] and d["h"][i] >= e20[i] > d["c"][i] and d["c"][i] < d["o"][i]: return "SHORT"


def stochastik_umkehr(d, i):
    s = d["stoch"]
    if s[i - 1] < 20 <= s[i]: return "LONG"
    if s[i - 1] > 80 >= s[i]: return "SHORT"


def verschlingende_kerze(mit_trend):
    def f(d, i):
        o, c = d["o"], d["c"]
        r = None
        if c[i - 1] < o[i - 1] and c[i] > o[i] and c[i] >= o[i - 1] and o[i] <= c[i - 1]: r = "LONG"
        if c[i - 1] > o[i - 1] and c[i] < o[i] and c[i] <= o[i - 1] and o[i] >= c[i - 1]: r = "SHORT"
        if r and mit_trend:
            e = E(d, 50)
            if (r == "LONG") != (c[i] > e[i]): return None
        return r
    return f


def hammer(d, i):
    o, h, l, c, a = d["o"][i], d["h"][i], d["l"][i], d["c"][i], d["atr"][i]
    koerper = abs(c - o); unten = min(o, c) - l; oben = h - max(o, c)
    if unten > 2 * max(koerper, 0.1 * a) and unten > 0.8 * a and oben < koerper + 0.2 * a: return "LONG"
    if oben > 2 * max(koerper, 0.1 * a) and oben > 0.8 * a and unten < koerper + 0.2 * a: return "SHORT"


def innenkerze_ausbruch(d, i):
    if i < 3: return None
    if d["h"][i - 1] < d["h"][i - 2] and d["l"][i - 1] > d["l"][i - 2]:
        if d["c"][i] > d["h"][i - 1]: return "LONG"
        if d["c"][i] < d["l"][i - 1]: return "SHORT"


def drei_in_folge(fortsetzung):
    def f(d, i):
        c = d["c"]
        if i < 4: return None
        auf = c[i] > c[i - 1] > c[i - 2] > c[i - 3]
        ab = c[i] < c[i - 1] < c[i - 2] < c[i - 3]
        if auf: return "LONG" if fortsetzung else "SHORT"
        if ab: return "SHORT" if fortsetzung else "LONG"
    return f


def grosse_kerze_gegen(d, i):
    if d["h"][i] - d["l"][i] < 2.5 * d["atr"][i - 1]: return None
    return "SHORT" if d["c"][i] > d["o"][i] else "LONG"


def grosse_kerze_mit(d, i):
    if d["h"][i] - d["l"][i] < 2.5 * d["atr"][i - 1]: return None
    return "LONG" if d["c"][i] > d["o"][i] else "SHORT"


def gummiband(d, i):
    e = E(d, 20); a = d["atr"][i]
    if d["c"][i] < e[i] - 2.5 * a: return "LONG"
    if d["c"][i] > e[i] + 2.5 * a: return "SHORT"


def zeitfilter(regel):
    def f(d, i):
        return regel(d, i) if boersenzeit(d, i) else None
    return f


def nur(regel, richtung):
    def f(d, i):
        r = regel(d, i)
        return r if r == richtung else None
    return f



# ---------------------------------------------------------------- Neue Regeln (Recherche Dez 2026: Turtle, Keltner, ADX/EMA-Trend, Zeitreihen-Momentum, Kontrollgruppe)
def _adx(d, n=14):
    if "adx" in d:
        return d["adx"]
    h, l, c = d["h"], d["l"], d["c"]
    m = len(c); out = [0.0] * m
    if m <= 2 * n:
        d["adx"] = out; return out
    pdm, mdm, tr = [0.0] * m, [0.0] * m, [0.0] * m
    for i in range(1, m):
        up, dn = h[i] - h[i - 1], l[i - 1] - l[i]
        pdm[i] = up if up > dn and up > 0 else 0.0
        mdm[i] = dn if dn > up and dn > 0 else 0.0
        tr[i] = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
    sp, sm, st = sum(pdm[1:n + 1]), sum(mdm[1:n + 1]), sum(tr[1:n + 1])
    dx = [0.0] * m
    for i in range(n + 1, m):
        sp = sp - sp / n + pdm[i]; sm = sm - sm / n + mdm[i]; st = st - st / n + tr[i]
        pi, mi = (100 * sp / st, 100 * sm / st) if st else (0, 0)
        dx[i] = 100 * abs(pi - mi) / (pi + mi) if pi + mi else 0.0
    a = sum(dx[n + 1:2 * n + 1]) / n
    for i in range(2 * n, m):
        a = (a * (n - 1) + dx[i]) / n if i > 2 * n else a
        out[i] = a
    d["adx"] = out
    return out


def turtle_filter(n, filt, adx_min):
    """Donchian-Ausbruch mit EMA-Trendfilter und ADX-Staerke (Turtle-Idee, wie in Open-Source-Skripten fuer BTC 4H)."""
    def f(d, i):
        if i < n + 2 or _adx(d)[i] < adx_min:
            return None
        hh, ll, e = max(d["h"][i - n:i]), min(d["l"][i - n:i]), E(d, filt)[i]
        if d["c"][i] > hh and d["c"][i] > e: return "LONG"
        if d["c"][i] < ll and d["c"][i] < e: return "SHORT"
    return f


def keltner_ausbruch(d, i):
    e, a = E(d, 20)[i], d["atr"][i]
    e0, a0 = E(d, 20)[i - 1], d["atr"][i - 1]
    if d["c"][i] > e + 2 * a and d["c"][i - 1] <= e0 + 2 * a0: return "LONG"
    if d["c"][i] < e - 2 * a and d["c"][i - 1] >= e0 - 2 * a0: return "SHORT"


def ema_trend_ruecksetzer(d, i):
    """EMA50/200-Ausrichtung + ADX, Einstieg wenn der Kurs nach Beruehrung der EMA50 wieder weggeht."""
    e50, e200 = E(d, 50)[i], E(d, 200)[i]
    if i < 210 or _adx(d)[i] < 20:
        return None
    if e50 > e200 and d["l"][i - 1] <= E(d, 50)[i - 1] and d["c"][i] > e50 and d["c"][i] > d["o"][i]: return "LONG"
    if e50 < e200 and d["h"][i - 1] >= E(d, 50)[i - 1] and d["c"][i] < e50 and d["c"][i] < d["o"][i]: return "SHORT"


def momentum(look, schwelle):
    def f(d, i):
        if i < look + 2: return None
        r1 = 100 * (d["c"][i] / d["c"][i - look] - 1); r0 = 100 * (d["c"][i - 1] / d["c"][i - 1 - look] - 1)
        if r1 > schwelle and r0 <= schwelle: return "LONG"
        if r1 < -schwelle and r0 >= -schwelle: return "SHORT"
    return f


def supertrend_wechsel(d, i):
    """Vereinfachter Supertrend (ATR 10 x 3): Richtungswechsel des Trailing-Bandes."""
    if "st" not in d:
        h, l, c, a = d["h"], d["l"], d["c"], d["atr"]
        up_b, lo_b, rich = [0.0] * len(c), [0.0] * len(c), [1] * len(c)
        for j in range(len(c)):
            m = (h[j] + l[j]) / 2
            ub, lb = m + 3 * a[j], m - 3 * a[j]
            if j:
                if not (ub < up_b[j - 1] or c[j - 1] > up_b[j - 1]): ub = up_b[j - 1]
                if not (lb > lo_b[j - 1] or c[j - 1] < lo_b[j - 1]): lb = lo_b[j - 1]
                rich[j] = rich[j - 1]
                if rich[j] == 1 and c[j] < lb: rich[j] = -1
                elif rich[j] == -1 and c[j] > ub: rich[j] = 1
            up_b[j], lo_b[j] = ub, lb
        d["st"] = rich
    s = d["st"]
    if s[i] == 1 and s[i - 1] == -1: return "LONG"
    if s[i] == -1 and s[i - 1] == 1: return "SHORT"


def zufall_kontrolle(d, i):
    """Kontrollgruppe: Zufallsrichtung etwa alle 4 Stunden. Alles, was nicht klar besser ist, hat keinen belegten Vorteil."""
    b = int(d["t"][i] // KERZE)
    if b % 16: return None
    return "LONG" if ((b * 2654435761) % 4294967296) / 4294967296.0 < 0.5 else "SHORT"


STRATEGIEN = [
    # Gruppe: Trend folgen (Kreuzungen)
    ("EMA-Kreuzung 5/13", ema_kreuzung(5, 13)),
    ("EMA-Kreuzung 9/21", ema_kreuzung(9, 21)),
    ("EMA-Kreuzung 12/26", ema_kreuzung(12, 26)),
    ("EMA-Kreuzung 20/50", ema_kreuzung(20, 50)),
    ("EMA-Kreuzung 50/200", ema_kreuzung(50, 200)),
    ("MACD-Kreuzung", macd_kreuzung),
    ("MACD-Kreuzung nur mit Trend (EMA 50)", macd_mit_trend),
    ("MACD Nulllinie", macd_nulllinie),
    ("RSI 50 mit Trend (EMA 50)", rsi_mitte_trend),
    # Gruppe: Ausbruch
    ("Ausbruch 10 Kerzen", donchian(10)),
    ("Ausbruch 20 Kerzen", donchian(20)),
    ("Ausbruch 40 Kerzen", donchian(40)),
    ("Ausbruch 20 nur mit Trend", donchian(20, True)),
    ("Bollinger-Ausbruch", bollinger_ausbruch),
    ("Bollinger-Squeeze-Ausbruch", squeeze_ausbruch),
    ("Innenkerzen-Ausbruch", innenkerze_ausbruch),
    ("Grosse Kerze mitgehen (2,5 ATR)", grosse_kerze_mit),
    ("3 Kerzen in Folge: mitgehen", drei_in_folge(True)),
    # Gruppe: Umkehr / Gegenbewegung
    ("RSI-Umkehr 30/70", rsi_umkehr("rsi", 30, 70)),
    ("RSI-Umkehr 25/75", rsi_umkehr("rsi", 25, 75)),
    ("RSI-Umkehr 20/80", rsi_umkehr("rsi", 20, 80)),
    ("RSI-Umkehr 35/65", rsi_umkehr("rsi", 35, 65)),
    ("RSI(7)-Umkehr 20/80", rsi_umkehr("rsi7", 20, 80)),
    ("Stochastik-Umkehr 20/80", stochastik_umkehr),
    ("Bollinger-Rueckkehr (2,0)", bollinger_rueckkehr("bbu", "bbl")),
    ("Bollinger-Rueckkehr (2,5)", bollinger_rueckkehr("bbu25", "bbl25")),
    ("Falscher Ausbruch 20 (Fakeout)", donchian_falschausbruch(20)),
    ("Gummiband (2,5 ATR von EMA 20)", gummiband),
    ("Grosse Kerze dagegen (2,5 ATR)", grosse_kerze_gegen),
    ("3 Kerzen in Folge: Umkehr", drei_in_folge(False)),
    ("Hammer / Umkehrkerze", hammer),
    ("Verschlingende Kerze", verschlingende_kerze(False)),
    ("Verschlingende Kerze mit Trend", verschlingende_kerze(True)),
    # Gruppe: Trend + Ruecksetzer
    ("Trend + Ruecksetzer (RSI)", trend_ruecksetzer),
    ("Trend + EMA-20-Beruehrung", ema20_beruehrung),
    # Gruppe: nur zur US-Boersenzeit / nur eine Richtung
    ("Ausbruch 20, nur US-Zeit", zeitfilter(donchian(20))),
    ("EMA 9/21, nur US-Zeit", zeitfilter(ema_kreuzung(9, 21))),
    ("RSI 30/70, nur US-Zeit", zeitfilter(rsi_umkehr("rsi", 30, 70))),
    ("Trend + Ruecksetzer, nur US-Zeit", zeitfilter(trend_ruecksetzer)),
    ("Ausbruch 20, nur LONG", nur(donchian(20), "LONG")),
    ("Ausbruch 20, nur SHORT", nur(donchian(20), "SHORT")),
    ("RSI 30/70, nur LONG", nur(rsi_umkehr("rsi", 30, 70), "LONG")),
    ("RSI 30/70, nur SHORT", nur(rsi_umkehr("rsi", 30, 70), "SHORT")),
    # --- neu (Recherche): Turtle-/Keltner-/Supertrend-/Momentum-Regeln und Zufalls-Kontrollgruppe
    ("Turtle 20 + EMA 100 + ADX 20", turtle_filter(20, 100, 20)),
    ("Turtle 55 + EMA 200 + ADX 20", turtle_filter(55, 200, 20)),
    ("Keltner-Ausbruch (EMA 20 +/- 2 ATR)", keltner_ausbruch),
    ("EMA 50/200 Trend + Ruecksetzer + ADX", ema_trend_ruecksetzer),
    ("Supertrend (ATR 10 x 3) Wechsel", supertrend_wechsel),
    ("Momentum 6 Std (1,5 %)", momentum(24, 1.5)),
    ("Momentum 24 Std (3 %)", momentum(96, 3.0)),
    ("Zufall (Kontrollgruppe)", zufall_kontrolle),
]

# Ausstiegs-Test: dieselben 3 Regeln mit verschiedenen Stop/Ziel-Abstaenden (in ATR)
AUSSTIEGE = [(1.0, 1.5), (1.0, 2.0), (1.0, 3.0), (1.5, 2.25), (1.5, 3.0), (1.5, 4.5), (2.0, 3.0), (2.0, 4.0), (2.0, 6.0)]
AUSSTIEG_REGELN = [("EMA-Kreuzung 9/21", ema_kreuzung(9, 21)), ("Ausbruch 20 Kerzen", donchian(20)),
                   ("Trend + Ruecksetzer (RSI)", trend_ruecksetzer)]


def teste(k, ticks, zeiten, regel, start=60, stop_atr=STOP_ATR, ziel_atr=ZIEL_ATR, d=None):
    d = d or vorbereiten(k)
    trades, frei = [], 0
    for i in range(max(start, 2), len(k)):
        t_ende = k[i][0]
        if t_ende < frei:
            continue
        r = regel(d, i)
        if not r:
            continue
        p, a = d["c"][i], d["atr"][i]
        stop = p - stop_atr * a if r == "LONG" else p + stop_atr * a
        ziel = p + ziel_atr * a if r == "LONG" else p - ziel_atr * a
        risiko = 100 * stop_atr * a / p
        if risiko < MIN_RISIKO_PCT:
            continue
        erg, minuten, _, _ = L.ausgang(ticks, zeiten, t_ende, r, stop, ziel)
        if minuten > MAX_STUNDEN * 60 and erg != "offen":
            erg = "offen"
        trades.append(dict(t=t_ende, richtung=r, rr=ziel_atr / stop_atr, risiko_pct=risiko,
                           gewinn_pct=100 * ziel_atr * a / p, ergebnis=erg, minuten=minuten,
                           entry=p, stop=stop, ziel=ziel))
        frei = t_ende + max(minuten, 15) * 60 if erg != "offen" else t_ende + MAX_STUNDEN * 3600
    return trades


def aussage(n):
    return "keine (unter 30)" if n < 30 else "schwach (30 bis 99)" if n < 100 else "brauchbar (100+)"


def zeile(name, s):
    return "| %s | %d | %d | %d | %d | %s | %s | %s | %s |" % (
        name, s["alle"], s["ziel"], s["stop"], s["offen"], L.f(s["quote"], "%.0f %%"),
        L.f(s["erwartung"], "%+.2f"), L.f(s["dauer"], "%.0f Min"), aussage(s["n"]))


KOPF = ["| Regel | Trades | Ziel | Stop | offen | Trefferquote | Ø Ergebnis in R | Ø Dauer | Aussagekraft |",
        "|---|---|---|---|---|---|---|---|---|"]


def schreiben(zeilen, ausstiege, tage, ncand):
    ordner = L.VAULT / "Lernen" / "Auswertung"; ordner.mkdir(parents=True, exist_ok=True)
    jetzt = datetime.now(L.TZ).strftime("%d.%m.%Y %H:%M")
    z = ["---", "tags: [lernen, strategie-labor, auswertung]", "---", "# Strategie-Vergleich", "",
         "Teil von [[Lehrplan Trading]] - [[Auswertung Uebersicht]] - [[Chatanalyse - Offene Punkte]]",
         "Paper Trading, keine Anlageberatung. Es werden keine Handy-Alarme verschickt, das ist nur ein Test.", "",
         "Stand: %s. Datenbasis: **%.1f Tage** Kurse, %d Kerzen (15 Minuten). Getestete Regeln: **%d**." % (jetzt, tage, ncand, len(zeilen)), "",
         "Alle Regeln werden Kerze fuer Kerze abgespielt, ohne in die Zukunft zu schauen. Standard-Ausstieg fuer alle: "
         "Stop %.1f x ATR, Ziel %.1f x ATR, also R:R %.0f. So vergleicht man nur die Einstiegsregeln. Gebuehren-Annahme: %.2f %% pro Trade." % (STOP_ATR, ZIEL_ATR, ZIEL_ATR / STOP_ATR, L.FEE_PCT), "",
         "## Rangliste (nach Ø Ergebnis in R, Regeln mit 30+ Trades zuerst)", ""] + KOPF
    gut = sorted([x for x in zeilen if x[1]["n"] >= 30 and x[1]["erwartung"] is not None], key=lambda x: -x[1]["erwartung"])
    rest = sorted([x for x in zeilen if x not in gut], key=lambda x: -x[1]["alle"])
    for name, s in gut + rest:
        z.append(zeile(name, s))
    z += ["", "R: ein Verlust ist -1, ein Gewinn ist +2 (vor Gebuehren). Ein Wert ueber 0 heisst: im Schnitt gewinnbringend. "
          "Bei R:R 2 reicht eine Trefferquote von etwa 33 % fuer Null, plus Gebuehren etwas mehr.", "",
          "## Ausstiege im Vergleich (3 Referenz-Regeln)", "",
          "Gleiche Einstiege, aber anderer Stop und anderes Ziel (in ATR). Zeigt, ob der Ausstieg mehr bringt als der Einstieg.", ""]
    z += ["| Regel | Stop / Ziel | Trades | Trefferquote | Ø Ergebnis in R | Aussagekraft |", "|---|---|---|---|---|---|"]
    for name, st, zi, s in ausstiege:
        z.append("| %s | %.1f / %.2f ATR | %d | %s | %s | %s |" % (name, st, zi, s["alle"], L.f(s["quote"], "%.0f %%"), L.f(s["erwartung"], "%+.2f"), aussage(s["n"])))
    z += ["", "## Was daraus folgt", ""]
    if not gut:
        z.append("- **Noch keine Regel hat 30 abgeschlossene Trades.** Rangliste und Empfehlung waeren Zufall. Weiter sammeln.")
    elif gut[0][1]["erwartung"] <= 0:
        z.append("- **Keine Regel mit mindestens 30 Trades ist im Schnitt im Plus.** Am wenigsten schlecht: %s (Ø %+.2f R, %d Trades)." % (gut[0][0], gut[0][1]["erwartung"], gut[0][1]["n"]))
    else:
        z.append("- Beste Regel mit mindestens 30 Trades: **%s** (Ø %+.2f R, %d Trades). Das ist ein Hinweis, kein Beweis." % (gut[0][0], gut[0][1]["erwartung"], gut[0][1]["n"]))
    z += ["- **Vorsicht, Zufallstreffer:** Bei %d getesteten Regeln sieht mit Sicherheit eine nur durch Glueck gut aus (Overfitting). "
          "Eine Regel erst uebernehmen, wenn sie auch auf neuen, ungesehenen Kursen im Plus ist (Walk-Forward), und nur wenn mehrere aehnliche Regeln gleichzeitig gut sind." % len(zeilen),
          "- Ein einzelner Spitzenwert zaehlt weniger als eine ganze Gruppe (z. B. alle Ausbruch-Regeln) im Plus.",
          "- Diese Auswertung veraendert den Handy-Waechter nicht.", "",
          "## So kommt eine neue Regel dazu", "",
          "In Claude sagen: \"Baue mir eine Regel fuer das Strategie-Labor, die ...\" Sie wird in `bot/strategie_labor.py` eingetragen und taucht in der naechsten Nacht in dieser Tabelle auf.", ""]
    (ordner / "Strategie-Vergleich.md").write_text("\n".join(z), encoding="utf-8")


HTML = r"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NecroBull</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg%20xmlns%3D%27http://www.w3.org/2000/svg%27%20viewBox%3D%270%200%2064%2064%27%3E%3Crect%20width%3D%2764%27%20height%3D%2764%27%20rx%3D%2714%27%20fill%3D%27%2306191f%27/%3E%3Cellipse%20cx%3D%2732%27%20cy%3D%2734%27%20rx%3D%2713%27%20ry%3D%2714%27%20fill%3D%27none%27%20stroke%3D%27%2325c9d3%27%20stroke-width%3D%276%27/%3E%3Cpath%20d%3D%27M32%206V17M32%2051V60%27%20stroke%3D%27%2325c9d3%27%20stroke-width%3D%274%27%20stroke-linecap%3D%27round%27/%3E%3C/svg%3E">
<style>
:root{color-scheme:dark;--bg:#0a181a;--s1:#071f28;--tx:#eefaf8;--tx2:#8fb8bc;--grid:#134550;--line:#25c9d3;--win:#37e07f;--loss:#ff5468;--long:#37e07f;--short:#ff5468;--sel:#0e3842;--gold:#8eeaf0;--vio:#25c9d3}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
header{padding:16px 20px 8px}h1{margin:0;font-size:20px}.sub{color:var(--tx2);font-size:12px;margin-top:2px}
.warn{margin:8px 20px 0;padding:8px 12px;background:var(--s1);border:1px solid var(--grid);border-radius:8px;font-size:12px;color:var(--tx2)}
.filter{display:flex;gap:12px;flex-wrap:wrap;align-items:center;padding:12px 20px}
.filter label{font-size:12px;color:var(--tx2)}select,button{font:inherit;color:var(--tx);background:var(--s1);border:1px solid var(--grid);border-radius:6px;padding:4px 8px}
.seg button{border-radius:0;margin:0 -1px 0 0}.seg button:first-child{border-radius:6px 0 0 6px}.seg button:last-child{border-radius:0 6px 6px 0;margin:0}.seg button.on{background:var(--sel);border-color:var(--line)}
main{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.45fr);gap:16px;padding:0 20px 24px;align-items:start}
@media (max-width:1100px){main{grid-template-columns:minmax(0,1fr)}}
@media (max-width:600px){header,.filter{padding-left:12px;padding-right:12px}.warn{margin-left:12px;margin-right:12px}main{padding:0 12px 24px}.card{padding:8px}table{font-size:12px}}
#sum{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;padding:12px 20px 0}#sum .kpi{background:var(--s1)}#sum{align-items:start}#sum .kpi b{font-size:15px;line-height:1.25}
tr.dim{opacity:.55}.dir-l{color:var(--long);font-weight:600}.dir-s{color:var(--short);font-weight:600}.badge{display:inline-block;margin-left:6px;padding:0 5px;border:1px solid var(--grid);border-radius:8px;font-size:10px;color:var(--tx2)}#rules{max-height:85vh}#rules td:first-child{white-space:normal;min-width:130px;line-height:1.3}#rules th,#rules td{padding:5px 4px}
.card{background:var(--s1);border:1px solid var(--grid);border-radius:10px;padding:12px;overflow:auto}
h2{font-size:14px;margin:0 0 8px}table{border-collapse:collapse;width:100%;font-size:12.5px}th,td{padding:5px 6px;text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left}th{color:var(--tx2);font-weight:600;cursor:pointer;border-bottom:1px solid var(--grid);position:sticky;top:0;background:var(--s1)}
tr.rule{cursor:pointer}tr.rule:hover{background:var(--sel)}tr.rule.on{background:var(--sel);font-weight:600}
.pos{color:var(--win)}.neg{color:var(--loss)}.mut{color:var(--tx2)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:8px;margin-bottom:10px}
.kpi{border:1px solid var(--grid);border-radius:8px;padding:6px 10px}.kpi b{display:block;font-size:18px}.kpi span{font-size:11px;color:var(--tx2)}
svg{width:100%;height:auto;display:block}svg text{fill:var(--tx2);font-size:10px}.legend{font-size:11px;color:var(--tx2);margin:4px 0 12px;display:flex;gap:14px;flex-wrap:wrap}
#tip{position:fixed;pointer-events:none;background:var(--s1);border:1px solid var(--grid);border-radius:6px;padding:6px 8px;font-size:12px;box-shadow:0 2px 8px #0003;display:none;z-index:9;max-width:260px}
.tl{max-height:300px;overflow:auto}.ana{border:1px solid var(--grid);border-radius:8px;padding:8px 12px;margin:0 0 12px;font-size:13px}.ana ul{margin:6px 0 0;padding-left:18px}.ana li{margin:3px 0}#segR{display:inline-flex}

#sum{display:block;padding:12px 20px 0}.sg{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px}.vl{margin-top:8px;font-size:13px;color:var(--tx2)}
.live{display:inline-flex;align-items:center;gap:5px;color:var(--tx);margin-right:8px}.live i{width:8px;height:8px;border-radius:50%;background:var(--win);display:inline-block;box-shadow:0 0 0 3px #37e07f33}
#rules{position:sticky;top:8px;max-height:calc(100vh - 16px)}
@media (max-width:1100px){#rules{position:static;max-height:60vh}}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:7px;border:1.5px solid var(--tx2);vertical-align:-1px;flex:none}.dot.l1{border-color:var(--long)}.dot.l2{border-color:var(--long);background:var(--long)}.dot.l3{border-color:var(--long);background:var(--long);box-shadow:0 0 0 2px #25c9d366}
.hint{font-size:11px;color:var(--tx2);margin:-4px 0 8px}
.sumc{position:relative}.sumc .bar{position:absolute;right:2px;top:4px;bottom:4px;opacity:.22;border-radius:3px}.sumc i{position:relative;font-style:normal}
.dh{margin-bottom:10px}.big{font-size:18px;margin:0 0 6px}.vb{display:flex;align-items:center;font-size:12.5px;padding:6px 10px;border:1px solid var(--grid);border-radius:8px;color:var(--tx2)}.vb.v0,.vb.v1{border-color:#37808a;color:#8eeaf0}.vb.v3{border-color:var(--long);color:var(--tx)}
.sh{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin:14px 0 6px}.sh h2{margin:0}
tr.tr{cursor:pointer}tr.tr:hover{background:var(--sel)}tr.tr.hl{background:#17363a;outline:1px solid #8eeaf0}
.res{display:inline-block;min-width:68px;text-align:center;padding:1px 8px;border-radius:10px;font-size:11.5px;font-weight:600}.res.w{background:#37e07f30;color:#37e07f}.res.l{background:#ff546830;color:#ff5468}.res.o{background:#25c9d330;color:#8eeaf0}
details.warn summary{cursor:pointer;color:var(--tx)}details.warn ul{margin:8px 0 2px;padding-left:18px}details.warn li{margin:4px 0}
.tl{max-height:340px}
.sec{margin-top:14px}
#rules .filter{padding:0 0 10px;gap:8px 12px}#rules .filter label{font-size:11.5px}.stale{color:#8eeaf0}th .ar{color:var(--long)}

body{background-color:var(--bg);background-image:radial-gradient(900px 420px at 12% -8%,#24545a66,transparent 70%),linear-gradient(#ffffff08 1px,transparent 1px),linear-gradient(90deg,#ffffff08 1px,transparent 1px);background-size:auto,44px 44px,44px 44px;background-attachment:fixed}
h1{font-size:23px;letter-spacing:-.01em}.card{border-radius:14px}.kpi{border-radius:10px}
tr.rule.on{box-shadow:inset 3px 0 0 #25c9d3}
button:focus-visible,select:focus-visible,input:focus-visible,summary:focus-visible{outline:2px solid #6ee7ff;outline-offset:2px}
.hero{display:grid;grid-template-columns:minmax(260px,340px) minmax(0,1fr);gap:24px;padding:22px 26px;border:1px solid #2a636a;border-radius:18px;background:radial-gradient(120% 150% at 0% 0%,#1e454a 0%,#0d1e20 62%);box-shadow:0 0 70px -30px #25c9d3aa;margin-bottom:10px;overflow:hidden}
.hk{font-size:13px;color:var(--tx2)}
.hp{font:700 56px/1.05 ui-monospace,"SF Mono",Menlo,Consolas,monospace;letter-spacing:-.045em;margin:4px 0;font-variant-numeric:tabular-nums}
.hc{font-size:15px;font-weight:600}
.hm{margin-top:18px}.hmb{height:8px;border-radius:5px;background:var(--short);overflow:hidden}.hmb i{display:block;height:100%;background:var(--long)}
.hml{display:flex;justify-content:space-between;font-size:13px;font-weight:600;margin-top:7px}.hmt{font-size:12px;color:var(--tx2);margin-top:6px}
.hr{position:relative;min-width:0;align-self:end}.hr svg{height:172px}
.pulse{position:absolute;right:-4px;width:10px;height:10px;margin-top:-5px;border-radius:50%;background:#25c9d3;box-shadow:0 0 0 0 #25c9d399;animation:pl 2.2s infinite}
@keyframes pl{70%{box-shadow:0 0 0 12px #25c9d300}100%{box-shadow:0 0 0 0 #25c9d300}}
@media (prefers-reduced-motion:reduce){.pulse{animation:none}}
.hax{display:flex;justify-content:space-between;font-size:11px;color:var(--tx2);margin-top:4px}
@media (max-width:800px){.hero{grid-template-columns:minmax(0,1fr);padding:16px}.hp{font-size:42px}}

body{background-image:radial-gradient(900px 460px at 10% -10%,#1f8f9866,transparent 70%),radial-gradient(700px 380px at 95% -5%,#1f8f9855,transparent 70%),linear-gradient(#ffffff08 1px,transparent 1px),linear-gradient(90deg,#ffffff08 1px,transparent 1px);background-size:auto,auto,44px 44px,44px 44px}
tr.rule.on{box-shadow:inset 3px 0 0 #8eeaf0}
button:focus-visible,select:focus-visible,input:focus-visible,summary:focus-visible{outline-color:#8eeaf0}
.seg button.on{border-color:#25c9d3}
.live i{background:#25c9d3;box-shadow:0 0 0 3px #25c9d344}
.dot.l1{border-color:var(--line)}.dot.l2{border-color:var(--line);background:var(--line)}.dot.l3{border-color:var(--line);background:var(--line);box-shadow:0 0 0 2px #25c9d366}
.res.w{background:#8eeaf026;color:#8eeaf0}.res.l{background:#8eeaf026;color:#8eeaf0}.res.o{background:#25c9d32e;color:#8eeaf0}
.vb.v0,.vb.v1{border-color:#25c9d3;color:#8eeaf0}.vb.v3{border-color:#8eeaf0;color:var(--tx)}
tr.tr.hl{background:#234b50;outline:1px solid #8eeaf0}
.hero{border:1px solid #1f8f98;background:radial-gradient(120% 150% at 0% 0%,#25565c 0%,#0c1d1f 62%);box-shadow:0 0 80px -30px #25c9d3cc,0 0 40px -26px #8eeaf088}
.hp{background:linear-gradient(180deg,#f5f5f7,#8eeaf0);-webkit-background-clip:text;background-clip:text;color:transparent}
.pulse{background:#8eeaf0;animation:pl2 2.2s infinite}
@keyframes pl2{70%{box-shadow:0 0 0 12px #8eeaf000}100%{box-shadow:0 0 0 0 #8eeaf000}}
@media (prefers-reduced-motion:reduce){.pulse{animation:none}}
th .ar{color:#8eeaf0}

/* v10: petrol-tuerkis, Gold und Violett als Akzente */
body{background-color:var(--bg);background-image:radial-gradient(1100px 560px at 6% -14%,#0f6f7a66,transparent 70%),radial-gradient(760px 420px at 102% -4%,#25c9d355,transparent 70%),radial-gradient(900px 480px at 55% 118%,#0b4f5a55,transparent 70%),linear-gradient(#25c9d30d 1px,transparent 1px),linear-gradient(90deg,#25c9d30d 1px,transparent 1px);background-size:auto,auto,auto,44px 44px,44px 44px}
h1,h2,.big{font-family:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif;font-weight:600;letter-spacing:.01em}
h1{font-size:28px;background:linear-gradient(90deg,#f5f5f7,#8eeaf0 55%,#8eeaf0);-webkit-background-clip:text;background-clip:text;color:transparent;display:inline-block}
h2{font-size:18px;color:#f5f5f7}.big{font-size:21px;color:#f5f5f7}
.card,.warn,details.warn{border:1px solid #1b5560}
.card{background:linear-gradient(180deg,#0a2a34 0%,#071f28 55%,#061a22 100%);box-shadow:inset 0 1px 0 #8eeaf040,0 18px 50px -30px #000,0 0 40px -30px #25c9d3}
.warn{background:#061b23}
.kpi{background:linear-gradient(180deg,#0a2933,#071f28);border:1px solid #1b5560;box-shadow:inset 0 1px 0 #8eeaf022}
#sum .kpi b,.kpi b{color:#f5f5f7}
th{background:#0a2a34;color:#8fb8bc;border-bottom:1px solid #1f6a74}
th .ar{color:var(--gold)}
tr.rule:hover,tr.tr:hover{background:#0c3340}
tr.rule.on{background:#0e3842;box-shadow:inset 3px 0 0 var(--gold)}
button,select{background:#08252e;border-color:#1b5560}
.seg button.on{background:linear-gradient(180deg,#14606b,#0e4650);border-color:var(--gold);color:#f5f5f7}
button:focus-visible,select:focus-visible,input:focus-visible,summary:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
.live i{background:#25c9d3;box-shadow:0 0 0 3px #25c9d344}
.dot.l1{border-color:var(--line)}.dot.l2{border-color:var(--line);background:var(--line)}.dot.l3{border-color:var(--gold);background:var(--gold);box-shadow:0 0 0 2px #8eeaf055}
.dir-l::before{content:"\25B2\00a0";font-size:.8em}.dir-s::before{content:"\25BC\00a0";font-size:.8em}
.res.w{background:#37e07f22;color:#37e07f}.res.l{background:#ff546822;color:#ff5468}.res.o{background:#25c9d32a;color:#8eeaf0}
.vb.v0,.vb.v1{border-color:#25c9d3;color:#8eeaf0;background:#25c9d312}.vb.v3{border-color:var(--gold);color:var(--tx);background:#8eeaf012}
tr.tr.hl{background:#265960;outline:1px solid var(--gold)}
.hero{border:1px solid #2a6f78;background:radial-gradient(90% 140% at 0% 0%,#0f5560 0%,#07202a 55%,#11272a 100%);box-shadow:inset 0 1px 0 #8eeaf055,0 0 90px -34px #25c9d3,0 0 70px -40px #25c9d3}
.hk{color:#a8d0d2;letter-spacing:.02em}
.hp{background:linear-gradient(180deg,#f5f5f7 0%,#8eeaf0 60%,#8eeaf0 100%);-webkit-background-clip:text;background-clip:text;color:transparent}
.pulse{background:var(--gold);animation:pl4 2.2s infinite}
@keyframes pl4{70%{box-shadow:0 0 0 12px #8eeaf000}100%{box-shadow:0 0 0 0 #8eeaf000}}
@media (prefers-reduced-motion:reduce){.pulse{animation:none}}
.hmb{background:#ff5468}.hmb i{background:#37e07f}
.sumc .bar{opacity:.28}
details.warn summary{color:#f5f5f7}
.tl{max-height:380px}
#tip{background:#071f28;border-color:var(--gold)}

/* v11: Kandidaten-Check, CSV */
.cand{margin:12px 0 0}
.candk{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin:10px 0}
.chip{display:inline-block;margin-left:7px;padding:0 7px;border-radius:9px;font-size:10px;font-weight:700;letter-spacing:.02em;white-space:nowrap}
.chip.k{background:#8eeaf026;color:#8eeaf0;border:1px solid #8eeaf088}
.chip.b{background:#25c9d326;color:#8eeaf0;border:1px solid #25c9d388}
.candt{width:100%}.candt td:first-child{white-space:normal}
.twin{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:12px;margin:12px 0 0}
@media (max-width:1100px){.twin{grid-template-columns:minmax(0,1fr)}}
.cl{display:flex;flex-wrap:wrap;gap:6px 8px;margin-top:8px;font-size:12px}
.cl button{display:inline-flex;align-items:center;gap:6px;padding:2px 9px;border-radius:12px;cursor:pointer}
.cl button i{width:10px;height:10px;border-radius:3px;display:inline-block}
.ghost{font-size:11.5px;padding:3px 10px;border-color:#2c646b;color:#8eeaf0;cursor:pointer}
.ghost:hover{background:#0e3842}
.zv{font-size:12.5px;color:var(--tx2);margin:8px 0 0;padding:6px 10px;border-left:3px solid var(--gold);background:#8eeaf010;border-radius:0 8px 8px 0}

/* v12 */
td.pos,td.neg,td.mut{white-space:nowrap}

/* v13: Update-Banner, Ticker, Status, Simulation, Geld */
#nw .nwb{margin:10px 20px 0;padding:10px 14px;border:1px solid var(--gold);background:#8eeaf014;border-radius:12px;display:flex;justify-content:space-between;align-items:center;gap:12px;font-size:13px}
#nx{margin-left:6px}
.sysl{display:grid;gap:2px}.sysl div{display:flex;justify-content:space-between;gap:12px;padding:6px 0;border-bottom:1px solid #134550;font-size:13px}.sysl span:first-child{color:var(--tx2)}.sysl b{font-weight:600;text-align:right}
.mcs{width:100%;height:auto;margin:2px 0}.mcl{margin:6px 0 0;padding-left:18px;font-size:13px}.mcl li{margin:4px 0}
.rkf{display:flex;gap:14px;flex-wrap:wrap;margin:6px 0 8px}.rkf label{font-size:12px;color:var(--tx2);display:flex;flex-direction:column;gap:3px}
.rkf input{font:inherit;color:var(--tx);background:#08252e;border:1px solid #1b5560;border-radius:6px;padding:4px 8px;width:140px}
.rkt{width:100%}.rkt td{text-align:left;padding:5px 4px;border-bottom:1px solid #134550;font-size:13px}.rkt td:last-child{text-align:right}
@media (max-width:600px){#nw .nwb{margin:10px 12px 0}}

/* v14: aufgeraeumt */
details.fold>summary{font-family:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif;font-size:18px;font-weight:600;color:#f5f5f7;cursor:pointer;padding:2px 0;list-style-position:inside}
details.fold[open]>summary{margin-bottom:8px}
details.fold.sec{border-top:1px solid #134550;padding-top:10px}
details.tkd{margin-top:12px}
#tick th,#tick td{text-align:left}#tick th:last-child,#tick td:last-child{text-align:right}
details.mini{margin-top:8px;font-size:12px;color:var(--tx2)}details.mini summary{cursor:pointer;color:#a8d0d2}details.mini ul{margin:6px 0 0;padding-left:18px}details.mini li{margin:4px 0}
.vl{font-size:12px;color:var(--tx2);opacity:.85}

/* v15: NecroBull (frueher NEPCON) */
/* v16: Wortmarke als Logo */
header{position:relative;min-height:46px;padding-right:200px}
h1.wm{position:absolute;right:20px;top:14px;margin:0;font-size:21px;letter-spacing:.24em;padding-left:.24em;font-weight:600;background:none;color:#f5f5f7;-webkit-text-fill-color:#f5f5f7;opacity:0;animation:lgin 1.2s ease .2s forwards}
h1.wm .o{position:relative;display:inline-block;box-sizing:border-box;width:.7em;height:.74em;margin:0 .1em 0 .04em;border:.12em solid #25c9d3;border-radius:50%;color:transparent;-webkit-text-fill-color:transparent;overflow:visible;vertical-align:baseline;box-shadow:0 0 12px #25c9d355,inset 0 0 8px #25c9d333}
h1.wm .o::before,h1.wm .o::after{content:"";position:absolute;left:50%;width:2px;margin-left:-1px;height:.26em;background:#8eeaf0;border-radius:1px}
h1.wm .o::before{top:-.38em}h1.wm .o::after{bottom:-.38em}
@keyframes lgin{to{opacity:1}}
@media (prefers-reduced-motion:reduce){h1.wm{animation:none;opacity:1}}
@media (max-width:600px){h1.wm{right:12px;font-size:17px;letter-spacing:.2em}header{padding-right:20px;padding-top:46px}}

/* v19: reicher, Funding, Termine */
::selection{background:#8eeaf055;color:#fff}
*{scrollbar-width:thin;scrollbar-color:#1f6a74 #061a22}
body::before{content:"";position:fixed;inset:0;pointer-events:none;z-index:0;background:radial-gradient(700px 340px at 90% 0%,#8eeaf014,transparent 70%),radial-gradient(900px 460px at 0% 100%,#25c9d314,transparent 70%),radial-gradient(600px 300px at 100% 100%,#25c9d312,transparent 70%)}
header,#nw,#sum,main,.warn{position:relative;z-index:1}
header::after{content:"";position:absolute;left:20px;right:20px;bottom:0;height:1px;background:linear-gradient(90deg,#25c9d300,#25c9d3bb,#8eeaf0cc,#25c9d3bb,#25c9d300)}
.warn{background:linear-gradient(90deg,#08262f,#061b23);border-left:3px solid #8eeaf0}
.card{position:relative;background:linear-gradient(165deg,#0d3540 0%,#08232c 45%,#061a22 100%);border:1px solid #20707a;box-shadow:inset 0 1px 0 #8eeaf066,0 24px 60px -30px #000,0 0 50px -36px #25c9d3}
.card::before{content:"";position:absolute;left:22px;right:22px;top:0;height:1px;background:linear-gradient(90deg,transparent,#8eeaf0aa,transparent);pointer-events:none}
h2:not(.big)::before{content:"\25C6";color:#8eeaf0;font-size:.5em;vertical-align:.4em;margin-right:.6em;text-shadow:0 0 10px #8eeaf099}
details.fold>summary{letter-spacing:.01em}
.kpi,#sum .kpi{background:linear-gradient(180deg,#0e3743,#082630);border:1px solid #20707a;border-left:3px solid #25c9d3;box-shadow:inset 0 1px 0 #8eeaf030,0 10px 24px -18px #000}
.kpi b,#sum .kpi b{font-family:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif;font-size:21px;font-weight:600;background:linear-gradient(180deg,#f5f5f7,#8eeaf0);-webkit-background-clip:text;background-clip:text;color:transparent}
.kpi b.pos{background:none;color:var(--win)}.kpi b.neg{background:none;color:var(--loss)}
th{background:linear-gradient(180deg,#0f3844,#0a2a34);color:#aad4d6;letter-spacing:.02em;border-bottom:1px solid #2a8690}
tbody tr:nth-child(even){background:#ffffff05}
tr.rule:hover,tr.tr:hover{background:linear-gradient(90deg,#10424e,#0c3340)}
.chip.k{box-shadow:0 0 14px -3px #8eeaf0aa}.chip.b{box-shadow:0 0 14px -4px #25c9d3aa}
.seg button.on{background:linear-gradient(135deg,#16707b,#1f8f98);border-color:#8eeaf0;color:#f5f5f7}
.hero{border:1px solid #3a8a92;box-shadow:inset 0 1px 0 #8eeaf088,0 30px 90px -40px #25c9d3bb,0 0 80px -36px #25c9d3aa}
.hp{filter:drop-shadow(0 0 18px #8eeaf044)}
.dh{padding-bottom:6px;border-bottom:1px solid #1b5560}
.zv{background:linear-gradient(90deg,#8eeaf018,#8eeaf005)}
.umf{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:12px;margin:12px 0 0}
@media (max-width:1100px){.umf{grid-template-columns:minmax(0,1fr)}}
.umc{margin:0}
.fbig{font:600 34px/1.1 "Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif;margin:2px 0 2px;letter-spacing:.01em}.fbig small{font:12px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--tx2);margin-left:6px;letter-spacing:0}
.fsub{font-size:12px;color:var(--tx2);margin-bottom:8px}
.fsp{height:56px;margin:2px 0 0}
.fl{list-style:none;margin:8px 0 6px;padding:0;display:grid;gap:4px}.fl li{display:flex;justify-content:space-between;gap:12px;font-size:13px;color:var(--tx2);padding:4px 0;border-bottom:1px solid #134550}.fl b{color:var(--tx)}
.trm{width:100%}.trm td{text-align:left;padding:8px 6px;border-bottom:1px solid #134550;font-size:13px}.trm td.cdc{text-align:right;color:#8eeaf0;font-weight:600}
.trm tr.soon td{background:#8eeaf014}.trm tr.soon td.cdc{color:#8eeaf0}

/* v20: alle Regeln auf einen Blick */
main{grid-template-columns:minmax(0,1fr)}
#rules{position:relative;max-height:none}
.tabs2{display:grid;gap:26px;margin-top:6px}
#rules .kpis{margin:8px 0 10px}

/* v21: beste Strategie */
.best{margin:12px 0 0;border:1px solid #8eeaf099!important;background:linear-gradient(135deg,#1b3d40 0%,#0a2630 55%,#1c4045 100%)!important;box-shadow:inset 0 1px 0 #8eeaf0cc,0 0 60px -26px #8eeaf0,0 24px 60px -30px #000!important}
.bn{font:600 32px/1.15 "Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif;background:linear-gradient(180deg,#f5f5f7,#8eeaf0);-webkit-background-clip:text;background-clip:text;color:transparent;cursor:pointer;margin:2px 0 8px;display:inline-block}
.bn:hover{filter:brightness(1.15)}
.bnew{display:inline-block;margin:0 0 8px 14px;padding:2px 10px;border-radius:12px;font-size:12px;font-weight:700;color:#8eeaf0;background:#25c9d326;border:1px solid #25c9d388;vertical-align:6px}
@media (max-width:600px){.bn{font-size:24px}}

/* v22: NecroBull, kleinere Analysen */
h1.wm{letter-spacing:.1em;padding-left:.1em;font-size:23px}
@media (max-width:600px){h1.wm{letter-spacing:.06em;font-size:19px}}
.dcols{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);gap:22px;align-items:start}
@media (max-width:1250px){.dcols{grid-template-columns:minmax(0,1fr)}}
.dl,.dr{min-width:0}
#pr,#eq{max-width:900px}

/* v23: kompakter */
body{max-width:1320px;margin:0 auto;font-size:13px}
.hero{padding:14px 20px;gap:16px}
.hp{font-size:38px;margin:2px 0}
.hc{font-size:13px}
.hm{margin-top:10px}
.hr svg{height:104px}
.card{padding:10px 12px}
h2{font-size:15px;margin-bottom:6px}
details.fold>summary{font-size:15px}
.big{font-size:18px}
.kpis{gap:6px;margin-bottom:8px;grid-template-columns:repeat(auto-fit,minmax(100px,1fr))}
.kpi{padding:4px 10px;border-radius:9px}
.kpi b,#sum .kpi b{font-size:16px}
.kpi span{font-size:10.5px}
.bn{font-size:24px;margin:0 0 6px}
.fbig{font-size:24px}
.fsp{height:44px}
.fl li{padding:3px 0;font-size:12px}
.trm td{padding:5px 6px;font-size:12px}
table{font-size:12px}
th,td{padding:3px 6px}
.rkt td{padding:4px;font-size:12px}
.zv{font-size:12px;padding:5px 9px}
.warn{font-size:11.5px;padding:6px 10px}
.umf{gap:10px;margin-top:10px}
.best{margin-top:10px}
@media (max-width:600px){.hp{font-size:32px}.bn{font-size:20px}}

/* v25: Regeln ein- und ausfahrbar */
details.fold>summary::marker{color:#8eeaf0}
details#rules>summary{cursor:pointer}
details#rules[open]>summary{margin-bottom:8px}
details.fold>summary{cursor:pointer}details.fold[open]>summary{margin-bottom:8px}.umf{align-items:start}details.fold.sec{margin-top:12px}details.fold.sec>summary{font-size:14px}details.card.fold>summary{font-size:15px}.best>summary{color:#f5f5f7}

/* v27: schwarz-weiss, Gewinn gruen, Verlust rot, kleine Akzente in Blau, Violett, Gold. Logo unveraendert. */
:root{--bg:#000;--s1:#0b0b0b;--tx:#f5f5f5;--tx2:#9b9b9b;--grid:#2b2b2b;--line:#25c9d3;--sel:#171717}
body{background:#000;background-image:none;color:#f5f5f5}
body::before{display:none}
::selection{background:#25c9d366;color:#fff}
*{scrollbar-color:#3a3a3a #000}
header::after{background:linear-gradient(90deg,#25c9d300,#25c9d3cc,#25c9d3cc,#8eeaf0cc,#8eeaf000)}
.warn,details.warn{background:#0b0b0b;border:1px solid #2b2b2b;border-left:3px solid #8eeaf0;color:#9b9b9b}
details.warn summary{color:#f5f5f5}
.card{background:#0b0b0b;border:1px solid #2b2b2b;box-shadow:none}
.card::before{background:linear-gradient(90deg,transparent,#ffffff30,transparent)}
h2,.big,details.fold>summary,.best>summary,details.card.fold>summary{color:#fff}
h2:not(.big)::before{color:#8eeaf0;text-shadow:none}
details.fold>summary::marker{color:#8eeaf0}
details.fold.sec{border-top:1px solid #2b2b2b}
.kpi,#sum .kpi{background:#000;border:1px solid #2b2b2b;border-left:3px solid #25c9d3;box-shadow:none}
.kpi b,#sum .kpi b{background:none;color:#fff;-webkit-text-fill-color:#fff}
.kpi b.pos{color:var(--win);-webkit-text-fill-color:var(--win)}.kpi b.neg{color:var(--loss);-webkit-text-fill-color:var(--loss)}
.kpi span{color:#9b9b9b}
th{background:#0b0b0b;color:#9b9b9b;border-bottom:1px solid #333}
tbody tr:nth-child(even){background:#ffffff06}
tr.rule:hover,tr.tr:hover{background:#171717}
tr.rule.on{background:#171717;box-shadow:inset 3px 0 0 #8eeaf0}
tr.tr.hl{background:#172d30;outline:1px solid #25c9d3}
button,select{background:#0b0b0b;border-color:#333;color:#f5f5f5}
button:hover{border-color:#777}
.seg button.on{background:#fff;color:#000;border-color:#fff}
button:focus-visible,select:focus-visible,input:focus-visible,summary:focus-visible{outline:2px solid #25c9d3}
.ghost{border-color:#333;color:#f5f5f5}.ghost:hover{background:#171717}
.live i{background:#25c9d3;box-shadow:0 0 0 3px #25c9d344}
.dot{border-color:#777}.dot.l1{border-color:#25c9d3}.dot.l2{border-color:#25c9d3;background:#25c9d3}.dot.l3{border-color:#8eeaf0;background:#8eeaf0;box-shadow:0 0 0 2px #8eeaf055}
.hero{background:#050505;border:1px solid #2b2b2b;box-shadow:inset 0 1px 0 #ffffff22}
.hk,.hmt,.hax,.fsub,.hint,.sub{color:#9b9b9b}
.hp{background:none;color:#fff;-webkit-text-fill-color:#fff;filter:none}
.pulse{background:#8eeaf0}
.best{background:#050505!important;border:1px solid #8eeaf099!important;box-shadow:inset 0 1px 0 #8eeaf088!important}
.bn{background:none;color:#fff;-webkit-text-fill-color:#fff}
.bnew{color:#8eeaf0;background:#25c9d31f;border-color:#25c9d388}
.chip.k,.chip.b{box-shadow:none}
.zv{background:#ffffff08;border-left:3px solid #8eeaf0;color:#bdbdbd}
.dh{border-bottom:1px solid #2b2b2b}
.vb{border-color:#2b2b2b}.vb.v0,.vb.v1{border-color:#25c9d3;color:#8eeaf0;background:#25c9d312}.vb.v3{border-color:#8eeaf0;color:#f5f5f5;background:#8eeaf012}
.res.w{background:#37e07f22;color:#37e07f}.res.l{background:#ff546822;color:#ff5468}.res.o{background:#25c9d326;color:#8eeaf0}
.fl li,.trm td,.rkt td,.sysl div{border-bottom:1px solid #222}
.fl b{color:#fff}
.trm td.cdc{color:#8eeaf0}.trm tr.soon td{background:#8eeaf012}
.rkf input{background:#000;border:1px solid #333;color:#fff}
#tip{background:#0b0b0b;border-color:#8eeaf0}
#nw .nwb{background:#0b0b0b;border:1px solid #8eeaf0}
details.mini summary{color:#bdbdbd}

/* v28: Start-Animation: Logo gross, zoomt raus bis oben rechts */
#intro{position:fixed;inset:0;z-index:1000;cursor:pointer;animation:introOut .01s 7s forwards}
@keyframes introOut{to{visibility:hidden;pointer-events:none}}
#ibg{position:absolute;inset:0;background:radial-gradient(60% 50% at 50% 50%,#12272a 0%,#050505 60%,#000 100%)}
#il{position:fixed!important;right:auto!important;margin:0!important;animation:none!important;opacity:0;transform-origin:0 0;will-change:transform,opacity;white-space:nowrap}
#il2{position:fixed;height:2px;border-radius:1px;background:linear-gradient(90deg,#25c9d300,#25c9d3,#25c9d3,#8eeaf0,#8eeaf000);opacity:0}
.ni #intro{display:none}
.iv h1.wm{animation:none;opacity:0}.id h1.wm{animation:none;opacity:1}
@media (prefers-reduced-motion:reduce){#intro{display:none}.iv h1.wm{opacity:1}}

/* v29: professioneller: ruhige Sans-Schrift, flache Flaechen, saubere Tabellen und Zahlen */
:root{--ui:-apple-system,BlinkMacSystemFont,"SF Pro Text","Inter","Segoe UI",Roboto,Helvetica,Arial,sans-serif;--tx:#ededed;--tx2:#8c8c8c;--grid:#1f1f1f;--s1:#0a0a0a}
html{-webkit-font-smoothing:antialiased;-moz-osx-font-smoothing:grayscale}
body{font-family:var(--ui);font-size:13px;line-height:1.5;font-feature-settings:"tnum" 1,"cv11" 1;color:var(--tx);padding-bottom:40px}
h1.wm{font-family:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif}
h2,.big,.bn,.fbig,.kpi b,#sum .kpi b,details.fold>summary{font-family:var(--ui)}
h2,details.fold>summary,.best>summary,details.card.fold>summary{font-size:13.5px;font-weight:600;letter-spacing:.005em;color:#f2f2f2}
h2:not(.big)::before{display:none}
.big{font-size:20px;font-weight:600;letter-spacing:-.01em;color:#fff}
details.fold>summary{padding:1px 0}
details.fold>summary::marker{color:#8eeaf0;font-size:.9em}
.card{background:#0a0a0a;border:1px solid #1f1f1f;border-radius:12px;padding:14px 16px;box-shadow:none}
.card::before{display:none}
details.fold.sec{border-top:1px solid #1a1a1a;padding-top:12px;margin-top:14px}
.warn,details.warn{background:#0a0a0a;border:1px solid #1f1f1f;border-radius:10px;padding:7px 12px;font-size:12px;color:#8c8c8c}
details.warn summary{color:#c9c9c9;font-weight:500}
.hero{background:#0a0a0a;border:1px solid #1f1f1f;border-radius:14px;box-shadow:none;padding:18px 22px;gap:28px}
.hk{font-size:12px;color:#8c8c8c;letter-spacing:.01em}
.hp{font:600 44px/1.05 var(--ui);letter-spacing:-.03em;font-variant-numeric:tabular-nums;margin:6px 0 4px}
.hc{font-size:13px}
.hml{font-size:12.5px}.hmt{font-size:12px}
.hmb{height:6px;border-radius:3px}
.kpis{gap:0;margin:6px 0 10px;grid-template-columns:repeat(auto-fit,minmax(104px,1fr))}
.kpi,#sum .kpi{background:none;border:0;border-left:1px solid #222;border-radius:0;box-shadow:none;padding:2px 16px}
.kpi:first-child,#sum .kpi:first-child{border-left:0;padding-left:0}
.kpi b,#sum .kpi b{font-size:20px;font-weight:600;letter-spacing:-.015em;font-variant-numeric:tabular-nums;line-height:1.2}
.kpi span{font-size:11.5px;color:#8c8c8c;margin-top:1px}
.best{background:#0a0a0a!important;border:1px solid #1f1f1f!important;border-top:2px solid #8eeaf0!important;box-shadow:none!important}
.bn{font-size:26px;font-weight:650;letter-spacing:-.02em;margin:4px 0 8px}
.bnew{vertical-align:4px}
.hint{font-size:11.5px;color:#767676;line-height:1.5;margin:6px 0 10px}
table{font-size:12.5px;font-variant-numeric:tabular-nums}
th{background:transparent;color:#7d7d7d;font-size:11.5px;font-weight:500;letter-spacing:.015em;border-bottom:1px solid #262626;padding:6px 8px}
td{padding:6px 8px;border-bottom:1px solid #141414}
tbody tr:nth-child(even){background:transparent}
tr.rule:hover,tr.tr:hover{background:#111}
tr.rule.on{background:#101010;box-shadow:inset 2px 0 0 #8eeaf0}
tr.rule td:first-child{font-weight:500}
.seg button{background:#0a0a0a;border-color:#262626;color:#bdbdbd;padding:4px 11px;font-size:12px}
.seg button.on{background:#ededed;color:#000;border-color:#ededed;font-weight:600}
button,select{border-radius:7px}
.filter{padding:2px 0 10px}
.umf,.best,.twin{margin-top:12px}.umf{gap:12px}
details.tkd{margin-top:12px}
.fbig{font-size:28px;font-weight:600;letter-spacing:-.02em}
.fbig small{font-size:12px;font-weight:400}
.fl li,.trm td,.rkt td{border-bottom:1px solid #161616}
.chip{font-weight:600;letter-spacing:.01em;border-radius:6px;padding:1px 8px}
.res{border-radius:6px;font-size:11.5px;min-width:72px}
.vb{border-radius:8px;font-size:12.5px;padding:6px 11px}
.zv{border-radius:0 8px 8px 0;font-size:12.5px;line-height:1.55}
.dh{padding-bottom:10px;margin-bottom:12px}
.legend{font-size:11.5px;gap:6px 16px;margin:6px 0 4px}
.rkf input{border-radius:7px}
#nw .nwb{border-radius:10px;font-size:12.5px}
#tip{border-radius:8px;box-shadow:0 8px 28px #000a}
header{padding-top:18px}.sub{font-size:12px;color:#8c8c8c}
header::after{opacity:.7}
.cd{font-variant-numeric:tabular-nums}
.kpi b.pos,#sum .kpi b.pos{color:var(--win);-webkit-text-fill-color:var(--win)}.kpi b.neg,#sum .kpi b.neg{color:var(--loss);-webkit-text-fill-color:var(--loss)}
@media (max-width:600px){.hp{font-size:34px}.bn{font-size:21px}.kpi,#sum .kpi{padding:2px 10px}}

/* v30: Business-Look: feste Navigation, Fussbereich, sachliche Bezeichnungen, ruhiger Rhythmus */
body{letter-spacing:-.003em}
#nv{position:sticky;top:0;z-index:30;display:flex;align-items:center;gap:2px;padding:8px 20px;margin:0;background:#000000d9;-webkit-backdrop-filter:saturate(1.2) blur(10px);backdrop-filter:saturate(1.2) blur(10px);border-bottom:1px solid #1a1a1a}
#nv a{color:#8c8c8c;text-decoration:none;font-size:12.5px;font-weight:500;padding:6px 12px;border-radius:7px;white-space:nowrap}
#nv a:hover{color:#fff;background:#111}
#nv a.on{color:#fff;background:#161616;box-shadow:inset 0 -2px 0 #8eeaf0}
#nv .nvr{margin-left:auto;font-size:12px;color:#7d7d7d;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:48%}
#sum,#rules,#det{scroll-margin-top:56px}
#ft{margin:30px 20px 0;padding:16px 0 0;border-top:1px solid #1a1a1a;color:#6f6f6f;font-size:11.5px;line-height:1.6;display:flex;gap:6px 22px;flex-wrap:wrap;justify-content:space-between;position:relative;z-index:1}
#ft b{color:#a8a8a8;font-weight:600}
.card{padding:16px 18px}
.umf,.best,.twin,details.tkd{margin-top:14px}.umf{gap:14px}
#nw .nwb{margin-top:12px}
.warn,details.warn{margin-top:10px}
th{padding:7px 8px}td{padding:7px 8px}
@media (max-width:600px){#nv{padding:6px 10px;overflow-x:auto}#nv .nvr{display:none}#nv a{padding:6px 9px}#ft{margin:24px 12px 0}}

/* v31: genau zwei Farben (Tuerkis und Gold) plus Gruen/Rot fuer Gewinn/Verlust und Long/Short */
::selection{background:#25c9d355;color:#fff}
.vb.v0,.vb.v1{border-color:#8eeaf0;color:#8eeaf0;background:#8eeaf012}
.vb.v3{border-color:#25c9d3;color:#f5f5f5;background:#25c9d312}
header::after{background:linear-gradient(90deg,#25c9d300,#25c9d3cc,#8eeaf0cc,#8eeaf000)}
.kpi,#sum .kpi{border-left-color:#25c9d3}
#nv{overflow:visible}
#nv a.on{box-shadow:inset 0 -2px 0 #8eeaf0}
#nvp{position:absolute;left:0;bottom:-1px;height:2px;width:0;background:linear-gradient(90deg,#25c9d3,#8eeaf0);transition:width .9s linear;pointer-events:none}
@media (prefers-reduced-motion:reduce){#nvp{transition:none}}

/* v32: Gold ersetzt durch Violett: genau zwei Farben (Tuerkis, Violett) plus Gruen/Rot */
:root{--gold:#8eeaf0}
::selection{background:#8eeaf055;color:#fff}
header::after{background:linear-gradient(90deg,#25c9d300,#25c9d3cc,#8eeaf0cc,#8eeaf000)}
#nvp{background:linear-gradient(90deg,#25c9d3,#8eeaf0)}
.vb.v0,.vb.v1{border-color:#8eeaf0;color:#8eeaf0;background:#8eeaf014}
h1.wm{color:#f5f5f7;-webkit-text-fill-color:#f5f5f7}

/* v33: nur noch Tuerkis (plus Gruen/Rot fuer Gewinn/Verlust, Long/Short) */
:root{--gold:#25c9d3;--vio:#25c9d3}
::selection{background:#25c9d355;color:#fff}
header::after{background:linear-gradient(90deg,#25c9d300,#25c9d3cc,#8eeaf0aa,#25c9d300)}
#nvp{background:linear-gradient(90deg,#25c9d3,#8eeaf0)}
#nv a.on{box-shadow:inset 0 -2px 0 #25c9d3}
.chip.k{color:#8eeaf0;background:#25c9d314;border:1px solid #25c9d366}
.chip.b{color:#25c9d3;background:#25c9d324;border:1px solid #25c9d3aa}
.vb.v0,.vb.v1{border-color:#25c9d3;color:#8eeaf0;background:#25c9d312}

.rkf{align-items:flex-start}.rkf label{flex:1 1 130px;min-width:110px}.rkf input{width:100%;box-sizing:border-box;font-size:15px;padding:7px 10px}.rkf input.bad{border-color:var(--loss,#ff5468)}.rkf small{display:none;color:var(--loss,#ff5468);font-size:11px;line-height:1.3}.rkt td .mut{font-size:11px}

.dayl{margin:6px 0 10px}.dayr{display:grid;grid-template-columns:78px 1fr 64px 64px;gap:8px;align-items:center;font-size:12px;padding:2px 0}.dayt{position:relative;height:10px;background:#101010;border-radius:5px;overflow:hidden}.dayt:after{content:"";position:absolute;left:50%;top:0;bottom:0;width:1px;background:#333}.dayt i{position:absolute;top:0;bottom:0;border-radius:5px}.dayt i.dp{left:50%;background:var(--win)}.dayt i.dn{right:50%;background:var(--loss)}.dayr b{text-align:right}.dayn{text-align:right;font-size:11px}
@media (max-width:760px){#nv{flex-wrap:wrap;padding:6px 10px}#nv a{padding:6px 9px}}
</style></head><body>
<script>(function(){var h=document.documentElement,s=0;try{s=sessionStorage.getItem("intro")}catch(e){}if(s||(window.matchMedia&&matchMedia("(prefers-reduced-motion:reduce)").matches))h.className+=" ni";else h.className+=" iv"})()</script>
<div id="intro"><div id="ibg"></div></div>

<header><h1 class="wm" aria-label="NecroBull">Necr<span class="o"></span>Bull</h1><div class="sub" id="meta"></div></header>
<nav id="nv" aria-label="Bereiche"><a href="#sum" class="on">Übersicht</a><a href="#rules">Strategien</a><a href="#zuf">Zufallsschutz</a><a href="#kost">Kosten</a><a href="#pha">Marktphasen</a><a href="#det">Regel-Details</a><span class="nvr" id="nvs"></span><i id="nvp" title="Zeit seit der letzten Berechnung (5 Minuten)"></i></nav>
<div class="warn">Paper-Trading: simulierte Trades auf gespeicherten Kursen. Kein echtes Geld, keine Anlageberatung. Bei vielen getesteten Regeln sieht immer eine durch Zufall gut aus.</div>
<details class="warn" id="help"><summary>Leseanleitung</summary><ul>
<li><b>Regel</b>: eine feste Handelsidee, die der Computer auf den gespeicherten Kursen durchspielt. Links wählst du eine aus, rechts siehst du ihre Trades.</li>
<li><b>Long / Short</b>: Long gewinnt, wenn der Kurs steigt (▲). Short gewinnt, wenn er fällt (▼). <b class="pos">Grün</b> = Gewinn, <b class="neg">Rot</b> = Verlust.</li>
<li><b>Stop und Ziel</b>: Der Stop ist die Verlustgrenze, das Ziel die Gewinnmarke. Was zuerst erreicht wird, beendet den Trade.</li>
<li><b>Prozent (%)</b>: Gewinn oder Verlust in Prozent deines Kapitals, wenn du bei jedem Trade 1 % davon riskierst. Ein Stop kostet etwa -1 %, ein Ziel bringt etwa +2 %, jeweils nach Gebühren (0,1 % pro Trade).</li>
<li><b>Aktualisierung</b>: alle 5 Minuten rechnet GitHub neu, die Seite lädt die Daten selbst nach.</li></ul></details>
<div id="nw"></div>
<div id="sum"></div>
<main>
<details class="card fold" id="rules" data-fk="rules" open><summary>Strategie-Übersicht</summary><div id="tot" class="kpis"></div><div class="hint">Klick auf eine Regel zeigt unten ihre Details. Klick auf eine Spaltenüberschrift sortiert. Trades = beendete Trades, laufende stehen als "offen" daneben. Abgeblendet: unter 10 Trades, das ist noch Zufall.</div>
<div class="filter">
<span class="seg" id="segD"><button data-v="0" class="on">Long + Short</button><button data-v="1">Nur Long</button><button data-v="-1">Nur Short</button></span>
</div>
<div class="tabs2"><table id="tab"><thead><tr><th data-k="name">Regel</th><th data-k="n">Trades</th><th data-k="w">Gewonnen</th><th data-k="l">Verloren</th><th data-k="quote">Treffer</th><th data-k="avg">Ø pro Trade</th><th data-k="sum">Gesamt</th></tr></thead><tbody></tbody></table><table id="tab2"><thead><tr><th data-k="name">Regel</th><th data-k="n">Trades</th><th data-k="w">Gewonnen</th><th data-k="l">Verloren</th><th data-k="quote">Treffer</th><th data-k="avg">Ø pro Trade</th><th data-k="sum">Gesamt</th></tr></thead><tbody></tbody></table></div><div class="mut" style="font-size:11px;margin-top:8px">Prozent vom Kapital, wenn du pro Trade 1 % riskierst: ein Verlust ist etwa -1 %, ein Gewinn etwa +2 %. Alle Werte nach Gebühren.</div></details>
<details class="card fold" id="kon" data-fk="kon"><summary>Konten: jeder Bot mit 1.000 $</summary><style>#konb table{width:100%;border-collapse:collapse}#konb th,#konb td{padding:5px 8px;text-align:left;border-bottom:1px solid #1f1f1f;font-size:12px;vertical-align:middle}#konb th{color:#9b9b9b;font-weight:500;white-space:nowrap}#konb .kkp{display:flex;flex-wrap:wrap;gap:14px;margin:10px 0}#konb .kkp .kpi span{display:block;color:#9b9b9b;font-size:11px}#konb .kkp .kpi b{font-size:18px}#konb .seg{margin:8px 0}#konb tr.krow:hover{background:#101a1c}</style><div id="konb"></div></details>
<details class="card fold" id="lern" data-fk="lern"><summary>Lernen aus Fehlern</summary><style>#lernb table{width:100%;border-collapse:collapse}#lernb th,#lernb td{padding:5px 8px;text-align:left;border-bottom:1px solid #1f1f1f;font-size:12px;vertical-align:top}#lernb th{color:#9b9b9b;font-weight:500}</style><div id="lernb"></div></details>
__ZUSATZ_HTML__
<div class="card" id="det"></div>
</main>
<footer id="ft"><div><b>NecroBull</b> · Paper-Trading mit simulierten Trades auf BTC-USDT · Keine Anlageberatung</div><div>Kursdaten und Funding: OKX · Berechnung alle 5 Minuten · <span id="fts"></span></div></footer>
<div id="tip"></div>
<script>
var D=__DATEN__;
var FO={};try{FO=JSON.parse(sessionStorage.getItem("fold")||"{}")}catch(e){}
function fo(k,d){var v=FO[k];if(v===undefined)v=d;return v?" open":""}
document.addEventListener("toggle",function(e){var d=e.target;if(d&&d.dataset&&d.dataset.fk){FO[d.dataset.fk]=d.open?1:0;try{sessionStorage.setItem("fold",JSON.stringify(FO))}catch(x){}}},true);
var MID=(D.kerzen[0][0]+D.kerzen[D.kerzen.length-1][0])/2;
var st={range:0,dir:0,sort:"avg",asc:false,sel:null,hl:null};
var $=function(s){return document.querySelector(s)};
function fmt(t){return new Date(t*1000).toLocaleString("de-DE",{timeZone:"Europe/Berlin",day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"})}
function num(v,d){return v==null?"-":(v>0?"+":"")+v.toFixed(d==null?2:d)}
function cls(v){return v>0?"pos":v<0?"neg":"mut"}
function sub(r){var t=r.trades.filter(function(x){return !st.dir||x[1]==st.dir});return t}
function stats(t){var z=t.filter(function(x){return x[2]!=2}).sort(function(a,b){return a[0]-b[0]});var w=z.filter(function(x){return x[2]==1}).length;var sum=0,cur=0,pk=0,dd=0,sw=0,sl=0,mw=0,ml=0,dur=0,best=null,worst=null,gw=0,gl=0,h1n=0,h1s=0,h2n=0,h2s=0;
 var lg=z.filter(function(x){return x[1]==1}),sh=z.filter(function(x){return x[1]==-1});
 z.forEach(function(x){if(x[4]>0)gw+=x[4];else gl-=x[4];if(x[0]<MID){h1n++;h1s+=x[4]}else{h2n++;h2s+=x[4]}sum+=x[4];cur+=x[4];pk=Math.max(pk,cur);dd=Math.min(dd,cur-pk);dur+=x[3];if(best==null||x[4]>best)best=x[4];if(worst==null||x[4]<worst)worst=x[4];
  if(x[2]==1){sw++;sl=0}else{sl++;sw=0}mw=Math.max(mw,sw);ml=Math.max(ml,sl)});
 var wn=function(a){return a.filter(function(x){return x[2]==1}).length};
 return {all:t.length,n:z.length,w:w,l:z.length-w,o:t.length-z.length,quote:z.length?100*w/z.length:null,avg:z.length?sum/z.length:null,sum:z.length?sum:null,dd:dd,best:best,worst:worst,dur:z.length?dur/z.length:null,mw:mw,ml:ml,
  lg:lg.length,lgw:wn(lg),sh:sh.length,shw:wn(sh),opn:t.length-z.length,gw:gw,gl:gl,h1n:h1n,h1a:h1n?h1s/h1n:null,h2n:h2n,h2a:h2n?h2s/h2n:null,lga:lg.length?lg.reduce(function(a,x){return a+x[4]},0)/lg.length:null,sha:sh.length?sh.reduce(function(a,x){return a+x[4]},0)/sh.length:null}}
function rows(){var out=D.regeln.map(function(r){var t=sub(r);return {name:r.name,r:r,t:t,s:stats(t)}});
 out.forEach(function(o){o.n=o.s.n;o.quote=o.s.quote;o.avg=o.s.avg;o.sum=o.s.sum;o.w=o.s.w;o.l=o.s.l});
 out.sort(function(a,b){if(st.sort!="name"&&st.sort!="n"){var ga=a.s.n>=10?1:0,gb=b.s.n>=10?1:0;if(ga!=gb)return gb-ga}var x=a[st.sort],y=b[st.sort];if(x==null)x=-1e9;if(y==null)y=-1e9;if(st.sort=="name")return st.asc?x.localeCompare(y):y.localeCompare(x);return st.asc?x-y:y-x});return out}
function lvl(n){return n>=100?3:n>=30?2:n>=10?1:0}
function dot(n){var l=lvl(n);return '<span class="dot l'+l+'" title="Aussagekraft: '+["zu wenig (unter 10 Trades)","gering (10 bis 29 Trades)","mittel (30 bis 99 Trades)","gut (ab 100 Trades)"][l]+'"></span>'}
function rowH(x,i,mxs){var sm=x.s.sum;return '<tr class="rule'+(st.sel==x.name?" on":"")+(x.s.n<10?" dim":"")+'" data-i="'+i+'"><td>'+dot(x.s.n)+x.name+(x.s.opn?'<span class="badge">'+x.s.opn+' offen</span>':"")+'</td><td>'+x.s.n+'</td><td class="pos">'+x.s.w+'</td><td class="neg">'+x.s.l+'</td><td>'+(x.s.quote==null?"-":x.s.quote.toFixed(0)+" %")+'</td><td class="'+cls(x.s.avg)+'">'+(x.s.avg==null?"-":num(x.s.avg)+" %")+'</td><td class="sumc '+cls(sm)+'">'+(sm==null?"":'<span class="bar" style="width:'+Math.round(Math.abs(sm)/mxs*95)+'%;background:'+(sm>0?"var(--win)":"var(--loss)")+'"></span>')+'<i>'+(sm==null?"-":num(sm,1)+" %")+'</i></td></tr>'}
function renderTab(){var o=rows(),mxs=Math.max.apply(null,[1].concat(o.map(function(x){return Math.abs(x.s.sum||0)})));
 var two=innerWidth>=1250&&o.length>12,half=two?Math.ceil(o.length/2):o.length,h1="",h2="";window._two=innerWidth>=1250;
 o.forEach(function(x,i){var r=rowH(x,i,mxs);if(i<half)h1+=r;else h2+=r});
 $("#tab tbody").innerHTML=h1;$("#tab2 tbody").innerHTML=h2;$("#tab2").style.display=two?"":"none";$(".tabs2").style.gridTemplateColumns=two?"minmax(0,1fr) minmax(0,1fr)":"minmax(0,1fr)";window._rows=o;
 var W=0,Lo=0,Op=0,k=function(b,t,c){return '<div class="kpi"><b'+(c?' class="'+c+'"':"")+'>'+b+'</b><span>'+t+'</span></div>'};o.forEach(function(x){W+=x.s.w;Lo+=x.s.l;Op+=x.s.opn});
 $("#tot").innerHTML=k(o.length,"Regeln")+k(W+Lo+Op,"Trades insgesamt")+k(W,"gewonnen","pos")+k(Lo,"verloren","neg")+k(W+Lo?(100*W/(W+Lo)).toFixed(0)+" %":"-","Trefferquote")+k(Op,"laufen noch");
 Array.prototype.forEach.call(document.querySelectorAll("th[data-k]"),function(th){if(!th.dataset.l)th.dataset.l=th.textContent;th.innerHTML=th.dataset.l+(th.dataset.k==st.sort?' <span class="ar">'+(st.asc?"▲":"▼")+'</span>':"")});
 Array.prototype.forEach.call(document.querySelectorAll("tr.rule"),function(tr){tr.onclick=function(){st.sel=window._rows[+tr.dataset.i].name;st.hl=null;renderTab();renderDet();$("#det").scrollIntoView({behavior:"smooth",block:"start"})}})}
function heroHTML(px,chg,nl,ns,us){var C=D.kerzen,n=Math.min(C.length,96),cs=C.slice(C.length-n),w=900,h=172,pt=16,pb=14,mn=1e12,mx=0;
 cs.forEach(function(c){mn=Math.min(mn,c[4]);mx=Math.max(mx,c[4])});var pad=(mx-mn)*.12||1;mn-=pad;mx+=pad;
 var X=function(i){return i/(n-1||1)*w},Y=function(v){return pt+(mx-v)/(mx-mn)*(h-pt-pb)};
 var d=cs.map(function(c,i){return(i?"L":"M")+X(i).toFixed(1)+" "+Y(c[4]).toFixed(1)}).join(""),ly=Y(cs[n-1][4]),tot=nl+ns,pl=tot?nl/tot*100:50;
 return '<div class="hero"><div><div class="hk">BTC-USDT, Kurs jetzt</div><div class="hp">'+Math.round(px).toLocaleString("de-DE")+'</div><div class="hc '+cls(chg)+'">'+(chg==null?"":(chg>=0?"▲ ":"▼ ")+num(chg,1)+" % in 24 Std")+'</div>'+
  (tot?'<div class="hm"><div class="hmb"><i style="width:'+pl+'%"></i></div><div class="hml"><span class="dir-l">'+nl+' Long</span><span class="dir-s">'+ns+' Short</span></div><div class="hmt">So stehen die offenen Trades aller Regeln. Zwischenstand zusammen <b class="'+cls(us)+'">'+num(us,1)+' %</b></div></div>':'<div class="hmt" style="margin-top:18px">Gerade ist kein Trade offen.</div>')+
  '</div><div class="hr"><svg viewBox="0 0 '+w+' '+h+'" preserveAspectRatio="none"><defs><linearGradient id="hg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#25c9d3" stop-opacity=".38"/><stop offset="1" stop-color="#25c9d3" stop-opacity="0"/></linearGradient><linearGradient id="hl" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#25c9d3"/><stop offset=".55" stop-color="#25c9d3"/><stop offset="1" stop-color="#25c9d3"/></linearGradient></defs><path d="'+d+'L'+w+' '+h+'L0 '+h+'Z" fill="url(#hg)"/><path d="'+d+'" fill="none" stroke="url(#hl)" stroke-width="2.4" vector-effect="non-scaling-stroke" stroke-linejoin="round"/></svg><span class="pulse" style="top:'+(ly/h*100)+'%"></span><div class="hax"><span>vor 24 Std</span><span>jetzt</span></div></div></div>'}






function openRule(n){st.dir=0;Array.prototype.forEach.call(document.querySelectorAll("#segD button"),function(b){b.classList.toggle("on",+b.dataset.v==0)});st.sel=n;st.hl=null;renderTab();renderDet();$("#det").scrollIntoView({behavior:"smooth",block:"start"})}
function twinBox(){return '<details class="card fold tkd" id="tkd" data-fk="tkd"'+fo("tkd",0)+'><summary>Letzte Ereignisse (Live-Ticker)</summary><div class="hint">Letzte Einstiege und Ausstiege aller Regeln. Klick öffnet die Regel.</div>'+tickerBox()+'</details>'}
function stab(s){return s.h1n>=5&&s.h2n>=5?(s.h1a>0&&s.h2a>0?"ja":"nein"):"offen"}
function stabTd(s){var v=stab(s);return '<td class="'+(v=="ja"?"pos":v=="nein"?"neg":"mut")+'" title="1. Hälfte Ø '+num(s.h1a)+' % ('+s.h1n+' Trades), 2. Hälfte Ø '+num(s.h2a)+' % ('+s.h2n+' Trades)">'+(v=="ja"?"✓":v=="nein"?"✗":"–")+'</td>'}
var ALL=(function(){var s=0,n=0;D.regeln.forEach(function(r){r.trades.forEach(function(x){if(x[2]!=2&&x[4]!=null){s+=x[4];n++}})});return {n:n,avg:n?s/n:null}})();
var DQ=(function(){var C=D.kerzen,gaps=0,miss=0;for(var i=1;i<C.length;i++){var d=C[i][0]-C[i-1][0];if(d>910){gaps++;miss+=Math.round(d/900)-1}}var lastEnd=C[C.length-1][0]+900,ref=D.ts||Date.now()/1000;return {gaps:gaps,miss:miss,n:C.length,age:Math.round((ref-lastEnd)/60),last:C[C.length-1][0]}})();
function lsGet(k,d){try{var v=localStorage.getItem("dash_"+k);return v==null||v===""?d:+v}catch(e){return d}}
function lsSet(k,v){try{localStorage.setItem("dash_"+k,String(v))}catch(e){}}
function dayBox(t,s){var M={},ks=[];t.forEach(function(x){if(x[2]==2||x[4]==null)return;var d=new Date((x[0]+x[3]*60)*1000),k=d.getFullYear()*10000+(d.getMonth()+1)*100+d.getDate();if(!M[k]){M[k]={k:k,d:d,sum:0,n:0};ks.push(k)}M[k].sum+=x[4];M[k].n++});
 if(!ks.length)return '<div class="hint">Noch keine abgeschlossenen Trades für diese Strategie.</div>';
 ks.sort(function(a,b){return a-b});var D_=ks.map(function(k){return M[k]}),pos=D_.filter(function(x){return x.sum>0}).length,best=D_[0],worst=D_[0];D_.forEach(function(x){if(x.sum>best.sum)best=x;if(x.sum<worst.sum)worst=x});
 var run=0,mw=0,ml=0;t.slice().sort(function(a,b){return (a[0]+a[3]*60)-(b[0]+b[3]*60)}).forEach(function(x){if(x[2]==2||x[4]==null)return;if(x[4]>0){run=run>0?run+1:1;if(run>mw)mw=run}else{run=run<0?run-1:-1;if(-run>ml)ml=-run}});
 var cur=run>0?run+(run==1?" Gewinn":" Gewinne")+" in Folge":run<0?(-run)+(run==-1?" Verlust":" Verluste")+" in Folge":"-";
 var lb=function(x){return x.d.toLocaleDateString("de-DE",{weekday:"short",day:"2-digit",month:"2-digit"})},sh=D_.slice(-14),mx=Math.max.apply(null,sh.map(function(x){return Math.abs(x.sum)}))||1;
 var h='<div class="dayl">'+sh.map(function(x){var w=Math.max(2,Math.abs(x.sum)/mx*50);return '<div class="dayr"><span class="dayd">'+lb(x)+'</span><span class="dayt"><i class="'+(x.sum>=0?"dp":"dn")+'" style="width:'+w.toFixed(1)+'%"></i></span><b class="'+cls(x.sum)+'">'+num(x.sum,1)+' %</b><span class="mut dayn">'+x.n+(x.n==1?" Trade":" Trades")+'</span></div>'}).join("")+'</div>';
 h+='<table class="rkt"><tbody><tr><td>Tage im Plus</td><td><b>'+pos+' von '+D_.length+'</b></td></tr><tr><td>Bester Tag</td><td class="pos"><b>'+num(best.sum,1)+' %</b> <span class="mut">('+lb(best)+')</span></td></tr><tr><td>Schlechtester Tag</td><td class="'+cls(worst.sum)+'"><b>'+num(worst.sum,1)+' %</b> <span class="mut">('+lb(worst)+')</span></td></tr><tr><td>Längste Gewinnserie</td><td><b>'+mw+' Trades</b></td></tr><tr><td>Längste Verlustserie</td><td><b>'+ml+' Trades</b></td></tr><tr><td>Aktuell</td><td><b>'+cur+'</b></td></tr></tbody></table><div class="hint" style="margin:6px 0 0">Gewinn und Verlust in % vom Kapital (1 % Risiko pro Trade), gezählt nach dem Tag des Ausstiegs. Gezeigt werden die letzten 14 Tage mit Trades. Paper-Trading, keine Anlageberatung.</div>';return h}
function fr(){var f=D.funding;if(!f||f.rate==null)return null;var h=(f.hist||[]).slice().sort(function(a,b){return a[0]-b[0]}),ih=f.ih||8,avg=function(n){var z=h.slice(-n);return z.length?z.reduce(function(a,x){return a+x[1]},0)/z.length:null};return {r:f.rate,ih:ih,next:f.next,h:h,a7:avg(Math.round(7*24/ih)),a30:avg(Math.round(30*24/ih))}}
function pct4(v){return v==null?"-":(v>0?"+":"")+(v*100).toFixed(4).replace(".",",")+" %"}
function cdTxt(s){if(s<=-3600)return "vorbei";if(s<=0)return "läuft gerade";var d=Math.floor(s/86400),h=Math.floor(s%86400/3600),m=Math.floor(s%3600/60);return "in "+(d?d+" Tg "+h+" Std":h?h+" Std "+m+" Min":m+" Min")}
function wd(t){return new Date(t*1000).toLocaleString("de-DE",{timeZone:"Europe/Berlin",weekday:"short",day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"})}
function umfeldBox(){var f=fr(),now=Date.now()/1000,ev=(D.termine||[]).filter(function(e){return e[0]>now-3600}).slice(0,5),L1;
 if(!f)L1='<details class="card fold umc" data-fk="fund"'+fo("fund",1)+'><summary>Funding</summary><div class="mut">Funding gerade nicht abrufbar. Beim nächsten Update wird es erneut versucht.</div></details>';
 else{var day=f.r*24/f.ih,yr=day*365*100,sp="";
  if(f.h.length>=2){var z=f.h.slice(-90),mn=Math.min(0,Math.min.apply(null,z.map(function(x){return x[1]}))),mx=Math.max(0,Math.max.apply(null,z.map(function(x){return x[1]}))),rg=(mx-mn)||1e-9,X=function(i){return i/(z.length-1)*300},Y=function(v){return 6+(mx-v)/rg*44};
   sp='<svg class="fsp" viewBox="0 0 300 56" preserveAspectRatio="none"><line x1="0" x2="300" y1="'+Y(0)+'" y2="'+Y(0)+'" stroke="#25c9d3" stroke-opacity=".35" stroke-dasharray="3 4"/><path d="M'+z.map(function(x,i){return X(i).toFixed(1)+" "+Y(x[1]).toFixed(1)}).join("L")+'" fill="none" stroke="#25c9d3" stroke-width="1.8" vector-effect="non-scaling-stroke"/></svg><div class="hax"><span>vor 30 Tagen</span><span>jetzt</span></div>'}
  var nt=new Date(f.next*1000).toLocaleTimeString("de-DE",{timeZone:"Europe/Berlin",hour:"2-digit",minute:"2-digit"});
  L1='<details class="card fold umc" data-fk="fund"'+fo("fund",1)+'><summary>Funding (BTC-USDT Perpetual)</summary><div class="fbig '+cls(f.r)+'">'+pct4(f.r)+'<small> je '+f.ih+' Std</small></div><div class="fsub">ungefähr '+pct4(day)+' pro Tag, '+(yr>0?"+":"")+yr.toFixed(0)+' % pro Jahr (reiner Rechenwert)</div>'+sp+
   '<ul class="fl"><li>Ø 7 Tage <b>'+pct4(f.a7)+'</b></li><li>Ø 30 Tage <b>'+pct4(f.a30)+'</b></li><li>Nächste Abrechnung <b><span class="cd" data-t="'+f.next+'">'+cdTxt(f.next-now)+'</span></b> ('+nt+' Uhr)</li></ul>'+
   '<div class="hint">'+(f.r>=0?'<span class="dir-l">Long</span> zahlt an <span class="dir-s">Short</span>.':'<span class="dir-s">Short</span> zahlt an <span class="dir-l">Long</span>.')+' Bei Hebel-Trades kostet oder bringt das Geld. Der Umrechner bei den Details rechnet es ein.</div></details>'}
 var R1='<details class="card fold umc" data-fk="term"'+fo("term",1)+'><summary>Kommende US-Termine</summary>'+(ev.length?'<table class="trm"><tbody>'+ev.map(function(e){var cpi=e[1]=="cpi",s=e[0]-now;return '<tr'+(s<86400&&s>-3600?' class="soon"':'')+'><td><span class="chip '+(cpi?"k":"b")+'" style="margin:0">'+(cpi?"US-Inflation":"Zinsentscheid")+'</span></td><td>'+wd(e[0])+'</td><td class="cdc"><span class="cd" data-t="'+e[0]+'">'+cdTxt(s)+'</span></td></tr>'}).join("")+'</tbody></table>':'<div class="mut">Keine Termine hinterlegt.</div>')+'<div class="hint">Deutsche Zeit. Kurz vor und nach diesen Minuten springt der Kurs oft stark. Termine können sich ändern. Im Chart erscheinen sie als gestrichelte Linie.</div></details>';
 return '<div class="umf">'+L1+R1+'</div>'}
function bestBox(){var js=[];D.regeln.forEach(function(r){var s=stats(r.trades);if(s.n>=10&&s.avg!=null)js.push({n:r.name,s:s})});
 js.sort(function(a,b){return b.s.avg-a.s.avg||b.s.n-a.s.n});
 if(!js.length)return '<details class="card fold best" data-fk="best"'+fo("best",1)+'><summary>Beste Strategie aktuell</summary><div class="mut">Noch keine Regel mit mindestens 10 beendeten Trades.</div></details>';
 var b=js[0],s=b.s,bn=null,ch=null;try{bn=JSON.parse(sessionStorage.getItem("best")||"null")}catch(e){}
 if(bn&&bn.ts==D.ts)ch=bn.prev||null;else if(bn&&bn.name!==b.n)ch=bn.name;
 try{sessionStorage.setItem("best",JSON.stringify({name:b.n,ts:D.ts,prev:ch}))}catch(e){}
 var k=function(v,t,c){return '<div class="kpi"><b'+(c?' class="'+c+'"':"")+'>'+v+'</b><span>'+t+'</span></div>'};
 var nx=js.slice(1,3).map(function(o,i){return (i+2)+'. <b>'+o.n+'</b> ('+num(o.s.avg)+' %)'}).join(", ");
 return '<details class="card fold best" data-fk="best"'+fo("best",1)+'><summary>Beste Strategie aktuell</summary><div class="bn" data-n="'+encodeURIComponent(b.n)+'" title="Klick öffnet die Details">'+b.n+'</div>'+(ch?'<div class="bnew">Neu an der Spitze. Vorher: '+ch+'</div>':'')+
  '<div class="kpis">'+k(num(s.avg)+" %","Ø pro Trade",cls(s.avg))+k(num(s.sum,1)+" %","Gesamt",cls(s.sum))+k(s.n,"Trades beendet")+k(s.w,"gewonnen","pos")+k(s.l,"verloren","neg")+k(s.quote.toFixed(0)+" %","Treffer")+'</div>'+
  '<div class="hint">Beste Regel nach Ø Gewinn pro Trade (in %), gezählt ab 10 beendeten Trades. Wird mit jedem Update neu bestimmt (alle 5 Minuten). Stand '+D.stand+'.'+(nx?' Dahinter: '+nx+'.':'')+'</div></details>'}
function tickerBox(){var ev=[],now=(D.ts||Date.now()/1000)+60;D.regeln.forEach(function(r){r.trades.forEach(function(x){ev.push({t:x[0],k:"in",r:r.name,x:x});if(x[2]!=2)ev.push({t:x[0]+x[3]*60,k:x[2]==1?"win":"loss",r:r.name,x:x})})});
 ev=ev.filter(function(e){return e.t<=now}).sort(function(a,b){return b.t-a.t}).slice(0,8);
 var h='<div class="tl" style="max-height:none"><table id="tick"><thead><tr><th>Zeit</th><th>Regel</th><th>Richtung</th><th>Ereignis</th></tr></thead><tbody>';
 ev.forEach(function(e){var x=e.x;h+='<tr class="tr" data-n="'+encodeURIComponent(e.r)+'"><td>'+fmt(e.t)+'</td><td>'+e.r+'</td><td class="'+(x[1]==1?"dir-l":"dir-s")+'">'+(x[1]==1?"Long":"Short")+'</td><td>'+(e.k=="in"?'Einstieg bei '+x[5]:e.k=="win"?'<span class="pos">Ziel erreicht '+num(x[4])+' %</span>':'<span class="neg">Stop '+num(x[4])+' %</span>')+'</td></tr>'});
 return h+'</tbody></table></div>'}
function keyOf(r,x){return r+"|"+x[0]+"|"+x[1]}
function snapNow(){var cl={},op={};D.regeln.forEach(function(r){r.trades.forEach(function(x){if(x[2]==2)op[keyOf(r.name,x)]=1;else cl[keyOf(r.name,x)]=x[4]+"|"+x[2]})});return {ts:D.ts||0,cl:cl,op:op}}
function newSince(){var nw=$("#nw");if(!nw)return;var snap=snapNow(),prev=null,msg=null;try{prev=JSON.parse(sessionStorage.getItem("snap")||"null");msg=JSON.parse(sessionStorage.getItem("nwmsg")||"null")}catch(e){}
 if(prev&&prev.ts==snap.ts&&msg&&msg.ts==snap.ts){nw.innerHTML=msg.h;wireNw();return}
 if(prev&&prev.ts&&prev.ts!=snap.ts){var no=0,nc=0,wn=0,sm=0,k;for(k in snap.op)if(!prev.op[k]&&!prev.cl[k])no++;for(k in snap.cl)if(prev.cl[k]===undefined){nc++;var p=snap.cl[k].split("|");sm+=parseFloat(p[0]);if(p[1]=="1")wn++}
  if(no||nc){var h='<div class="nwb"><div><b>Neu seit dem letzten Update (vor '+Math.max(1,Math.round((snap.ts-prev.ts)/60))+' Min):</b> '+(no?no+" neue Einstiege. ":"")+(nc?nc+' Trades beendet ('+wn+' Ziel, '+(nc-wn)+' Stop, zusammen <b class="'+cls(sm)+'">'+num(sm,1)+' %</b>).':"")+'</div><button id="nwx" class="ghost">OK</button></div>';nw.innerHTML=h;try{sessionStorage.setItem("nwmsg",JSON.stringify({ts:snap.ts,h:h}))}catch(e){}wireNw()}}
 try{sessionStorage.setItem("snap",JSON.stringify(snap))}catch(e){}}
function wireNw(){var b=$("#nwx");if(b)b.onclick=function(){$("#nw").innerHTML="";try{sessionStorage.removeItem("nwmsg")}catch(e){}}}
function renderSum(){var tot=0,opn=0,ok30=0,best=null;D.regeln.forEach(function(r){var s=stats(r.trades);tot+=s.n;opn+=s.opn;if(s.n>=30)ok30++;if(s.n>=10&&s.avg!=null&&(best==null||s.avg>best.a))best={n:r.name,a:s.avg,c:s.n}});
 var C=D.kerzen,last=C[C.length-1],px=last[4],t24=null;for(var i=C.length-1;i>=0;i--){if(C[i][0]<=last[0]-86400){t24=C[i][4];break}}var chg=t24?(px/t24-1)*100:null;
 var ot=[],nl=0,ns=0,us=0;D.regeln.forEach(function(r){r.trades.forEach(function(x){if(x[2]==2){var rk=x[6]?Math.abs(x[5]-x[6]):null,u=rk?x[1]*(px-x[5])/rk:null;ot.push({r:r.name,x:x,u:u});if(x[1]==1)nl++;else ns++;if(u!=null)us+=u}})});
 ot.sort(function(a,b){return b.x[0]-a.x[0]});
 var k=function(b,t,c){return '<div class="kpi"><b'+(c?' class="'+c+'"':"")+'>'+b+'</b><span>'+t+'</span></div>'};
 var h=heroHTML(px,chg,nl,ns,us);
  h+=bestBox()+umfeldBox()+twinBox();
 $("#sum").innerHTML=h;window._ot=ot;
 Array.prototype.forEach.call(document.querySelectorAll("#cand tr.tr, .cl button, #tick tr.tr, .bn"),function(el){el.onclick=function(){openRule(decodeURIComponent(el.dataset.n))}})}
var W=760;
function sx(t,a,b,l,r){return l+(t-a)/(b-a||1)*(r-l)}
function eqChart(t){var z=t.filter(function(x){return x[2]!=2}).sort(function(a,b){return a[0]-b[0]});if(z.length<2)return '<div class="mut">Zu wenige abgeschlossene Trades für eine Kurve.</div>';
 var c=0,pts=[[z[0][0],0]];z.forEach(function(x){c+=x[4];pts.push([x[0],c])});window._eq=pts;
 var H=190,L=44,R=10,T=10,B=22,a=pts[0][0],b=pts[pts.length-1][0],mn=Math.min.apply(null,pts.map(function(p){return p[1]}).concat([0])),mx=Math.max.apply(null,pts.map(function(p){return p[1]}).concat([0]));
 if(mx==mn){mx+=1;mn-=1}var y=function(v){return T+(mx-v)/(mx-mn)*(H-T-B)};
 var g="";for(var i=0;i<=4;i++){var v=mn+(mx-mn)*i/4;g+='<line x1="'+L+'" x2="'+(W-R)+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="var(--grid)"/><text x="'+(L-6)+'" y="'+(y(v)+3)+'" text-anchor="end">'+v.toFixed(1)+' %</text>'}
 g+='<line x1="'+L+'" x2="'+(W-R)+'" y1="'+y(0)+'" y2="'+y(0)+'" stroke="var(--tx2)" stroke-dasharray="3 3"/>';
 var d=pts.map(function(p,i){return(i?"L":"M")+sx(p[0],a,b,L,W-R).toFixed(1)+" "+y(p[1]).toFixed(1)}).join("");
 g+='<path d="'+d+'" fill="none" stroke="#f5f5f7" stroke-width="2.2"/>';
 g+='<text x="'+L+'" y="'+(H-6)+'">'+fmt(a)+'</text><text x="'+(W-R)+'" y="'+(H-6)+'" text-anchor="end">'+fmt(b)+'</text>';
 return '<svg id="eq" viewBox="0 0 '+W+' '+H+'" data-l="'+L+'" data-r="'+R+'" data-a="'+a+'" data-b="'+b+'">'+g+'<line id="cx" y1="'+T+'" y2="'+(H-B)+'" stroke="var(--tx2)" display="none"/><rect x="'+L+'" y="0" width="'+(W-L-R)+'" height="'+H+'" fill="transparent" id="eqhit"/></svg>'}
function candleChart(t,hrs){var C=D.kerzen,end=C[C.length-1][0]+900,from=hrs?end-hrs*3600:C[0][0];var cs=C.filter(function(c){return c[0]>=from});if(!cs.length)return"";
 var nvis=t.filter(function(x){return x[0]>=from&&x[2]!=2}).length,lab=nvis<=14;window._nvis=nvis;var H=380,L=56,R=10,T=10,B=24,a=cs[0][0],b=end,mn=1e12,mx=0;cs.forEach(function(c){mn=Math.min(mn,c[3]);mx=Math.max(mx,c[2])});var pad=(mx-mn)*0.04||1;mn-=pad;mx+=pad;
 var y=function(v){return T+(mx-v)/(mx-mn)*(H-T-B)},g="";
 for(var i=0;i<=5;i++){var v=mn+(mx-mn)*i/5;g+='<line x1="'+L+'" x2="'+(W-R)+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="var(--grid)"/><text x="'+(L-6)+'" y="'+(y(v)+3)+'" text-anchor="end">'+Math.round(v)+'</text>'}
 for(var i=0;i<=5;i++){var tt=a+(b-a)*i/5;g+='<text x="'+sx(tt,a,b,L,W-R)+'" y="'+(H-6)+'" text-anchor="'+(i==0?"start":i==5?"end":"middle")+'">'+fmt(tt)+'</text>'}
 window._ev=0;(D.termine||[]).forEach(function(e){if(e[0]>=a&&e[0]<=b){window._ev++;var ex=sx(e[0],a,b,L,W-R),c=e[1]=="cpi"?"#8eeaf0":"#25c9d3";g+='<line x1="'+ex+'" x2="'+ex+'" y1="'+T+'" y2="'+(H-B)+'" stroke="'+c+'" stroke-dasharray="5 4" stroke-opacity=".85" style="pointer-events:none"/><text x="'+(ex+4)+'" y="'+(T+11)+'" style="fill:'+c+';font-size:10px;font-weight:700;pointer-events:none">'+(e[1]=="cpi"?"US-Inflation":"Zinsentscheid")+'</text>'}});
 var cw=Math.max(1,(W-L-R)/cs.length*0.7);
 cs.forEach(function(c){var x=sx(c[0]+450,a,b,L,W-R),up=c[4]>=c[1],col=up?"var(--win)":"var(--loss)",top=y(Math.max(c[1],c[4])),bh=Math.max(1,Math.abs(y(c[1])-y(c[4])));
  g+='<line x1="'+x+'" x2="'+x+'" y1="'+y(c[2])+'" y2="'+y(c[3])+'" stroke="'+col+'"/><rect x="'+(x-cw/2)+'" y="'+top+'" width="'+cw+'" height="'+bh+'" fill="'+col+'"/>'});
 g+='<rect id="chit" x="'+L+'" y="'+T+'" width="'+(W-L-R)+'" height="'+(H-T-B)+'" fill="transparent"/>';
 t.forEach(function(x,i){if(x[0]<from)return;var cx=sx(x[0],a,b,L,W-R),cy=y(x[5]);
  if(x[2]!=2){var ex=Math.min(sx(x[0]+x[3]*60,a,b,L,W-R),W-R),ep=x[2]==1?x[7]:x[6];if(ep!=null){var ey=y(ep);
   g+='<line x1="'+cx+'" y1="'+cy+'" x2="'+ex+'" y2="'+ey+'" stroke="#f5f5f7" stroke-width="1.6" marker-end="url(#ahg)" style="pointer-events:none"/>';
   g+='<circle class="mk" data-i="'+i+'" cx="'+ex+'" cy="'+ey+'" r="3.8" fill="#f5f5f7" stroke="#0d1e20" stroke-width="1.5" style="cursor:pointer"/>';
   if(lab)g+='<text x="'+ex+'" y="'+(ey+(ey>cy?15:-8))+'" text-anchor="middle" style="fill:'+(x[2]==1?"var(--win)":"var(--loss)")+';font-size:10px;font-weight:700;paint-order:stroke;stroke:#0d1e20;stroke-width:3px;pointer-events:none">'+(x[2]==1?"Ziel":"Stop")+'</text>'}}
  var ay=cy+(x[1]==1?8:-8);
  var pt=[[0,-12],[10,0],[4,0],[4,12],[-4,12],[-4,0],[-10,0]].map(function(q){return (cx+q[0]*0.65)+","+(ay+(x[1]==1?q[1]:-q[1])*0.65)}).join(" ");
  g+='<polygon class="mk" data-i="'+i+'" points="'+pt+'" fill="#25c9d3" stroke="#f5f5f7" stroke-width="1.2" style="cursor:pointer"/>'});
 if(st.hl!=null&&t[st.hl]&&t[st.hl][0]>=from){var hx=t[st.hl];g+='<circle cx="'+sx(hx[0],a,b,L,W-R)+'" cy="'+y(hx[5])+'" r="15" fill="none" stroke="#f5f5f7" stroke-width="2.5" style="pointer-events:none"/>'}
 return '<svg id="pr" viewBox="0 0 '+W+' '+H+'" data-l="'+L+'" data-r="'+R+'" data-a="'+a+'" data-b="'+b+'" data-from="'+from+'"><defs><marker id="ahg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" fill="#f5f5f7"/></marker></defs>'+g+'</svg>'}
function tip(e,h){var t=$("#tip");if(!h){t.style.display="none";return}t.innerHTML=h;t.style.display="block";t.style.left=Math.min(e.clientX+14,innerWidth-270)+"px";t.style.top=(e.clientY+14)+"px"}
function dur(m){return m==null?"-":m>=60?(m/60).toFixed(1)+" Std":Math.round(m)+" Min"}
function pctOf(x){if(x[4]==null||!x[6])return null;return x[4]*Math.abs(x[5]-x[6])/x[5]*100}
function verdict(n){return n<10?"Nur "+n+" abgeschlossene Trades: das ist noch reiner Zufall.":n<30?"Erst "+n+" Trades: noch kaum aussagekräftig. Ab 30, besser ab 100 Trades zählt das Ergebnis.":n<100?n+" Trades: mittlere Aussagekraft. Ab 100 wird es belastbarer.":n+" Trades: brauchbare Datenmenge, trotzdem keine Garantie für die Zukunft."}
function renderDet(){var el=$("#det");var o=(window._rows||[]).filter(function(x){return x.name==st.sel})[0];
 if(!o){el.innerHTML='<h2>Details</h2><div class="mut">Oben in der Strategie-Übersicht eine Regel anklicken.</div>';var nv0=$("#nvs");if(nv0)nv0.textContent="";return}
 var nvs=$("#nvs");if(nvs)nvs.textContent="Gewählt: "+o.name;
 var s=o.s,t=o.t.slice().sort(function(a,b){return a[0]-b[0]});window._t=t;var lv=lvl(s.n),sp=0;t.forEach(function(x){var p=pctOf(x);if(x[2]!=2&&p!=null)sp+=p});
 var h='<div class="dh"><h2 class="big">'+o.name+'</h2><div class="vb v'+lv+'"><span class="dot l'+lv+'"></span>'+verdict(s.n)+'</div></div>';
 h+='<div class="kpis"><div class="kpi"><b>'+s.all+'</b><span>Trades'+(s.o?' ('+s.o+' laufen noch)':'')+'</span></div><div class="kpi"><b class="pos">'+s.w+'</b><span>gewonnen (Ziel)</span></div><div class="kpi"><b class="neg">'+s.l+'</b><span>verloren (Stop)</span></div><div class="kpi"><b>'+(s.quote==null?"-":s.quote.toFixed(0)+" %")+'</b><span>Trefferquote</span></div><div class="kpi"><b class="'+cls(s.sum)+'">'+(s.sum==null?"-":num(s.sum,1)+" %")+'</b><span>Gewinn gesamt</span></div></div>';
 var zs="";
 if(s.n){var pf=s.gl>0?s.gw/s.gl:null,k2=function(b,tx,c){return '<div class="kpi"><b'+(c?' class="'+c+'"':"")+'>'+b+'</b><span>'+tx+'</span></div>'};
  zs+='<div class="zv">'+'<b>Stabilität:</b> 1. Hälfte des Zeitraums Ø '+num(s.h1a)+' % ('+s.h1n+' Trades), 2. Hälfte Ø '+num(s.h2a)+' % ('+s.h2n+' Trades). '+(stab(s)=="ja"?"In beiden Hälften im Plus, das spricht für die Regel.":stab(s)=="nein"?"Nicht in beiden Hälften im Plus: eher Zufall oder nur zeitweise gut.":"Pro Hälfte noch unter 5 Trades.")+'</div>'}
 var evs=(D.termine||[]).map(function(e){return e[0]}),nowS=Date.now()/1000,te=t.filter(function(x){var end=x[2]==2?nowS:x[0]+x[3]*60;return evs.some(function(e){return x[0]<=e+3600&&end>=e})}),tc=te.filter(function(x){return x[2]!=2}),ts_=tc.reduce(function(a,x){return a+x[4]},0);
 if(te.length)zs+='<div class="zv"><b>US-Termine:</b> '+te.length+' Trades waren bei einem US-Termin (Inflation oder Zinsentscheid) offen oder starteten bis 60 Min danach. Summe dieser Trades <b class="'+cls(ts_)+'">'+num(ts_,1)+' %</b>'+(s.sum==null?'':', ohne sie <b class="'+cls(s.sum-ts_)+'">'+num(s.sum-ts_,1)+' %</b>')+'.</div>';
 if(zs)h+='<details class="fold sec" data-fk="zv"'+fo("zv",1)+'><summary>Stabilität und US-Termine</summary>'+zs+'</details>';
 h+='<div class="dcols"><div class="dl"><details class="fold sec" data-fk="chart"'+fo("chart",1)+'><summary>BTC-USDT in 15-Minuten-Kerzen mit Ein- und Ausstiegen</summary><div class="sh"><div class="seg" id="segR">'+[[0,"alles"],[48,"48 Std"],[24,"24 Std"],[12,"12 Std"]].map(function(r){return '<button data-v="'+r[0]+'"'+(st.range==r[0]?' class="on"':'')+'>'+r[1]+'</button>'}).join("")+'</div></div>'+candleChart(t,st.range)+
 '<div class="legend"><span>Kerzen: <b class="pos">grün</b> = gestiegen, <b class="neg">rot</b> = gefallen</span><span><b style="color:#8eeaf0">Türkiser Pfeil</b> = Einstieg</span><span><b style="color:#f5f5f7">Weißer Strich</b> = Weg bis zum Ausstieg</span>'+(window._ev?'<span>Gestrichelte Linie = US-Termin (Inflation, Zinsentscheid)</span>':'')+'</div></details>';
 h+='</div><div class="dr"><details class="fold sec" data-fk="eq"'+fo("eq",1)+'><summary>Gewinnkurve (in % vom Kapital, nach Gebühren)</summary>'+eqChart(t)+'</details>';
 h+='<details class="fold sec" data-fk="risk"'+fo("risk",1)+'><summary>Tage und Serien</summary>'+dayBox(t,s)+'</details></div></div>';
 h+='<details class="fold sec" data-fk="trades"'+fo("trades",1)+'><summary>Alle Trades</summary><div class="hint">Klick auf eine Zeile markiert den Trade im Chart.</div><div class="tl"><table><thead><tr><th>Nr.</th><th>Einstieg</th><th>Richtung</th><th>Kurs</th><th>Stop</th><th>Ziel</th><th>Ausstieg</th><th>Ergebnis</th><th>Gewinn / Verlust</th><th>Kurs bewegt</th><th>Dauer</th></tr></thead><tbody>';
 for(var i=t.length-1;i>=0;i--){var x=t[i],pc=pctOf(x);h+='<tr class="tr'+(st.hl===i?" hl":"")+'" data-i="'+i+'"><td class="mut">'+(i+1)+'</td><td>'+fmt(x[0])+'</td><td class="'+(x[1]==1?"dir-l":"dir-s")+'">'+(x[1]==1?"Long":"Short")+'</td><td>'+x[5]+'</td><td>'+(x[6]||"-")+'</td><td>'+(x[7]||"-")+'</td><td>'+(x[2]==2?"-":fmt(x[0]+x[3]*60))+'</td><td><span class="res '+(x[2]==1?"w":x[2]==0?"l":"o")+'">'+(x[2]==1?"Gewonnen":x[2]==0?"Verloren":"läuft")+'</span></td><td class="'+cls(x[4])+'">'+(x[4]==null?"-":num(x[4])+" %")+'</td><td class="'+cls(pc)+'">'+(pc==null?"-":num(pc)+" %")+'</td><td>'+dur(x[3])+'</td></tr>'}
 h+='</tbody></table></div></details>';
 el.innerHTML=h;
 Array.prototype.forEach.call(el.querySelectorAll("#segR button"),function(b){b.onclick=function(){st.range=+b.dataset.v;renderDet()}});
 Array.prototype.forEach.call(el.querySelectorAll(".mk"),function(m){var x=t[+m.dataset.i];var txt=function(){return "<b>"+(x[1]==1?"Long":"Short")+"</b> Einstieg "+fmt(x[0])+"<br>Kurs "+x[5]+(x[6]?"<br>Stop "+x[6]+" / Ziel "+x[7]:"")+"<br>"+(x[2]==1?"Gewonnen, Ausstieg "+fmt(x[0]+x[3]*60):x[2]==0?"Verloren, Ausstieg "+fmt(x[0]+x[3]*60):"noch offen")+(x[4]!=null?"<br>Ergebnis "+num(x[4])+" %":"")};
  m.onmousemove=function(e){tip(e,txt())};m.onmouseleave=function(e){tip(e,null)}});
 Array.prototype.forEach.call(el.querySelectorAll("tr.tr"),function(tr){tr.onclick=function(){var i=+tr.dataset.i,x=t[i];st.hl=(st.hl===i?null:i);var end=D.kerzen[D.kerzen.length-1][0]+900;if(st.hl!=null&&st.range&&x[0]<end-st.range*3600)st.range=0;renderDet();var pr=$("#pr");if(pr&&st.hl!=null)pr.scrollIntoView({behavior:"smooth",block:"nearest"})}});
 var ch=$("#chit");if(ch){ch.onmousemove=function(e){var sv=$("#pr"),r=sv.getBoundingClientRect(),k=W/r.width,px=(e.clientX-r.left)*k,L=+sv.dataset.l,R=+sv.dataset.r,a=+sv.dataset.a,b=+sv.dataset.b,tt=a+(px-L)/(W-L-R)*(b-a),bd=1e18,bc=null;
  D.kerzen.forEach(function(c){var d=Math.abs(c[0]+450-tt);if(d<bd){bd=d;bc=c}});if(bc)tip(e,"<b>"+fmt(bc[0])+"</b><br>Eröffnung "+bc[1]+"<br>Hoch "+bc[2]+"<br>Tief "+bc[3]+"<br>Schluss "+bc[4])};ch.onmouseleave=function(e){tip(e,null)}}
 var hit=$("#eqhit");if(hit){hit.onmousemove=function(e){var sv=$("#eq"),r=sv.getBoundingClientRect(),k=W/r.width,px=(e.clientX-r.left)*k,L=+sv.dataset.l,R=+sv.dataset.r,a=+sv.dataset.a,b=+sv.dataset.b,tt=a+(px-L)/(W-L-R)*(b-a),best=0,bd=1e18;
  window._eq.forEach(function(p,i){var d=Math.abs(p[0]-tt);if(d<bd){bd=d;best=i}});var p=window._eq[best],cx=sx(p[0],a,b,L,W-R);$("#cx").setAttribute("x1",cx);$("#cx").setAttribute("x2",cx);$("#cx").setAttribute("display","");
  tip(e,fmt(p[0])+"<br>Gewinn gesamt <b>"+num(p[1])+" %</b> nach "+best+" Trades")};hit.onmouseleave=function(e){$("#cx").setAttribute("display","none");tip(e,null)}}}
$("#meta").innerHTML='<span class="live"><i></i>Stand '+D.stand+' <span id="age"></span></span><span id="nx"></span> <span id="dq"></span>';
$("#dq").innerHTML=(DQ.age>30?'<span class="stale">Letzter Kurs vor '+DQ.age+' Min, läuft der Kursspeicher?</span> ':'')+(DQ.gaps?'<span class="stale">Kursdaten mit '+DQ.gaps+' Lücken</span>':"");
function tick(){var now=Date.now()/1000;Array.prototype.forEach.call(document.querySelectorAll(".cd"),function(c){c.textContent=cdTxt(+c.dataset.t-now)});if(D.ts){var m=Math.round((now-D.ts)/60),a=$("#age");a.textContent="(vor "+(m<1?"weniger als 1":m)+" Min berechnet)";a.className=m>15?"stale":"";if(m>15)a.textContent="(vor "+m+" Min berechnet, älter als erwartet)";
 var rem=Math.round(D.ts+300-now),nx=$("#nx");nx.textContent=rem>0?"Neue Daten in etwa "+Math.floor(rem/60)+":"+("0"+rem%60).slice(-2)+". Die Seite lädt sie selbst nach.":rem>-240?"Neue Berechnung läuft gerade. Die Seite lädt sie selbst nach.":"Neue Berechnung verspätet sich (GitHub braucht manchmal länger).";nx.className=rem<=-240?"stale":""}}
tick();setInterval(tick,1000);
Array.prototype.forEach.call(document.querySelectorAll("#segD button"),function(b){b.onclick=function(){st.dir=+b.dataset.v;Array.prototype.forEach.call(document.querySelectorAll("#segD button"),function(x){x.classList.toggle("on",x===b)});renderTab();renderDet()}});
Array.prototype.forEach.call(document.querySelectorAll("th[data-k]"),function(th){th.onclick=function(){var k=th.dataset.k;if(st.sort==k)st.asc=!st.asc;else{st.sort=k;st.asc=(k=="name")}renderTab()}});
try{var sv0=JSON.parse(sessionStorage.getItem("dash")||"null");if(sv0){st.sel=sv0.sel;st.range=sv0.range||0;st.dir=sv0.dir||0;Array.prototype.forEach.call(document.querySelectorAll("#segD button"),function(b){b.classList.toggle("on",+b.dataset.v==st.dir)})}}catch(e){}
$("#rules").open=!!(FO.rules===undefined?1:FO.rules);
var rz;window.addEventListener("resize",function(){clearTimeout(rz);rz=setTimeout(function(){if((innerWidth>=1250)!==window._two)renderTab()},150)});
renderSum();renderTab();if(!st.sel&&window._rows&&window._rows.length){st.sel=window._rows[0].name;renderTab()}renderDet();
function saveSt(){try{sessionStorage.setItem("dash",JSON.stringify({sel:st.sel,range:st.range,dir:st.dir}))}catch(e){}}
function checkNew(){fetch(location.href.split("#")[0],{cache:"no-store"}).then(function(r){return r.text()}).then(function(tx){var m=tx.match(/"ts":(\d+)/);if(m&&D.ts&&+m[1]>D.ts){saveSt();location.reload()}}).catch(function(){})}
if(location.protocol=="file:"||location.protocol=="app:"){setInterval(function(){saveSt();location.reload()},300000)}else{setInterval(checkNew,60000);setInterval(function(){saveSt();location.reload()},1800000)}
newSince();
(function(){var L=Array.prototype.slice.call(document.querySelectorAll("#nv a")),ids=["sum","rules","zuf","kost","pha","det"],tk=0;
 L.forEach(function(a){a.onclick=function(e){e.preventDefault();var t=document.querySelector(a.getAttribute("href"));if(!t)return;if(t.tagName=="DETAILS")t.open=true;t.scrollIntoView({behavior:"smooth",block:"start"})}});
 function mark(){tk=0;var cur=0;ids.forEach(function(id,i){var e=document.getElementById(id);if(e&&e.getBoundingClientRect().top<=90)cur=i});if(innerHeight+scrollY>=document.documentElement.scrollHeight-4)cur=ids.length-1;L.forEach(function(a,i){a.classList.toggle("on",i===cur)})}
 addEventListener("scroll",function(){if(!tk)tk=requestAnimationFrame(mark)},{passive:true});mark();
 
 (function(){var b=document.getElementById("nvp");if(!b||!D.ts)return;function u(){var p=Math.max(0,Math.min(1,(Date.now()/1000-D.ts)/300));b.style.width=(p*100).toFixed(1)+"%"}u();setInterval(u,1000)})();
var f=document.getElementById("fts");if(f&&D.stand)f.textContent="Stand "+D.stand})();
(function(){var box=document.getElementById("lern"),el=document.getElementById("lernb"),L=D.lernen;if(!box||!el)return;
 if(!L||!L.rows||!L.rows.length){box.style.display="none";return}
 function e(t){return String(t).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
 function r(v){return v==null?"-":(v>0?"+":"")+v.toFixed(2)}
 var h='<div class="hint">Jede Regel behält ihre Einstiegsregel. Das Lernen darf nur Signale streichen, wenn ein Fehler-Muster oft genug und deutlich vorkommt (mindestens '+L.min_n+' Trades im Muster, klar schlechter als der Rest). Geprüft wird ehrlich: Ein Signal nutzt nur Trades, die vorher beendet waren. Die Original-Regel läuft zum Vergleich daneben. Ø R = durchschnittliches Ergebnis pro Trade in R nach Gebühren.</div>';
 h+='<div class="hint"><b>'+e(L.fazit)+'</b></div>';
 h+='<div class="tabs2"><table><thead><tr><th>Regel</th><th>Stops</th><th>Häufigster Fehler</th><th>Aktiver Filter</th><th>Ø R vorher</th><th>Ø R mit Lernen</th><th>Trades</th></tr></thead><tbody>';
 L.rows.forEach(function(x){h+='<tr><td>'+e(x.n)+'</td><td>'+x.stops+'</td><td>'+e(x.top||"-")+'</td><td>'+(x.filter?e(x.filter):"-")+'</td><td>'+r(x.r0)+'</td><td>'+r(x.r1)+'</td><td>'+x.n0+(x.n0!=x.n1?" → "+x.n1:"")+'</td></tr>'});
 h+='</tbody></table></div>';el.innerHTML=h;box.open=!!fo("lern",0)})();
(function(){var box=document.getElementById("kon"),el=document.getElementById("konb"),K=D.konten;if(!box||!el)return;
 if(!K){box.style.display="none";return}
 var mode="orig",sel=null,sk="g",sd=-1;
 function e(t){return String(t).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
 function fm(v,p){p=p==null?2:p;return Math.abs(v).toLocaleString("de-DE",{minimumFractionDigits:p,maximumFractionDigits:p})}
 function usd(v){return v==null?"-":(v<0?"-":"")+"$"+fm(v)}
 function sg(v,s){return v==null?"-":(v>0?"+":v<0?"-":"")+(s||"")+fm(v)}
 function cl(v){return v>0?"pos":v<0?"neg":""}
 function zt(t){return new Date(t*1000).toLocaleString("de-DE",{day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"})}
 function spark(k,st){if(!k||k.length<2)return"";var w=110,h=26,mn=Math.min(st,Math.min.apply(null,k.map(function(p){return p[1]}))),mx=Math.max(st,Math.max.apply(null,k.map(function(p){return p[1]})));if(mx==mn){mx+=1;mn-=1}
  var pts=k.map(function(p,i){return(i/(k.length-1)*w).toFixed(1)+","+(h-(p[1]-mn)/(mx-mn)*h).toFixed(1)}).join(" "),y0=(h-(st-mn)/(mx-mn)*h).toFixed(1),last=k[k.length-1][1];
  return '<svg width="'+w+'" height="'+h+'" viewBox="0 0 '+w+' '+h+'"><line x1="0" x2="'+w+'" y1="'+y0+'" y2="'+y0+'" stroke="#444" stroke-dasharray="2 2"/><polyline fill="none" stroke="'+(last>=st?"#3ddc84":"#ff5c5c")+'" stroke-width="1.5" points="'+pts+'"/></svg>'}
 var GR=["Stop","Ziel","Zeit"];
 function render(){var A=(K[mode]||[]).slice(),st=K.start,P=K.param;
  A.sort(function(a,b){var x=a[sk],y=b[sk];if(sk=="n"){return sd*String(x).localeCompare(String(y))}x=x==null?-1e9:x;y=y==null?-1e9:y;return sd*(x-y)});
  var plus=A.filter(function(a){return a.nt>0&&a.p>0}).length,minus=A.filter(function(a){return a.nt>0&&a.p<0}).length,leer=A.filter(function(a){return a.nt==0}).length,sum=A.reduce(function(s,a){return s+a.g},0),geb=A.reduce(function(s,a){return s+a.geb},0),ntr=A.reduce(function(s,a){return s+a.nt},0);
  var h='<div class="hint">Jeder Bot startet mit <b>'+usd(st)+'</b> (Paper-Trading, Spielgeld) und handelt nur seine eigene Regel. Alles zählt ab dem Reset am <b>'+new Date(K.reset*1000).toLocaleString("de-DE",{day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit"})+'</b>.</div>';
  h+='<div class="seg" id="kseg"><button data-m="orig"'+(mode=="orig"?' class="on"':'')+'>Original-Regeln</button><button data-m="lern"'+(mode=="lern"?' class="on"':'')+'>Mit Lernen aus Fehlern</button></div>';
  h+='<div class="kpis kkp"><div class="kpi"><span>Bots im Plus</span><b class="pos">'+plus+'</b></div><div class="kpi"><span>Bots im Minus</span><b class="neg">'+minus+'</b></div><div class="kpi"><span>Ohne Trade</span><b>'+leer+'</b></div><div class="kpi"><span>Summe Guthaben</span><b class="'+cl(sum-st*A.length)+'">'+usd(sum)+'</b><small> von '+usd(st*A.length)+'</small></div><div class="kpi"><span>Trades gesamt</span><b>'+ntr+'</b></div><div class="kpi"><span>Gebühren gesamt</span><b>'+usd(geb)+'</b></div>'+(K.bh?'<div class="kpi"><span>BTC halten (Buy &amp; Hold)</span><b class="'+cl(K.bh.pct)+'">'+usd(K.bh.wert)+'</b><small> '+sg(K.bh.pct)+' % · '+A.filter(function(a){return a.g>K.bh.wert}).length+' Bots darüber</small></div>':'')+'</div>';
  h+='<div class="hint">Richtwerte echter Bots (aus Backtest-Ratgebern): Profitfaktor über 1,5 solide, über 2 sehr gut; größter Rückgang unter 20 % akzeptabel, unter 10 % sehr gut; mindestens 100 Trades, bevor man einer Zahl traut. Wer BTC-Halten nicht schlägt, hat keinen Vorteil. Spalte „Aussage“: unter 30 Trades zu wenig, 30 bis 99 schwach, ab 100 brauchbar.</div>';
  h+='<details class="warn" open><summary>Regeln der Konten (wie bei einem echten Bot)</summary><ul>'
   +'<li><b>Start:</b> '+usd(st)+' je Bot. Gewinne und Verluste werden in USDT berechnet, das Guthaben wächst oder schrumpft (Zinseszins).</li>'
   +'<li><b>Maximaler Verlust pro Trade:</b> '+P.risiko+' % des aktuellen Guthabens bei Stop (am Start '+usd(st*P.risiko/100)+'). Die Positionsgröße wird daraus berechnet: Größe = erlaubter Verlust ÷ Abstand zum Stop.</li>'
   +'<li><b>Maximaler Einsatz:</b> höchstens '+P.einsatz+' % des Guthabens als Positionswert (kein Hebel). Ist das Limit kleiner als die Risiko-Größe, gilt das Limit, der echte Verlust ist dann kleiner.</li>'
   +'<li><b>Gebühr:</b> '+P.gebuehr+' % je Seite (OKX-Standard-Taker, BTC-USDT-Perpetual) plus Slippage '+P.slip+' % je Seite (Annahme). Ausstieg zum echten Kurs, kann schlechter als der Stop sein.</li>'
   +'<li><b>Schutz:</b> nur eine Position je Bot, nach '+P.tagesverlust+' % Tagesverlust keine neuen Trades mehr an dem Tag, höchstens '+P.maxtrades+' Trades pro Tag, Zeitausstieg nach '+P.stunden+' Std, Positionen unter '+usd(P.minpos)+' werden nicht eröffnet.</li>'
   +'<li><b>Funding:</b> '+(P.funding?'Echte OKX-Funding-Raten (alle 8 Std) werden abgezogen oder gutgeschrieben: Bei positiver Rate zahlt Long an Short. Details im Bereich Kosten-Realismus.':'Gerade nicht abgezogen, weil OKX nicht geantwortet hat. Beim nächsten Update wird es erneut versucht.')+'</li>'
   +'<li><b>Regel bleibt Regel:</b> Jeder Bot nimmt nur die Signale seiner eigenen Regel. Das Lernen kann Signale nur streichen.</li></ul></details>';
  var cols=[["n","Bot"],["g","Guthaben"],["p","Gewinn/Verlust"],["pc","%"],["nt","Trades"],["ax","Aussage"],["tr","Treffer"],["pf","Profitfaktor"],["dd","Max. Rückgang"],["geb","Gebühren"]];
  h+='<div class="tabs2"><table id="ktab"><thead><tr><th>#</th>'+cols.map(function(c){return '<th data-s="'+c[0]+'" style="cursor:pointer">'+c[1]+(sk==c[0]?(sd<0?" ↓":" ↑"):"")+'</th>'}).join("")+'<th>Verlauf</th></tr></thead><tbody>';
  A.forEach(function(a,i){h+='<tr class="krow" data-n="'+encodeURIComponent(a.n)+'" style="cursor:pointer"><td>'+(i+1)+'</td><td>'+e(a.n)+(a.off?' <small>(Position offen)</small>':'')+'</td><td><b>'+usd(a.g)+'</b></td><td class="'+cl(a.p)+'">'+sg(a.p,"$")+'</td><td class="'+cl(a.pc)+'">'+sg(a.pc)+' %</td><td>'+a.nt+(a.nt?' <small>('+a.w+' / '+a.l+')</small>':'')+'</td><td>'+(a.nt<30?"zu wenig":a.nt<100?"schwach":"brauchbar")+'</td><td>'+(a.tr==null?"-":fm(a.tr,0)+" %")+'</td><td class="'+(a.pf!=null&&a.pf>=2?"pos":a.pf!=null&&a.pf<1?"neg":"")+'">'+(a.pfi?"∞":a.pf==null?"-":fm(a.pf))+'</td><td class="'+(a.nt&&a.dd>20?"neg":"")+'">'+(a.nt?fm(a.dd)+" %":"-")+'</td><td>'+usd(a.geb)+'</td><td>'+spark(a.k,st)+'</td></tr>';
   if(sel==a.n){h+='<tr><td></td><td colspan="11">'+detail(a)+'</td></tr>'}});
  h+='</tbody></table></div>';el.innerHTML=h;
  Array.prototype.forEach.call(el.querySelectorAll("#kseg button"),function(b){b.onclick=function(){mode=b.getAttribute("data-m");render()}});
  Array.prototype.forEach.call(el.querySelectorAll("#ktab th[data-s]"),function(t){t.onclick=function(){var k=t.getAttribute("data-s");if(sk==k)sd=-sd;else{sk=k;sd=k=="n"?1:-1}render()}});
  Array.prototype.forEach.call(el.querySelectorAll("tr.krow"),function(r){r.onclick=function(){var n=decodeURIComponent(r.getAttribute("data-n"));sel=sel==n?null:n;render()}})}
 function detail(a){var P=K.param,h='<div class="hint"><b>'+e(a.n)+'</b>: Ø Gewinn '+(a.sg==null?"-":usd(a.sg))+' · Ø Verlust '+(a.sv==null?"-":usd(a.sv))+' · größter Verlust '+(a.gv?usd(a.gv):"-")+' · Zeitausstiege '+a.zt+' · übersprungen: '+(Object.keys(a.sk).filter(function(k){return a.sk[k]}).map(function(k){return k+" "+a.sk[k]}).join(", ")||"nichts")+'</div>';
  if(a.off)h+='<div class="hint">Offene Position: '+(a.off.richtung=="LONG"?"Long":"Short")+' seit '+zt(a.off.t)+', Einstieg '+fm(a.off.einstieg,1)+', Stop '+fm(a.off.stop,1)+', Ziel '+fm(a.off.ziel,1)+', Kurs '+fm(a.off.kurs,1)+', Einsatz '+usd(a.off.position)+', aktuell <span class="'+cl(a.off.pnl)+'">'+sg(a.off.pnl,"$")+'</span> (nach Eröffnungsgebühr).</div>';
  if(a.mc)h+='<div class="hint">Monte-Carlo ('+a.mc.n+' Trades, '+a.mc.s+' Mischungen): Endergebnis in 5 % / 50 % / 95 % der Fälle '+a.mc.f5+' / '+a.mc.f50+' / '+a.mc.f95+' %, größter Rückgang Mitte '+a.mc.d50+' %, schlimm '+a.mc.d95+' %, am Ende im Minus in '+a.mc.pm+' % der Fälle. Sharpe je Trade '+(a.sr==null?'-':a.sr)+(a.dsr!=null?', Deflated Sharpe '+a.dsr+' %':'')+'. Mehr im Bereich Zufallsschutz.</div>';
  if(!a.t.length)return h+'<div class="mut">Noch kein beendeter Trade.</div>';
  h+='<div class="tl" style="max-height:340px;overflow:auto"><table><thead><tr><th>Einstieg</th><th>Richtung</th><th>Einstiegskurs</th><th>Ausstiegskurs</th><th>Grund</th><th>Einsatz</th><th>Gewinn/Verlust</th><th>Gebühr</th><th>Funding</th><th>% vom Konto</th><th>Guthaben danach</th></tr></thead><tbody>';
  a.t.slice().reverse().forEach(function(x){h+='<tr><td>'+zt(x[0])+'</td><td><span class="'+(x[1]>0?"dir-l":"dir-s")+'">'+(x[1]>0?"Long":"Short")+'</span></td><td>'+fm(x[2],1)+'</td><td>'+fm(x[3],1)+'</td><td>'+GR[x[8]]+'</td><td>'+usd(x[5])+'</td><td class="'+cl(x[6])+'">'+sg(x[6],"$")+'</td><td>'+usd(x[7])+'</td><td class="'+(x[11]>0?"neg":x[11]<0?"pos":"")+'">'+(x[11]?(x[11]>0?"-":"+")+usd(Math.abs(x[11])):"-")+'</td><td class="'+cl(x[10])+'">'+sg(x[10])+' %</td><td>'+usd(x[9])+'</td></tr>'});
  return h+'</tbody></table></div>'}
 render();box.open=!!fo("kon",1)})();
__ZUSATZ_JS__
</script>
<script>
(function(){var it=document.getElementById("intro"),h=document.documentElement;if(!it)return;
 function fin(){if(it.parentNode)it.parentNode.removeChild(it);h.className=h.className.replace(/\biv\b/,"id")}
 if(/\bni\b/.test(h.className)){fin();return}
 try{sessionStorage.setItem("intro","1")}catch(e){}
 try{
  var real=document.querySelector("h1.wm"),R=real.getBoundingClientRect(),W=innerWidth,H=innerHeight;
  var cl=real.cloneNode(true);cl.id="il";cl.removeAttribute("aria-label");cl.setAttribute("aria-hidden","true");
  cl.style.left=R.left+"px";cl.style.top=R.top+"px";it.appendChild(cl);
  var s=Math.min(W*0.6/R.width,7),tx=(W-R.width*s)/2-R.left,ty=(H-R.height*s)/2-R.top,S="translate("+tx+"px,"+ty+"px) scale("+s+")";
  var ln=document.createElement("div");ln.id="il2";ln.style.width=R.width*s+"px";ln.style.left=(W-R.width*s)/2+"px";ln.style.top=(ty+R.top+R.height*s+22)+"px";it.appendChild(ln);
  var D=3400,anims=[];
  anims.push(cl.animate([{transform:S,opacity:0,offset:0},{transform:S,opacity:1,offset:.2},{transform:S,opacity:1,offset:.42,easing:"cubic-bezier(.7,0,.18,1)"},{transform:"translate(0px,0px) scale(1)",opacity:1,offset:1}],{duration:D,fill:"forwards"}));
  anims.push(ln.animate([{opacity:0,offset:0},{opacity:1,offset:.28},{opacity:1,offset:.42},{opacity:0,offset:.56},{opacity:0,offset:1}],{duration:D,fill:"forwards"}));
  anims.push(document.getElementById("ibg").animate([{opacity:1,offset:0},{opacity:1,offset:.5},{opacity:0,offset:1}],{duration:D,fill:"forwards",easing:"ease-in"}));
  var done=false;function end(){if(done)return;done=true;fin()}
  anims[0].onfinish=end;
  function skip(){anims.forEach(function(a){try{a.finish()}catch(e){}});end()}
  it.addEventListener("pointerdown",skip);document.addEventListener("keydown",skip,{once:true});
  setTimeout(end,D+1500);
 }catch(e){fin()}
})();
</script>
</body></html>

"""


def r_wert(x):
    """Ergebnis eines Trades in R nach Gebuehren (None = noch offen)."""
    if x["ergebnis"] == "offen":
        return None
    return round((x["rr"] if x["ergebnis"] == "Ziel" else -1.0) - L.FEE_PCT / x["risiko_pct"], 3)


def stopziel(x, e):
    """Stop und Ziel; fehlen sie (Waechter-Regel), werden sie aus Einstieg, Risiko und R:R nachgerechnet."""
    if x.get("stop") and x.get("ziel"):
        return round(x["stop"], 1), round(x["ziel"], 1)
    if not (x.get("risiko_pct") and x.get("rr")):
        return None, None
    v = 1 if x["richtung"] == "LONG" else -1
    return round(e * (1 - v * x["risiko_pct"] / 100), 1), round(e * (1 + v * x["rr"] * x["risiko_pct"] / 100), 1)


# US-Termine (Quelle: federalreserve.gov FOMC-Kalender, bls.gov CPI-Kalender). Zeiten in New York.
CPI_TERMINE = ["2026-01-13", "2026-02-13", "2026-03-11", "2026-05-12", "2026-07-14", "2026-11-10", "2026-12-10",
               "2027-01-13", "2027-02-11", "2027-03-10", "2027-04-13", "2027-05-12", "2027-06-10", "2027-07-14",
               "2027-08-11", "2027-09-14", "2027-10-14", "2027-11-10", "2027-12-10"]      # 08:30 Uhr
FOMC_TERMINE = ["2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17", "2026-07-29", "2026-09-16", "2026-10-28", "2026-12-09",
                "2027-01-27", "2027-03-17", "2027-04-28", "2027-06-09", "2027-07-28", "2027-09-15", "2027-11-17"]  # 14:00 Uhr


def termine():
    ev = []
    for liste, art, std, minute in ((CPI_TERMINE, "cpi", 8, 30), (FOMC_TERMINE, "fomc", 14, 0)):
        for d in liste:
            dt = datetime.strptime(d, "%Y-%m-%d").replace(hour=std, minute=minute, tzinfo=NY)
            ev.append([int(dt.timestamp()), art])
    return sorted(ev)


def okx_funding():
    """Funding-Rate von OKX (oeffentlich, kein Schluessel). Bei jedem Fehler None, dann zeigt die Seite einen Hinweis."""
    import urllib.request
    def hole(pfad):
        req = urllib.request.Request("https://www.okx.com/api/v5/public/" + pfad, headers={"User-Agent": "necrobull-dashboard"})
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.loads(r.read().decode("utf-8"))
    try:
        akt = hole("funding-rate?instId=BTC-USDT-SWAP")["data"][0]
        verlauf = hole("funding-rate-history?instId=BTC-USDT-SWAP&limit=100")["data"]
        import time
        ft, nf = int(akt["fundingTime"]) // 1000, int(akt["nextFundingTime"]) // 1000
        ih = round(abs(nf - ft) / 3600)
        if ih not in (1, 2, 4, 8):
            ih = 8
        jetzt = time.time()
        kand = [x for x in (ft, nf) if x > jetzt]
        nxt = min(kand) if kand else ft + ih * 3600 * (int((jetzt - ft) // (ih * 3600)) + 1)
        return {"rate": float(akt["fundingRate"]), "next": nxt, "ih": ih,
                "hist": [[int(h["fundingTime"]) // 1000, float(h.get("realizedRate") or h["fundingRate"])] for h in verlauf]}
    except Exception as e:
        print("Funding nicht abrufbar:", e)
        return None



def webseite(alle, ticks, zeiten, k, tage, ausstiege=None, lernen=None, konten=None, extra=None):
    """Schreibt Strategie-Dashboard.html (eine einzige Datei, funktioniert offline) und eine Obsidian-Note dazu."""
    regeln = []
    for name, trades in alle:
        zeilen = []
        for x in trades:
            e = x.get("entry")
            if e is None:
                j = min(bisect.bisect_left(zeiten, x["t"]), len(ticks) - 1); e = ticks[j][1]
            erg = {"Stop": 0, "Ziel": 1}.get(x["ergebnis"], 2)
            zeilen.append([int(x["t"]), 1 if x["richtung"] == "LONG" else -1, erg, int(x["minuten"]), r_wert(x),
                           round(e, 1), *stopziel(x, e)])
        regeln.append({"name": name, "trades": zeilen})
    daten = {"ts": int(datetime.now(L.TZ).timestamp()), "stand": datetime.now(L.TZ).strftime("%d.%m.%Y %H:%M"), "tage": round(tage, 1), "fee": L.FEE_PCT,
             "kerzen": [[int(x[0]) - KERZE, round(x[1], 1), round(x[2], 1), round(x[3], 1), round(x[4], 1)] for x in k], "regeln": regeln}
    daten["stop_atr"] = STOP_ATR; daten["ziel_atr"] = ZIEL_ATR
    daten["lernen"] = lernen
    daten["konten"] = konten
    daten.update(extra or {})
    daten["reset"] = RESET_TS
    daten["termine"] = termine(); daten["funding"] = okx_funding()
    daten["ausstiege"] = [[n, st, zi, s["n"], round(s["quote"], 1) if s.get("quote") is not None else None,
                           round(s["erwartung"], 3) if s.get("erwartung") is not None else None] for n, st, zi, s in (ausstiege or [])]
    ordner = L.VAULT / "Lernen" / "Auswertung"; ordner.mkdir(parents=True, exist_ok=True)
    (ordner / "Strategie-Dashboard.html").write_text(HTML.replace("__ZUSATZ_HTML__", ZS.HTML_KARTE + KO.HTML_KARTE + PH.HTML_KARTE).replace("__ZUSATZ_JS__", ZS.JS + KO.JS + PH.JS).replace("__DATEN__", json.dumps(daten, separators=(",", ":"))), encoding="utf-8")
    note = ["---", "tags: [lernen, strategie-labor]", "---", "# Strategie-Dashboard", "",
            "Teil von [[Strategie-Vergleich]] - [[Lehrplan Trading]]", "",
            "Alle getesteten Regeln mit jedem einzelnen Paper-Trade, Gewinnkurve und Kurschart. Keine echten Trades, keine Anlageberatung.", "",
            "**Oeffnen:** Datei `Strategie-Dashboard.html` im Ordner `Lernen/Auswertung` per Doppelklick im Finder starten (oeffnet im Browser). "
            "Sie wird jede Nacht um 00:50 neu geschrieben.", "",
            "<iframe src=\"Strategie-Dashboard.html\" style=\"width:100%;height:85vh;border:0\"></iframe>", ""]
    (ordner / "Strategie-Dashboard.md").write_text("\n".join(note), encoding="utf-8")


def lerne_alle(k, ticks, zeiten, d, tage, start=60):
    """Fehler-Analyse und Lernen fuer jede Regel (siehe lernen_fehler.py). Eine kaputte Regel stoppt die anderen nicht."""
    try:
        import lernen_fehler as LF
    except Exception as e:
        print("Lernen nicht verfuegbar:", e); return None, []
    erg = []
    for name, regel in STRATEGIEN:
        try:
            erg.append(LF.lerne(name, regel, d, k, ticks, zeiten, teste, E, L.ausgang, L.FEE_PCT, STOP_ATR, ZIEL_ATR, start=start))
        except Exception as e:
            print("Lernen uebersprungen: %s (%s)" % (name, e))
    rows, mit, besser = [], 0, 0
    for r in erg:
        s0, s1 = L.statistik(r["basis"]), L.statistik(r["lern"])
        ftxt = "; ".join("%s: %s (%d Trades, %.0f %% Stop)" % (f["merkmal"], f["wert"], f["n"], f["stop_quote"]) for f in r["filter"])
        top = max(r["arten"].items(), key=lambda kv: kv[1]) if r["arten"] else None
        rows.append(dict(n=r["name"], stops=r["stops"], top="%s (%d)" % top if top else "", filter=ftxt,
                         r0=None if s0["erwartung"] is None else round(s0["erwartung"], 3),
                         r1=None if s1["erwartung"] is None else round(s1["erwartung"], 3),
                         n0=s0["n"], n1=s1["n"], beispiele=r["beispiele"], arten=r["arten"], filter_roh=r["filter"]))
        if r["filter"]:
            mit += 1
            if s0["erwartung"] is not None and s1["erwartung"] is not None and s1["erwartung"] > s0["erwartung"]:
                besser += 1
    rows.sort(key=lambda x: (0 if x["filter"] else 1, -x["stops"], x["n"]))
    zuf = next((x for x in rows if x["n"].startswith("Zufall")), None)
    fazit = "Heute haben %d von %d Regeln einen aktiven Filter gelernt. Bei %d davon ist das Ergebnis mit Lernen besser als ohne." % (mit, len(rows), besser)
    if zuf and zuf["r0"] is not None and zuf["r1"] is not None:
        fazit += " Kontrollgruppe Zufall: %+.2f R vorher, %+.2f R mit Lernen (verbessert sich der Zufall genauso, ist es kein echtes Lernen)." % (zuf["r0"], zuf["r1"])
    gesamt = sum(x["n0"] for x in rows)
    if gesamt < 30 * max(1, len(rows)) / 3.0:
        fazit += " Noch wenig Trades: Aussagen sind unsicher."
    out = dict(rows=[{k_: v for k_, v in x.items() if k_ in ("n", "stops", "top", "filter", "r0", "r1", "n0", "n1")} for x in rows],
               fazit=fazit, min_n=LF.MIN_N)
    try:
        lern_notiz(rows, fazit, tage)
    except Exception as e:
        print("Lern-Protokoll nicht geschrieben:", e)
    return out, erg


def lern_notiz(rows, fazit, tage):
    ordner = L.VAULT / "Lernen" / "Auswertung"; ordner.mkdir(parents=True, exist_ok=True)
    z = ["---", "tags: [lernen, strategie-labor, fehler]", "datum: %s" % datetime.now(L.TZ).strftime("%Y-%m-%d"), "---",
         "# Lern-Protokoll (Fehler-Analyse der Regeln)", "",
         "Teil von [[Strategie-Vergleich]] - [[Strategie-Dashboard]] - [[Strategie-Recherche 2026-12-05]]", "",
         "Wird bei jedem Labor-Lauf neu geschrieben. Paper Trading, keine Anlageberatung. Datenbasis: %.1f Tage." % tage, "",
         "## So lernen die Regeln", "",
         "- Jede Regel behaelt ihre **eigene Einstiegsregel unveraendert**. Das Lernen darf nur Signale **streichen**, nie etwas hinzufuegen oder die Regel umbauen.",
         "- Jeder Stop-Trade wird eingeordnet: sofort gegen uns, war schon nah am Ziel, gegen den Trend, zu spaet nach einem Lauf, normaler Verlust. Ein einzelner Stop ist noch kein Fehler.",
         "- Ein Muster (z. B. gegen den Trend, hohe Schwankung, bestimmte Tageszeit) zaehlt erst als Fehler, wenn es **oft** vorkommt (mind. 10 Trades), **deutlich** schlechter ist als der Rest und das Ergebnis klar negativ ist. Dann wird dieses Muster uebersprungen. Hoechstens 2 Filter je Regel, mindestens 40 % der Signale bleiben.",
         "- Ehrlich geprueft: Ein Signal nutzt nur Trades, die davor beendet waren (Walk-forward). Die Original-Regel laeuft zum Vergleich daneben.",
         "- Wird ein Muster spaeter wieder unauffaellig, faellt der Filter von selbst weg.", "",
         "## Ergebnis", "", fazit, "",
         "| Regel | Stops | Haeufigster Fehler | Aktiver Filter | Ø R vorher | Ø R mit Lernen | Trades |", "|---|---|---|---|---|---|---|"]
    def r(v):
        return "-" if v is None else "%+.2f" % v
    for x in rows:
        z.append("| %s | %d | %s | %s | %s | %s | %s |" % (x["n"], x["stops"], x["top"] or "-", x["filter"] or "-", r(x["r0"]), r(x["r1"]),
                 "%d" % x["n0"] if x["n0"] == x["n1"] else "%d → %d" % (x["n0"], x["n1"])))
    gesamt = {}
    for x in rows:
        for a, n in x["arten"].items():
            gesamt[a] = gesamt.get(a, 0) + n
    z += ["", "## Wie Stops insgesamt zustande kamen", ""]
    tot = sum(gesamt.values()) or 1
    for a, n in sorted(gesamt.items(), key=lambda kv: -kv[1]):
        z.append("- %s: %d (%.0f %%)" % (a, n, 100.0 * n / tot))
    z += ["", "## Wichtig", "",
          "- Viele Regeln und viele Muster gleichzeitig: Ein Filter kann allein durch Zufall gut aussehen. Darum laeuft die Zufalls-Kontrollgruppe mit.",
          "- Erst ab etwa 100 Trades pro Regel ist eine Aussage brauchbar. Gute Zahlen in kurzer Zeit sind kein Beweis fuer die Zukunft.", ""]
    (ordner / "Lern-Protokoll.md").write_text("\n".join(z), encoding="utf-8")


def konten_alle(alle, lern_erg, ticks, zeiten, funding=None, phasen_trades=None):
    """Ein Papier-Konto (1.000 USDT) je Bot, einmal mit Original-Regel und einmal mit Lernen aus Fehlern."""
    def kompakt(name, r):
        return dict(n=name, g=r["guthaben"], p=r["pnl"], pc=r["pct"], nt=r["n"], w=r["gewonnen"], l=r["verloren"], tr=r["treffer"],
                    pf=r["pf"], pfi=r["pf_unendlich"], dd=r["dd"], geb=r["gebuehren"], sg=r["schnitt_g"], sv=r["schnitt_v"],
                    br=r["brutto"], sl=r["slippage"], fu=r["funding"], fn=r["funding_n"], fl=r["fund_long"], fs=r["fund_short"], vol=r["volumen"],
                    rets=[x[10] for x in r["trades"]],
                    gv=r["groesster_verlust"], zt=sum(1 for x in r["trades"] if x[8] == 2), off=r["offen"], sk=r["uebersprungen"],
                    k=K.kurve_klein(r["kurve"] + ([[int(ticks[-1][0]), r["guthaben"]]] if r["offen"] else [])), t=r["trades"][-60:])
    orig, lern = [], []
    for name, trades in alle:
        try:
            orig.append(kompakt(name, K.simuliere(trades, ticks, zeiten, RESET_TS, funding=funding)))
        except Exception as e:
            print("Konto uebersprungen: %s (%s)" % (name, e))
    for r in lern_erg:
        try:
            lern.append(kompakt(r["name"], K.simuliere(r["lern"], ticks, zeiten, RESET_TS, funding=funding)))
        except Exception as e:
            print("Lern-Konto uebersprungen: %s (%s)" % (r["name"], e))
    phasen = []
    for name, trades in (phasen_trades or []):
        try:
            phasen.append(kompakt(name, K.simuliere(trades, ticks, zeiten, RESET_TS, funding=funding)))
        except Exception as e:
            print("Phasen-Konto uebersprungen: %s (%s)" % (name, e))
    param = dict(funding=bool(funding), risiko=K.RISIKO_PCT, einsatz=K.MAX_EINSATZ_PCT, gebuehr=K.GEBUEHR_SEITE_PCT, tagesverlust=K.TAGESVERLUST_PCT,
                 maxtrades=K.MAX_TRADES_TAG, stunden=K.MAX_STUNDEN, minpos=K.MIN_POSITION, slip=K.SLIPPAGE_SEITE_PCT)
    j0 = bisect.bisect_left(zeiten, RESET_TS)
    bh = None
    if j0 < len(ticks) and ticks[j0][0] - RESET_TS < 3600:       # Vergleich: BTC einfach ab dem Reset gehalten (ohne Gebuehren)
        p0, p1 = ticks[j0][1], ticks[-1][1]
        bh = dict(start=round(p0, 1), jetzt=round(p1, 1), wert=round(K.START_KAPITAL * p1 / p0, 2), pct=round(100.0 * (p1 / p0 - 1), 2))
    return dict(reset=RESET_TS, start=K.START_KAPITAL, param=param, bh=bh, orig=orig, lern=lern, phasen=phasen)


def konten_notiz(konten):
    """Obsidian-Notiz Bot-Konten (wird bei jedem Lauf neu geschrieben)."""
    ordner = L.VAULT / "Lernen" / "Auswertung"; ordner.mkdir(parents=True, exist_ok=True)
    P, st = konten["param"], konten["start"]
    jetzt = datetime.now(L.TZ).strftime("%d.%m.%Y %H:%M")
    z = ["---", "tags: [lernen, strategie-labor, konten]", "datum: %s" % datetime.now(L.TZ).strftime("%Y-%m-%d"), "---",
         "# Bot-Konten (jeder Bot mit 1.000 $)", "",
         "Teil von [[00 Start hier]] - [[Strategie-Vergleich]] - [[Strategie-Dashboard-Online]] - [[Lernen aus Fehlern]] - [[Kosten-Realismus]] - [[Zufallsschutz]] - [[Marktphasen-Erkennung]]", "",
         "Paper Trading mit Spielgeld, keine Anlageberatung. Stand %s. Alles zaehlt ab dem **Reset am %s**." %
         (jetzt, datetime.fromtimestamp(konten["reset"], L.TZ).strftime("%d.%m.%Y %H:%M")), "",
         "## Regeln der Konten (wie bei einem echten Bot)", "",
         "- **Start:** %.0f USDT je Bot. Gewinne und Verluste werden in USDT berechnet, das Guthaben waechst oder schrumpft (Zinseszins)." % st,
         "- **Maximaler Verlust pro Trade:** %.1f %% des aktuellen Guthabens bei Stop (am Start %.2f USDT). Die Positionsgroesse wird daraus berechnet: Groesse = erlaubter Verlust / Abstand zum Stop." % (P["risiko"], st * P["risiko"] / 100.0),
         "- **Maximaler Einsatz:** hoechstens %.0f %% des Guthabens als Positionswert, kein Hebel. Ist das Limit kleiner als die Risiko-Groesse, gilt das Limit (der echte Verlust ist dann kleiner)." % P["einsatz"],
         "- **Gebuehr:** %.2f %% je Seite (OKX-Standard-Taker fuer BTC-USDT-Perpetual, Spot-Taker waere 0,10 %%) plus Slippage %.2f %% je Seite (Annahme). Ausstieg zum echten Kurs, kann schlechter als der Stop sein." % (P["gebuehr"], P.get("slip", 0.0)),
         "- **Schutz:** nur eine Position je Bot, nach %.0f %% Tagesverlust keine neuen Trades an dem Tag, hoechstens %d Trades pro Tag, Zeitausstieg nach %d Std, Positionen unter %.0f USDT werden nicht eroeffnet." % (P["tagesverlust"], P["maxtrades"], P["stunden"], P["minpos"]),
         "- **Funding:** " + ("Echte OKX-Funding-Raten (alle 8 Stunden) werden abgezogen oder gutgeschrieben. Positive Rate: Long zahlt an Short. Details: [[Kosten-Realismus]]." if P.get("funding") else "Bei diesem Lauf nicht abgezogen, weil OKX nicht geantwortet hat. Details: [[Kosten-Realismus]]."),
         "- **Regel bleibt Regel:** Jeder Bot nimmt nur die Signale seiner eigenen Regel. Das Lernen kann Signale nur streichen.",
         "- Die Einstellungen stehen oben in `bot/konten.py` und lassen sich dort aendern. Eine Aenderung gilt rueckwirkend fuer alle Konten, weil alles bei jedem Lauf neu berechnet wird.", ""]
    for titel, key in (("Original-Regeln", "orig"), ("Mit Lernen aus Fehlern", "lern")):
        A = sorted(konten[key], key=lambda a: -a["g"])
        plus = sum(1 for a in A if a["nt"] and a["p"] > 0); minus = sum(1 for a in A if a["nt"] and a["p"] < 0); leer = sum(1 for a in A if not a["nt"])
        z += ["## %s" % titel, "",
              "%d Bots: **%d im Plus**, **%d im Minus**, %d ohne Trade. Summe der Guthaben **%.2f** von %.2f USDT. Gebuehren gesamt %.2f USDT." %
              (len(A), plus, minus, leer, sum(a["g"] for a in A), st * len(A), sum(a["geb"] for a in A)), "",
              "| # | Bot | Guthaben | Gewinn/Verlust | % | Trades (Gew./Verl.) | Treffer | Profitfaktor | Max. Rueckgang | Gebuehren | Offen |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for i, a in enumerate(A, 1):
            z.append("| %d | %s | %.2f | %+.2f | %+.2f %% | %d (%d / %d) | %s | %s | %s | %.2f | %s |" % (
                i, a["n"], a["g"], a["p"], a["pc"], a["nt"], a["w"], a["l"],
                "-" if a["tr"] is None else "%.0f %%" % a["tr"], "inf" if a["pfi"] else "-" if a["pf"] is None else "%.2f" % a["pf"],
                "-" if not a["nt"] else "%.1f %%" % a["dd"], a["geb"], "ja" if a["off"] else "-"))
        z.append("")
    bh = konten.get("bh")
    if bh:
        besser = sum(1 for a in konten["orig"] if a["g"] > bh["wert"])
        z += ["## Vergleich: BTC einfach halten (Buy & Hold)", "", "1.000 USDT in BTC ab dem Reset (%.1f) bis jetzt (%.1f): **%.2f USDT (%+.2f %%)**, ohne Gebuehren. %d von %d Original-Bots liegen darueber. Wer Buy & Hold nicht schlaegt, hat keinen Vorteil gegenueber Nichtstun. Siehe [[Vergleich mit realen Bots]]." % (bh["start"], bh["jetzt"], bh["wert"], bh["pct"], besser, len(konten["orig"])), ""]
    z += ["## Wichtig beim Lesen", "",
          "- Am Anfang haben die Bots nur wenige Trades. Unter 30 Trades sind Gewinn und Verlust Zufall, ab etwa 100 Trades wird es aussagekraeftig.",
          "- Bei 53 Bots liegt immer einer vorne, auch bei reinem Zufall. Die Zufalls-Kontrollgruppe zeigt, wie das aussieht.",
          "- Ein Bot im Plus nach wenigen Tagen ist kein Beweis. Erst wiederholt ueber Wochen und in verschiedenen Marktphasen.",
          "- Einzelne Trades jedes Bots stehen im Online-Dashboard (Klick auf die Zeile).", ""]
    (ordner / "Bot-Konten.md").write_text("\n".join(z), encoding="utf-8")


def main():
    n_tage = max(7, int((time.time() - RESET_TS) / 86400.0) + 4)       # Einschwingzeit der Indikatoren vor dem Reset
    ticks = L.lade_ticks(n_tage)
    if len(ticks) < 24 * 60:
        print("Zu wenig Kurse (%d)." % len(ticks)); return
    zeiten = [t for t, _ in ticks]
    k = kerzen(ticks)
    d = vorbereiten(k)
    ST = max(60, next((i for i, x in enumerate(k) if x[0] >= RESET_TS), len(k)))     # erste Kerze nach dem Reset
    alle = []
    ns = L.lade_wachter()
    for mind in (1.0, 4.0):
        alle.append(("Waechter aktuell (Mindestgewinn %.0f %%)" % mind, [x for x in L.backtest(ns, ticks, mind) if x["t"] >= RESET_TS]))
    for name, regel in STRATEGIEN:
        try:
            alle.append((name, teste(k, ticks, zeiten, regel, start=ST, d=d)))
        except Exception as e:                       # eine kaputte Regel darf die anderen nicht stoppen
            print("Regel uebersprungen: %s (%s)" % (name, e))
    zeilen = [(n, L.statistik(t)) for n, t in alle]
    ausstiege = []
    for name, regel in AUSSTIEG_REGELN:
        for st, zi in AUSSTIEGE:
            ausstiege.append((name, st, zi, L.statistik(teste(k, ticks, zeiten, regel, start=ST, stop_atr=st, ziel_atr=zi, d=d))))
    tage = max(0.0, (zeiten[-1] - RESET_TS) / 86400.0)
    lernen_dash, lern_erg = lerne_alle(k, ticks, zeiten, d, tage, start=ST)
    # Funding von OKX (echte Raten, fuer die Konten und die Kosten-Uebersicht)
    funding = None
    try:
        funding = KO.lade_funding(RESET_TS - 86400)
    except Exception as e:
        print("Funding nicht geladen:", e)
    # Marktphasen und Phasen-Filter-Varianten
    phase, adx, e20, e50, gefiltert = None, None, None, None, []
    try:
        adx, e20, e50 = _adx(d), E(d, 20), E(d, 50)
        phase = PH.klassifiziere(d["c"], d["atr"], adx, e20, e50)
        for name, regel in STRATEGIEN:
            g = PH.gruppe(name)
            if g in PH.ERLAUBT:
                gefiltert.append((name + " + Phasen-Filter", teste(k, ticks, zeiten, PH.filtere(regel, phase, PH.ERLAUBT[g]), start=ST, d=d), g, name))
        for g, label in ((0, "Trend-Filter"), (1, "Seitwaerts-Filter")):
            gefiltert.append(("Zufall (Kontrollgruppe) mit " + label, teste(k, ticks, zeiten, PH.filtere(zufall_kontrolle, phase, PH.ERLAUBT[g]), start=ST, d=d), 2, "Zufall (Kontrollgruppe)"))
    except Exception as e:
        print("Marktphasen nicht berechnet:", e); phase = None
    konten = None
    try:
        konten = konten_alle(alle, lern_erg, ticks, zeiten, funding=funding, phasen_trades=[(n, t) for n, t, _, _ in gefiltert])
        konten_notiz(konten)
    except Exception as e:
        print("Konten nicht berechnet:", e)
    extra = {}
    if konten:
        try:
            if phase is not None:
                extra["phasen"] = PH.daten(alle, gefiltert, konten["orig"], konten["phasen"], k, phase, adx, e20, e50, d["atr"], RESET_TS, L.FEE_PCT)
                PH.notiz(extra["phasen"], L.VAULT, L.TZ, tage)
        except Exception as e:
            print("Marktphasen-Auswertung nicht geschrieben:", e)
        try:
            extra["zufall"] = ZS.auswerten(alle, lern_erg, ausstiege, [(n, t) for n, t, _, _ in gefiltert], konten, L.FEE_PCT, tage)
            ZS.notiz(extra["zufall"], konten, L.VAULT, L.TZ)
        except Exception as e:
            print("Zufallsschutz nicht berechnet:", e)
        try:
            extra["kosten"] = KO.uebersicht(konten, funding, RESET_TS)
            KO.notiz(extra["kosten"], tage, L.VAULT, L.TZ)
        except Exception as e:
            print("Kosten-Uebersicht nicht geschrieben:", e)
        for lst in ("orig", "lern", "phasen"):          # Rohdaten fuer die Rechnungen nicht ins Dashboard schicken
            for a in konten.get(lst, []):
                a.pop("rets", None)
        konten.pop("phasen", None)
    schreiben(zeilen, ausstiege, tage, len(k))
    try:
        webseite(alle, ticks, zeiten, k, tage, ausstiege, lernen_dash, konten, extra)
    except Exception as e:
        print("Dashboard nicht geschrieben: %s" % e)
    print("Strategie-Vergleich + Dashboard geschrieben (%d Regeln, %d Ausstiegs-Tests, %d Kerzen, Reset %s)." % (len(zeilen), len(ausstiege), len(k), RESET_ISO))


if __name__ == "__main__":
    main()
