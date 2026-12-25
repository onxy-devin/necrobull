"""Strategie-Labor v2: testet viele Handelsregeln auf deinen echten Kursen und vergleicht sie.
Nur zum Testen (Paper Trading). Schickt KEINE Handy-Alarme. Keine Anlageberatung.
Neue Regel hinzufuegen: eine Funktion bauen, die bei Kerze i 'LONG', 'SHORT' oder None zurueckgibt,
und in STRATEGIEN eintragen. Ausstiege sind fuer alle gleich (fairer Vergleich).

Die Website zeigt seit dem 25.12.2026 vor allem die Profi-Bots (profis.py). Die Regeln hier stehen dort im Keller (Archiv)."""
import bisect, json, os, sys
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
import kurse as KU, seite as SE      # Kurse mit Zwischenspeicher, neue Website
RESET_ISO = "2026-12-05T03:15:00+01:00"      # ab hier zaehlt alles neu (Reset aller Bot-Konten und Statistiken)
RESET_TS = int(datetime.fromisoformat(RESET_ISO).timestamp())
ONLINE = os.environ.get("GITHUB_ACTIONS") == "true"      # bei GitHub zaehlt nur die Website, die Obsidian-Notizen schreibt der Mac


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



def webseite(ticks, funding, konten):
    """Baut die Website (Hochhaus mit Stockwerken) und die kleine Obsidian-Note dazu.
    profis.py = Bots, welt.py = Nachrichten, Termine, Maerkte, seite.py + web/ = Aussehen."""
    ordner = L.VAULT / "Lernen" / "Auswertung"
    D = SE.daten(ticks, RESET_TS, funding, okx_funding(), konten, L.TZ, time.time())
    SE.schreibe(D, ordner, mit_json=ONLINE)
    note = ["---", "tags: [lernen, strategie-labor]", "---", "# Strategie-Dashboard (Newszentrale)", "",
            "Teil von [[Strategie-Vergleich]] - [[Lehrplan Trading]]", "",
            "Das Hochhaus mit allen Bots, Trades, Nachrichten und Terminen. Keine echten Trades, keine Anlageberatung.", "",
            "**Oeffnen:** Datei `Strategie-Dashboard.html` im Ordner `Lernen/Auswertung` per Doppelklick im Finder starten (oeffnet im Browser). "
            "Online: https://onxy-devin.github.io/necrobull/", "",
            "<iframe src=\"Strategie-Dashboard.html\" style=\"width:100%;height:85vh;border:0\"></iframe>", ""]
    (ordner / "Strategie-Dashboard.md").write_text("\n".join(note), encoding="utf-8")
    return D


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
    ticks = KU.lade(n_tage)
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
    # Funding von OKX (echte Raten, fuer die Konten und die Kosten-Uebersicht)
    funding = None
    try:
        funding = KU.funding(RESET_TS - 8 * 86400)
    except Exception as e:
        print("Funding nicht geladen:", e)
    if ONLINE:                                       # schneller: ohne Lernen, Marktphasen und Zusatz-Notizen
        konten = None
        try:
            konten = konten_alle(alle, [], ticks, zeiten, funding=funding)
        except Exception as e:
            print("Konten nicht berechnet:", e)
        D = webseite(ticks, funding, konten)         # ein Fehler hier soll den Lauf rot machen, dann bleibt die alte Seite online
        print("Website geschrieben: %d Bots, %d Kurse, %d Meldungen." % (len(D["bots"]), len(ticks), len(D["welt"]["news"])))
        return
    zeilen = [(n, L.statistik(t)) for n, t in alle]
    ausstiege = []
    for name, regel in AUSSTIEG_REGELN:
        for st, zi in AUSSTIEGE:
            ausstiege.append((name, st, zi, L.statistik(teste(k, ticks, zeiten, regel, start=ST, stop_atr=st, ziel_atr=zi, d=d))))
    tage = max(0.0, (zeiten[-1] - RESET_TS) / 86400.0)
    _, lern_erg = lerne_alle(k, ticks, zeiten, d, tage, start=ST)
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
        webseite(ticks, funding, konten)
    except Exception as e:
        print("Dashboard nicht geschrieben: %s" % e)
    print("Strategie-Vergleich + Dashboard geschrieben (%d Regeln, %d Ausstiegs-Tests, %d Kerzen, Reset %s)." % (len(zeilen), len(ausstiege), len(k), RESET_ISO))


if __name__ == "__main__":
    main()
