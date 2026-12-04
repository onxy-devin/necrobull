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
<title>Strategie-Dashboard</title>
<style>
:root{color-scheme:dark;--bg:#03121a;--s1:#071f28;--tx:#eefaf8;--tx2:#8fb8bc;--grid:#134550;--line:#25c9d3;--win:#37e07f;--loss:#ff5468;--long:#37e07f;--short:#ff5b6b;--sel:#0e3842;--gold:#e6c06a;--vio:#9b7bff}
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
.live{display:inline-flex;align-items:center;gap:5px;color:var(--tx);margin-right:8px}.live i{width:8px;height:8px;border-radius:50%;background:var(--win);display:inline-block;box-shadow:0 0 0 3px #0aac2333}
#rules{position:sticky;top:8px;max-height:calc(100vh - 16px)}
@media (max-width:1100px){#rules{position:static;max-height:60vh}}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:7px;border:1.5px solid var(--tx2);vertical-align:-1px;flex:none}.dot.l1{border-color:var(--long)}.dot.l2{border-color:var(--long);background:var(--long)}.dot.l3{border-color:var(--long);background:var(--long);box-shadow:0 0 0 2px #338ced66}
.hint{font-size:11px;color:var(--tx2);margin:-4px 0 8px}
.sumc{position:relative}.sumc .bar{position:absolute;right:2px;top:4px;bottom:4px;opacity:.22;border-radius:3px}.sumc i{position:relative;font-style:normal}
.dh{margin-bottom:10px}.big{font-size:18px;margin:0 0 6px}.vb{display:flex;align-items:center;font-size:12.5px;padding:6px 10px;border:1px solid var(--grid);border-radius:8px;color:var(--tx2)}.vb.v0,.vb.v1{border-color:#8a6d2b;color:#e2b85a}.vb.v3{border-color:var(--long);color:var(--tx)}
.sh{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin:14px 0 6px}.sh h2{margin:0}
tr.tr{cursor:pointer}tr.tr:hover{background:var(--sel)}tr.tr.hl{background:#3a3115;outline:1px solid #ffd24a}
.res{display:inline-block;min-width:68px;text-align:center;padding:1px 8px;border-radius:10px;font-size:11.5px;font-weight:600}.res.w{background:#0aac2330;color:#3fd25a}.res.l{background:#eb626330;color:#ff8a8b}.res.o{background:#338ced30;color:#7db8f5}
details.warn summary{cursor:pointer;color:var(--tx)}details.warn ul{margin:8px 0 2px;padding-left:18px}details.warn li{margin:4px 0}
.tl{max-height:340px}
.sec{margin-top:14px}
#rules .filter{padding:0 0 10px;gap:8px 12px}#rules .filter label{font-size:11.5px}.stale{color:#e2b85a}th .ar{color:var(--long)}

body{background-color:var(--bg);background-image:radial-gradient(900px 420px at 12% -8%,#12305a66,transparent 70%),linear-gradient(#ffffff08 1px,transparent 1px),linear-gradient(90deg,#ffffff08 1px,transparent 1px);background-size:auto,44px 44px,44px 44px;background-attachment:fixed}
h1{font-size:23px;letter-spacing:-.01em}.card{border-radius:14px}.kpi{border-radius:10px}
tr.rule.on{box-shadow:inset 3px 0 0 #4cc2ff}
button:focus-visible,select:focus-visible,input:focus-visible,summary:focus-visible{outline:2px solid #6ee7ff;outline-offset:2px}
.hero{display:grid;grid-template-columns:minmax(260px,340px) minmax(0,1fr);gap:24px;padding:22px 26px;border:1px solid #23406a;border-radius:18px;background:radial-gradient(120% 150% at 0% 0%,#10284a 0%,#0b1120 62%);box-shadow:0 0 70px -30px #4cc2ffaa;margin-bottom:10px;overflow:hidden}
.hk{font-size:13px;color:var(--tx2)}
.hp{font:700 56px/1.05 ui-monospace,"SF Mono",Menlo,Consolas,monospace;letter-spacing:-.045em;margin:4px 0;font-variant-numeric:tabular-nums}
.hc{font-size:15px;font-weight:600}
.hm{margin-top:18px}.hmb{height:8px;border-radius:5px;background:var(--short);overflow:hidden}.hmb i{display:block;height:100%;background:var(--long)}
.hml{display:flex;justify-content:space-between;font-size:13px;font-weight:600;margin-top:7px}.hmt{font-size:12px;color:var(--tx2);margin-top:6px}
.hr{position:relative;min-width:0;align-self:end}.hr svg{height:172px}
.pulse{position:absolute;right:-4px;width:10px;height:10px;margin-top:-5px;border-radius:50%;background:#4cc2ff;box-shadow:0 0 0 0 #4cc2ff99;animation:pl 2.2s infinite}
@keyframes pl{70%{box-shadow:0 0 0 12px #4cc2ff00}100%{box-shadow:0 0 0 0 #4cc2ff00}}
@media (prefers-reduced-motion:reduce){.pulse{animation:none}}
.hax{display:flex;justify-content:space-between;font-size:11px;color:var(--tx2);margin-top:4px}
@media (max-width:800px){.hero{grid-template-columns:minmax(0,1fr);padding:16px}.hp{font-size:42px}}

body{background-image:radial-gradient(900px 460px at 10% -10%,#3a22a066,transparent 70%),radial-gradient(700px 380px at 95% -5%,#1d3f9a55,transparent 70%),linear-gradient(#ffffff08 1px,transparent 1px),linear-gradient(90deg,#ffffff08 1px,transparent 1px);background-size:auto,auto,44px 44px,44px 44px}
tr.rule.on{box-shadow:inset 3px 0 0 #f2c14e}
button:focus-visible,select:focus-visible,input:focus-visible,summary:focus-visible{outline-color:#f2c14e}
.seg button.on{border-color:#5b8cff}
.live i{background:#5b8cff;box-shadow:0 0 0 3px #5b8cff44}
.dot.l1{border-color:var(--line)}.dot.l2{border-color:var(--line);background:var(--line)}.dot.l3{border-color:var(--line);background:var(--line);box-shadow:0 0 0 2px #5b8cff66}
.res.w{background:#f2c14e26;color:#f2c14e}.res.l{background:#b48cff26;color:#c4a8ff}.res.o{background:#5b8cff2e;color:#8fb0ff}
.vb.v0,.vb.v1{border-color:#6b4fd0;color:#c4a8ff}.vb.v3{border-color:#f2c14e;color:var(--tx)}
tr.tr.hl{background:#2a2350;outline:1px solid #f2c14e}
.hero{border:1px solid #4a3f8f;background:radial-gradient(120% 150% at 0% 0%,#231a5c 0%,#0b0d1f 62%);box-shadow:0 0 80px -30px #8b6cffcc,0 0 40px -26px #f2c14e88}
.hp{background:linear-gradient(180deg,#fff0bd,#f2c14e);-webkit-background-clip:text;background-clip:text;color:transparent}
.pulse{background:#f2c14e;animation:pl2 2.2s infinite}
@keyframes pl2{70%{box-shadow:0 0 0 12px #f2c14e00}100%{box-shadow:0 0 0 0 #f2c14e00}}
@media (prefers-reduced-motion:reduce){.pulse{animation:none}}
th .ar{color:#f2c14e}

/* v10: petrol-tuerkis, Gold und Violett als Akzente */
body{background-color:var(--bg);background-image:radial-gradient(1100px 560px at 6% -14%,#0f6f7a66,transparent 70%),radial-gradient(760px 420px at 102% -4%,#5b35c455,transparent 70%),radial-gradient(900px 480px at 55% 118%,#0b4f5a55,transparent 70%),linear-gradient(#25c9d30d 1px,transparent 1px),linear-gradient(90deg,#25c9d30d 1px,transparent 1px);background-size:auto,auto,auto,44px 44px,44px 44px}
h1,h2,.big{font-family:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif;font-weight:600;letter-spacing:.01em}
h1{font-size:28px;background:linear-gradient(90deg,#fff3cc,#e6c06a 55%,#c9a24d);-webkit-background-clip:text;background-clip:text;color:transparent;display:inline-block}
h2{font-size:18px;color:#f3e2b2}.big{font-size:21px;color:#f6e7bd}
.card,.warn,details.warn{border:1px solid #1b5560}
.card{background:linear-gradient(180deg,#0a2a34 0%,#071f28 55%,#061a22 100%);box-shadow:inset 0 1px 0 #e6c06a40,0 18px 50px -30px #000,0 0 40px -30px #25c9d3}
.warn{background:#061b23}
.kpi{background:linear-gradient(180deg,#0a2933,#071f28);border:1px solid #1b5560;box-shadow:inset 0 1px 0 #e6c06a22}
#sum .kpi b,.kpi b{color:#f4ecd4}
th{background:#0a2a34;color:#8fb8bc;border-bottom:1px solid #1f6a74}
th .ar{color:var(--gold)}
tr.rule:hover,tr.tr:hover{background:#0c3340}
tr.rule.on{background:#0e3842;box-shadow:inset 3px 0 0 var(--gold)}
button,select{background:#08252e;border-color:#1b5560}
.seg button.on{background:linear-gradient(180deg,#14606b,#0e4650);border-color:var(--gold);color:#fff6dc}
button:focus-visible,select:focus-visible,input:focus-visible,summary:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
.live i{background:#25c9d3;box-shadow:0 0 0 3px #25c9d344}
.dot.l1{border-color:var(--line)}.dot.l2{border-color:var(--line);background:var(--line)}.dot.l3{border-color:var(--gold);background:var(--gold);box-shadow:0 0 0 2px #e6c06a55}
.dir-l::before{content:"\25B2\00a0";font-size:.8em}.dir-s::before{content:"\25BC\00a0";font-size:.8em}
.res.w{background:#37e07f22;color:#4be98b}.res.l{background:#ff546822;color:#ff7a8a}.res.o{background:#9b7bff2a;color:#c3adff}
.vb.v0,.vb.v1{border-color:#6a4fd0;color:#c9b8ff;background:#9b7bff12}.vb.v3{border-color:var(--gold);color:var(--tx);background:#e6c06a12}
tr.tr.hl{background:#2a2160;outline:1px solid var(--gold)}
.hero{border:1px solid #2a6f78;background:radial-gradient(90% 140% at 0% 0%,#0f5560 0%,#07202a 55%,#0a0b2a 100%);box-shadow:inset 0 1px 0 #e6c06a55,0 0 90px -34px #25c9d3,0 0 70px -40px #7b55ff}
.hk{color:#a8d0d2;letter-spacing:.02em}
.hp{background:linear-gradient(180deg,#fff6d6 0%,#e6c06a 60%,#c9a24d 100%);-webkit-background-clip:text;background-clip:text;color:transparent}
.pulse{background:var(--gold);animation:pl4 2.2s infinite}
@keyframes pl4{70%{box-shadow:0 0 0 12px #e6c06a00}100%{box-shadow:0 0 0 0 #e6c06a00}}
@media (prefers-reduced-motion:reduce){.pulse{animation:none}}
.hmb{background:#ff5b6b}.hmb i{background:#37e07f}
.sumc .bar{opacity:.28}
details.warn summary{color:#f3e2b2}
.tl{max-height:380px}
#tip{background:#071f28;border-color:var(--gold)}
</style></head><body>
<header><h1>Strategie-Dashboard</h1><div class="sub" id="meta"></div></header>
<div class="warn">Paper-Trading: simulierte Trades auf gespeicherten Kursen. Kein echtes Geld, keine Anlageberatung. Bei vielen getesteten Regeln sieht immer eine durch Zufall gut aus.</div>
<details class="warn" id="help"><summary>So liest du diese Seite</summary><ul>
<li><b>Regel</b>: eine feste Handelsidee, die der Computer auf den gespeicherten Kursen durchspielt. Links wählst du eine aus, rechts siehst du ihre Trades.</li>
<li><b>Long / Short</b>: Long gewinnt, wenn der Kurs steigt. Short gewinnt, wenn er fällt. Long steht für ▲, Short für ▼.</li>
<li><b>Grün und Rot beim Ergebnis</b>: <b class="pos">Grün</b> heißt Gewinn oder Kurs steigt, <b class="neg">Rot</b> heißt Verlust oder Kurs fällt. Die Richtung zeigt der Pfeil vor dem Wort: <b class="dir-l">Long</b> und <b class="dir-s">Short</b>.</li>
<li><b>Stop und Ziel</b>: Der Stop ist die Verlustgrenze, das Ziel die Gewinnmarke (doppelt so weit weg wie der Stop). Was zuerst erreicht wird, beendet den Trade.</li>
<li><b>R</b>: dein Einsatz pro Trade. Ein Stop kostet -1 R, ein Ziel bringt etwa +2 R. Alles nach Gebühren. &quot;≈ x % Kurs&quot; ist dasselbe als Kursbewegung in Prozent, ohne Hebel.</li>
<li><b>Treffer</b>: Anteil der gewonnenen Trades. Allein sagt das wenig, wichtig ist die Summe in R.</li>
<li><b>Punkt vor der Regel</b>: Aussagekraft. Leer = unter 10 Trades (Zufall), türkiser Rand = 10 bis 29, türkis gefüllt = 30 bis 99, golden = ab 100.</li>
<li><b>Chart</b>: Violetter Pfeil = Einstieg. Goldener Strich mit Punkt = Weg bis zum Ausstieg. Klick auf eine Trade-Zeile markiert ihn im Chart.</li></ul></details>
<div id="sum"></div>
<main>
<div class="card" id="rules"><h2>Regeln</h2><div class="hint">Klick wählt eine Regel. Klick auf eine Spaltenüberschrift sortiert. Punkt = Aussagekraft.</div>
<div class="filter">
<span class="seg" id="segD"><button data-v="0" class="on">Long + Short</button><button data-v="1">Nur Long</button><button data-v="-1">Nur Short</button></span>
<label>Mindestens <select id="minN"><option value="0">0 Trades</option><option value="10">10 Trades</option><option value="30" selected>30 Trades</option><option value="100">100 Trades</option></select></label>
<label><input type="checkbox" id="opn"> nur Regeln, die gerade im Trade sind</label>
<label>Suche <input id="q" placeholder="z. B. RSI" style="font:inherit;color:var(--tx);background:var(--s1);border:1px solid var(--grid);border-radius:6px;padding:4px 8px"></label>
</div>
<table id="tab"><thead><tr><th data-k="name">Regel</th><th data-k="n">Trades</th><th data-k="w">Gew. / Verl.</th><th data-k="quote">Treffer</th><th data-k="avg">Ø R</th><th data-k="sum">Summe R</th></tr></thead><tbody></tbody></table><div class="mut" style="font-size:11px;margin-top:8px">R: ein Verlust ist -1, ein Gewinn etwa +2. Alle Werte nach Gebühren-Annahme. Abgeblendet und unten einsortiert: unter 10 Trades, das ist noch Zufall.</div></div>
<div class="card" id="det"></div>
</main>
<div id="tip"></div>
<script>
var D=__DATEN__;
var st={range:0,dir:0,minN:30,q:"",sort:"avg",asc:false,sel:null,hl:null,open:false};
var $=function(s){return document.querySelector(s)};
function fmt(t){return new Date(t*1000).toLocaleString("de-DE",{timeZone:"Europe/Berlin",day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"})}
function num(v,d){return v==null?"-":(v>0?"+":"")+v.toFixed(d==null?2:d)}
function cls(v){return v>0?"pos":v<0?"neg":"mut"}
function sub(r){var t=r.trades.filter(function(x){return !st.dir||x[1]==st.dir});return t}
function stats(t){var z=t.filter(function(x){return x[2]!=2}).sort(function(a,b){return a[0]-b[0]});var w=z.filter(function(x){return x[2]==1}).length;var sum=0,cur=0,pk=0,dd=0,sw=0,sl=0,mw=0,ml=0,dur=0,best=null,worst=null;
 var lg=z.filter(function(x){return x[1]==1}),sh=z.filter(function(x){return x[1]==-1});
 z.forEach(function(x){sum+=x[4];cur+=x[4];pk=Math.max(pk,cur);dd=Math.min(dd,cur-pk);dur+=x[3];if(best==null||x[4]>best)best=x[4];if(worst==null||x[4]<worst)worst=x[4];
  if(x[2]==1){sw++;sl=0}else{sl++;sw=0}mw=Math.max(mw,sw);ml=Math.max(ml,sl)});
 var wn=function(a){return a.filter(function(x){return x[2]==1}).length};
 return {all:t.length,n:z.length,w:w,l:z.length-w,o:t.length-z.length,quote:z.length?100*w/z.length:null,avg:z.length?sum/z.length:null,sum:z.length?sum:null,dd:dd,best:best,worst:worst,dur:z.length?dur/z.length:null,mw:mw,ml:ml,
  lg:lg.length,lgw:wn(lg),sh:sh.length,shw:wn(sh),opn:t.length-z.length}}
function rows(){var out=D.regeln.map(function(r){var t=sub(r);return {name:r.name,r:r,t:t,s:stats(t)}}).filter(function(o){return o.s.n>=st.minN&&o.name.toLowerCase().indexOf(st.q)>=0&&(!st.open||o.s.opn>0)});
 out.forEach(function(o){o.n=o.s.n;o.quote=o.s.quote;o.avg=o.s.avg;o.sum=o.s.sum;o.w=o.s.w;o.l=o.s.l});
 out.sort(function(a,b){if(st.sort!="name"&&st.sort!="n"){var ga=a.s.n>=10?1:0,gb=b.s.n>=10?1:0;if(ga!=gb)return gb-ga}var x=a[st.sort],y=b[st.sort];if(x==null)x=-1e9;if(y==null)y=-1e9;if(st.sort=="name")return st.asc?x.localeCompare(y):y.localeCompare(x);return st.asc?x-y:y-x});return out}
function lvl(n){return n>=100?3:n>=30?2:n>=10?1:0}
function dot(n){var l=lvl(n);return '<span class="dot l'+l+'" title="Aussagekraft: '+["zu wenig (unter 10 Trades)","gering (10 bis 29 Trades)","mittel (30 bis 99 Trades)","gut (ab 100 Trades)"][l]+'"></span>'}
function renderTab(){var o=rows(),h="";var mxs=Math.max.apply(null,[1].concat(o.map(function(x){return Math.abs(x.s.sum||0)})));
 if(!o.length)h='<tr><td colspan="6" class="mut" style="text-align:left">Keine Regel passt zu den Filtern. Mindestanzahl senken oder die Suche leeren.</td></tr>';
 o.forEach(function(x,i){var sm=x.s.sum;h+='<tr class="rule'+(st.sel==x.name?" on":"")+(x.s.n<10?" dim":"")+'" data-i="'+i+'"><td>'+dot(x.s.n)+x.name+(x.s.opn?'<span class="badge">'+x.s.opn+' offen</span>':"")+'</td><td>'+x.s.n+'</td><td><span class="pos">'+x.s.w+'</span> / <span class="neg">'+x.s.l+'</span></td><td>'+(x.s.quote==null?"-":x.s.quote.toFixed(0)+" %")+'</td><td class="'+cls(x.s.avg)+'">'+num(x.s.avg)+'</td><td class="sumc '+cls(sm)+'">'+(sm==null?"":'<span class="bar" style="width:'+Math.round(Math.abs(sm)/mxs*95)+'%;background:'+(sm>0?"var(--win)":"var(--loss)")+'"></span>')+'<i>'+num(sm,1)+'</i></td></tr>'});
 $("#tab tbody").innerHTML=h;window._rows=o;
 Array.prototype.forEach.call(document.querySelectorAll("th[data-k]"),function(th){if(!th.dataset.l)th.dataset.l=th.textContent;th.innerHTML=th.dataset.l+(th.dataset.k==st.sort?' <span class="ar">'+(st.asc?"▲":"▼")+'</span>':"")});
 Array.prototype.forEach.call(document.querySelectorAll("tr.rule"),function(tr){tr.onclick=function(){st.sel=window._rows[+tr.dataset.i].name;st.hl=null;renderTab();renderDet();if(innerWidth<=1100)$("#det").scrollIntoView({behavior:"smooth",block:"start"})}})}
function heroHTML(px,chg,nl,ns,us){var C=D.kerzen,n=Math.min(C.length,96),cs=C.slice(C.length-n),w=900,h=172,pt=16,pb=14,mn=1e12,mx=0;
 cs.forEach(function(c){mn=Math.min(mn,c[4]);mx=Math.max(mx,c[4])});var pad=(mx-mn)*.12||1;mn-=pad;mx+=pad;
 var X=function(i){return i/(n-1||1)*w},Y=function(v){return pt+(mx-v)/(mx-mn)*(h-pt-pb)};
 var d=cs.map(function(c,i){return(i?"L":"M")+X(i).toFixed(1)+" "+Y(c[4]).toFixed(1)}).join(""),ly=Y(cs[n-1][4]),tot=nl+ns,pl=tot?nl/tot*100:50;
 return '<div class="hero"><div><div class="hk">BTC-USDT, Kurs jetzt</div><div class="hp">'+Math.round(px).toLocaleString("de-DE")+'</div><div class="hc '+cls(chg)+'">'+(chg==null?"":(chg>=0?"▲ ":"▼ ")+num(chg,1)+" % in 24 Std")+'</div>'+
  (tot?'<div class="hm"><div class="hmb"><i style="width:'+pl+'%"></i></div><div class="hml"><span class="dir-l">'+nl+' Long</span><span class="dir-s">'+ns+' Short</span></div><div class="hmt">So stehen die offenen Trades aller Regeln. Zwischenstand zusammen <b class="'+cls(us)+'">'+num(us,1)+' R</b></div></div>':'<div class="hmt" style="margin-top:18px">Gerade ist kein Trade offen.</div>')+
  '</div><div class="hr"><svg viewBox="0 0 '+w+' '+h+'" preserveAspectRatio="none"><defs><linearGradient id="hg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#25c9d3" stop-opacity=".38"/><stop offset="1" stop-color="#7b55ff" stop-opacity="0"/></linearGradient><linearGradient id="hl" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#25c9d3"/><stop offset=".55" stop-color="#9b7bff"/><stop offset="1" stop-color="#e6c06a"/></linearGradient></defs><path d="'+d+'L'+w+' '+h+'L0 '+h+'Z" fill="url(#hg)"/><path d="'+d+'" fill="none" stroke="url(#hl)" stroke-width="2.4" vector-effect="non-scaling-stroke" stroke-linejoin="round"/></svg><span class="pulse" style="top:'+(ly/h*100)+'%"></span><div class="hax"><span>vor 24 Std</span><span>jetzt</span></div></div></div>'}
function renderSum(){var tot=0,opn=0,ok30=0,best=null;D.regeln.forEach(function(r){var s=stats(r.trades);tot+=s.n;opn+=s.opn;if(s.n>=30)ok30++;if(s.n>=10&&s.avg!=null&&(best==null||s.avg>best.a))best={n:r.name,a:s.avg,c:s.n}});
 var C=D.kerzen,last=C[C.length-1],px=last[4],t24=null;for(var i=C.length-1;i>=0;i--){if(C[i][0]<=last[0]-86400){t24=C[i][4];break}}var chg=t24?(px/t24-1)*100:null;
 var ot=[],nl=0,ns=0,us=0;D.regeln.forEach(function(r){r.trades.forEach(function(x){if(x[2]==2){var rk=x[6]?Math.abs(x[5]-x[6]):null,u=rk?x[1]*(px-x[5])/rk:null;ot.push({r:r.name,x:x,u:u});if(x[1]==1)nl++;else ns++;if(u!=null)us+=u}})});
 ot.sort(function(a,b){return b.x[0]-a.x[0]});
 var k=function(b,t,c){return '<div class="kpi"><b'+(c?' class="'+c+'"':"")+'>'+b+'</b><span>'+t+'</span></div>'};
 var h=heroHTML(px,chg,nl,ns,us)+'<div class="sg">'+k(D.regeln.length,"Regeln im Test")+k(tot,"abgeschlossene Trades (alle Regeln)")+k(opn,"Trades laufen gerade",opn?"pos":"")+k(best?best.n:"-",best?"beste Regel ab 10 Trades ("+num(best.a)+" R pro Trade)":"beste Regel ab 10 Trades")+'</div>';
 h+='<div class="vl">Datenbasis: OKX-Kurse aus Supabase, 15-Minuten-Kerzen, '+D.tage+' Tage. Gebühren-Annahme '+D.fee+' % pro Trade. '+(ok30?ok30+" von "+D.regeln.length+" Regeln haben mindestens 30 Trades.":"Noch keine Regel hat 30 Trades. Alle Ergebnisse sind vorläufig und können Zufall sein.")+'</div>';
 if(ot.length){h+='<details class="warn" id="openD" style="margin:10px 0 0"><summary><b>Gerade offene Trades ('+ot.length+')</b>: <span class="dir-l">'+nl+' Long</span>, <span class="dir-s">'+ns+' Short</span>. Wenn alle jetzt enden würden: <b class="'+cls(us)+'">'+num(us,1)+' R</b></summary><div class="tl" style="max-height:260px;margin-top:8px"><table><thead><tr><th>Regel</th><th>Richtung</th><th>Einstieg</th><th>Kurs Einstieg</th><th>Kurs jetzt</th><th>Stop</th><th>Ziel</th><th>jetzt in R</th></tr></thead><tbody>';
  ot.forEach(function(o,i){var x=o.x;h+='<tr class="tr" data-r="'+i+'"><td>'+o.r+'</td><td class="'+(x[1]==1?"dir-l":"dir-s")+'">'+(x[1]==1?"Long":"Short")+'</td><td>'+fmt(x[0])+'</td><td>'+x[5]+'</td><td>'+px+'</td><td>'+(x[6]||"-")+'</td><td>'+(x[7]||"-")+'</td><td class="'+cls(o.u)+'">'+num(o.u)+'</td></tr>'});
  h+='</tbody></table></div><div class="hint" style="margin:6px 0 0">Klick auf eine Zeile öffnet die Regel. "jetzt in R" ist der aktuelle Zwischenstand (Stop = -1, Ziel etwa +2), noch nicht abgeschlossen.</div></details>'}
 $("#sum").innerHTML=h;window._ot=ot;
 Array.prototype.forEach.call(document.querySelectorAll("#openD tr.tr"),function(tr){tr.onclick=function(){var o=window._ot[+tr.dataset.r];st.minN=0;$("#minN").value="0";st.dir=0;Array.prototype.forEach.call(document.querySelectorAll("#segD button"),function(b){b.classList.toggle("on",+b.dataset.v==0)});st.q="";$("#q").value="";st.open=false;$("#opn").checked=false;st.sel=o.r;st.hl=null;renderTab();renderDet();$("#det").scrollIntoView({behavior:"smooth",block:"start"})}})}
var W=760;
function sx(t,a,b,l,r){return l+(t-a)/(b-a||1)*(r-l)}
function eqChart(t){var z=t.filter(function(x){return x[2]!=2}).sort(function(a,b){return a[0]-b[0]});if(z.length<2)return '<div class="mut">Zu wenige abgeschlossene Trades für eine Kurve.</div>';
 var c=0,pts=[[z[0][0],0]];z.forEach(function(x){c+=x[4];pts.push([x[0],c])});window._eq=pts;
 var H=190,L=44,R=10,T=10,B=22,a=pts[0][0],b=pts[pts.length-1][0],mn=Math.min.apply(null,pts.map(function(p){return p[1]}).concat([0])),mx=Math.max.apply(null,pts.map(function(p){return p[1]}).concat([0]));
 if(mx==mn){mx+=1;mn-=1}var y=function(v){return T+(mx-v)/(mx-mn)*(H-T-B)};
 var g="";for(var i=0;i<=4;i++){var v=mn+(mx-mn)*i/4;g+='<line x1="'+L+'" x2="'+(W-R)+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="var(--grid)"/><text x="'+(L-6)+'" y="'+(y(v)+3)+'" text-anchor="end">'+v.toFixed(1)+'</text>'}
 g+='<line x1="'+L+'" x2="'+(W-R)+'" y1="'+y(0)+'" y2="'+y(0)+'" stroke="var(--tx2)" stroke-dasharray="3 3"/>';
 var d=pts.map(function(p,i){return(i?"L":"M")+sx(p[0],a,b,L,W-R).toFixed(1)+" "+y(p[1]).toFixed(1)}).join("");
 g+='<path d="'+d+'" fill="none" stroke="#e6c06a" stroke-width="2.2"/>';
 g+='<text x="'+L+'" y="'+(H-6)+'">'+fmt(a)+'</text><text x="'+(W-R)+'" y="'+(H-6)+'" text-anchor="end">'+fmt(b)+'</text>';
 return '<svg id="eq" viewBox="0 0 '+W+' '+H+'" data-l="'+L+'" data-r="'+R+'" data-a="'+a+'" data-b="'+b+'">'+g+'<line id="cx" y1="'+T+'" y2="'+(H-B)+'" stroke="var(--tx2)" display="none"/><rect x="'+L+'" y="0" width="'+(W-L-R)+'" height="'+H+'" fill="transparent" id="eqhit"/></svg>'}
function candleChart(t,hrs){var C=D.kerzen,end=C[C.length-1][0]+900,from=hrs?end-hrs*3600:C[0][0];var cs=C.filter(function(c){return c[0]>=from});if(!cs.length)return"";
 var nvis=t.filter(function(x){return x[0]>=from&&x[2]!=2}).length,lab=nvis<=14;window._nvis=nvis;var H=540,L=56,R=10,T=10,B=24,a=cs[0][0],b=end,mn=1e12,mx=0;cs.forEach(function(c){mn=Math.min(mn,c[3]);mx=Math.max(mx,c[2])});var pad=(mx-mn)*0.04||1;mn-=pad;mx+=pad;
 var y=function(v){return T+(mx-v)/(mx-mn)*(H-T-B)},g="";
 for(var i=0;i<=5;i++){var v=mn+(mx-mn)*i/5;g+='<line x1="'+L+'" x2="'+(W-R)+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="var(--grid)"/><text x="'+(L-6)+'" y="'+(y(v)+3)+'" text-anchor="end">'+Math.round(v)+'</text>'}
 for(var i=0;i<=5;i++){var tt=a+(b-a)*i/5;g+='<text x="'+sx(tt,a,b,L,W-R)+'" y="'+(H-6)+'" text-anchor="'+(i==0?"start":i==5?"end":"middle")+'">'+fmt(tt)+'</text>'}
 var cw=Math.max(1,(W-L-R)/cs.length*0.7);
 cs.forEach(function(c){var x=sx(c[0]+450,a,b,L,W-R),up=c[4]>=c[1],col=up?"var(--win)":"var(--loss)",top=y(Math.max(c[1],c[4])),bh=Math.max(1,Math.abs(y(c[1])-y(c[4])));
  g+='<line x1="'+x+'" x2="'+x+'" y1="'+y(c[2])+'" y2="'+y(c[3])+'" stroke="'+col+'"/><rect x="'+(x-cw/2)+'" y="'+top+'" width="'+cw+'" height="'+bh+'" fill="'+col+'"/>'});
 g+='<rect id="chit" x="'+L+'" y="'+T+'" width="'+(W-L-R)+'" height="'+(H-T-B)+'" fill="transparent"/>';
 t.forEach(function(x,i){if(x[0]<from)return;var cx=sx(x[0],a,b,L,W-R),cy=y(x[5]);
  if(x[2]!=2){var ex=Math.min(sx(x[0]+x[3]*60,a,b,L,W-R),W-R),ep=x[2]==1?x[7]:x[6];if(ep!=null){var ey=y(ep);
   g+='<line x1="'+cx+'" y1="'+cy+'" x2="'+ex+'" y2="'+ey+'" stroke="#e6c06a" stroke-width="1.6" marker-end="url(#ahg)" style="pointer-events:none"/>';
   g+='<circle class="mk" data-i="'+i+'" cx="'+ex+'" cy="'+ey+'" r="3.8" fill="#e6c06a" stroke="#0d1320" stroke-width="1.5" style="cursor:pointer"/>';
   if(lab)g+='<text x="'+ex+'" y="'+(ey+(ey>cy?15:-8))+'" text-anchor="middle" style="fill:'+(x[2]==1?"var(--win)":"var(--loss)")+';font-size:10px;font-weight:700;paint-order:stroke;stroke:#0d1320;stroke-width:3px;pointer-events:none">'+(x[2]==1?"Ziel":"Stop")+'</text>'}}
  var ay=cy+(x[1]==1?8:-8);
  var pt=[[0,-12],[10,0],[4,0],[4,12],[-4,12],[-4,0],[-10,0]].map(function(q){return (cx+q[0]*0.65)+","+(ay+(x[1]==1?q[1]:-q[1])*0.65)}).join(" ");
  g+='<polygon class="mk" data-i="'+i+'" points="'+pt+'" fill="#7b55ff" stroke="#f3e2b2" stroke-width="1.2" style="cursor:pointer"/>'});
 if(st.hl!=null&&t[st.hl]&&t[st.hl][0]>=from){var hx=t[st.hl];g+='<circle cx="'+sx(hx[0],a,b,L,W-R)+'" cy="'+y(hx[5])+'" r="15" fill="none" stroke="#e6c06a" stroke-width="2.5" style="pointer-events:none"/>'}
 return '<svg id="pr" viewBox="0 0 '+W+' '+H+'" data-l="'+L+'" data-r="'+R+'" data-a="'+a+'" data-b="'+b+'" data-from="'+from+'"><defs><marker id="ahg" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10z" fill="#e6c06a"/></marker></defs>'+g+'</svg>'}
function tip(e,h){var t=$("#tip");if(!h){t.style.display="none";return}t.innerHTML=h;t.style.display="block";t.style.left=Math.min(e.clientX+14,innerWidth-270)+"px";t.style.top=(e.clientY+14)+"px"}
function dur(m){return m==null?"-":m>=60?(m/60).toFixed(1)+" Std":Math.round(m)+" Min"}
function pctOf(x){if(x[4]==null||!x[6])return null;return x[4]*Math.abs(x[5]-x[6])/x[5]*100}
function verdict(n){return n<10?"Nur "+n+" abgeschlossene Trades: das ist noch reiner Zufall.":n<30?"Erst "+n+" Trades: noch kaum aussagekräftig. Ab 30, besser ab 100 Trades zählt das Ergebnis.":n<100?n+" Trades: mittlere Aussagekraft. Ab 100 wird es belastbarer.":n+" Trades: brauchbare Datenmenge, trotzdem keine Garantie für die Zukunft."}
function renderDet(){var el=$("#det");var o=(window._rows||[]).filter(function(x){return x.name==st.sel})[0];
 if(!o){el.innerHTML='<h2>Details</h2><div class="mut">Links eine Regel anklicken.</div>';return}
 var s=o.s,t=o.t.slice().sort(function(a,b){return a[0]-b[0]});window._t=t;var lv=lvl(s.n),sp=0;t.forEach(function(x){var p=pctOf(x);if(x[2]!=2&&p!=null)sp+=p});
 var h='<div class="dh"><h2 class="big">'+o.name+'</h2><div class="vb v'+lv+'"><span class="dot l'+lv+'"></span>'+verdict(s.n)+'</div></div>';
 h+='<div class="kpis"><div class="kpi"><b>'+s.all+'</b><span>Trades'+(s.o?' ('+s.o+' laufen noch)':'')+'</span></div><div class="kpi"><b class="pos">'+s.w+'</b><span>gewonnen (Ziel)</span></div><div class="kpi"><b class="neg">'+s.l+'</b><span>verloren (Stop)</span></div><div class="kpi"><b>'+(s.quote==null?"-":s.quote.toFixed(0)+" %")+'</b><span>Trefferquote</span></div><div class="kpi"><b class="'+cls(s.sum)+'">'+(s.sum==null?"-":num(s.sum,1)+" R")+'</b><span>Summe'+(s.sum==null?'':' (≈ '+num(sp,1)+' % Kurs)')+'</span></div></div>';
 h+='<div class="sh"><h2>BTC-USDT in 15-Minuten-Kerzen mit Ein- und Ausstiegen</h2><div class="seg" id="segR">'+[[0,"alles"],[48,"48 Std"],[24,"24 Std"],[12,"12 Std"]].map(function(r){return '<button data-v="'+r[0]+'"'+(st.range==r[0]?' class="on"':'')+'>'+r[1]+'</button>'}).join("")+'</div></div>'+candleChart(t,st.range)+
 '<div class="legend"><span>Kerzen: <b class="pos">grün</b> = gestiegen, <b class="neg">rot</b> = gefallen</span><span>Richtung: <b class="dir-l">Long</b> (grün), <b class="dir-s">Short</b> (rot)</span><span><b style="color:#a98bff">Violetter Pfeil</b> = Einstieg (oben Long, unten Short)</span><span><b style="color:#e6c06a">Goldener Strich mit Punkt</b> = Weg bis zum Ausstieg (Ziel oder Stop)</span><span>nur violetter Pfeil = läuft noch</span>'+(window._nvis>14?'<span class="mut">Beschriftung Ziel/Stop erscheint bei 24 oder 12 Std. Maus über einen Punkt zeigt Details.</span>':'')+'</div>';
 h+='<div class="sh"><h2>Alle Trades</h2><span class="mut" style="font-size:11px">Klick auf eine Zeile markiert den Trade im Chart</span></div><div class="tl"><table><thead><tr><th>Nr.</th><th>Einstieg</th><th>Richtung</th><th>Kurs</th><th>Stop</th><th>Ziel</th><th>Ausstieg</th><th>Ergebnis</th><th>R</th><th>% Kurs</th><th>Dauer</th></tr></thead><tbody>';
 for(var i=t.length-1;i>=0;i--){var x=t[i],pc=pctOf(x);h+='<tr class="tr'+(st.hl===i?" hl":"")+'" data-i="'+i+'"><td class="mut">'+(i+1)+'</td><td>'+fmt(x[0])+'</td><td class="'+(x[1]==1?"dir-l":"dir-s")+'">'+(x[1]==1?"Long":"Short")+'</td><td>'+x[5]+'</td><td>'+(x[6]||"-")+'</td><td>'+(x[7]||"-")+'</td><td>'+(x[2]==2?"-":fmt(x[0]+x[3]*60))+'</td><td><span class="res '+(x[2]==1?"w":x[2]==0?"l":"o")+'">'+(x[2]==1?"Gewonnen":x[2]==0?"Verloren":"läuft")+'</span></td><td class="'+cls(x[4])+'">'+num(x[4])+'</td><td class="'+cls(pc)+'">'+(pc==null?"-":num(pc))+'</td><td>'+dur(x[3])+'</td></tr>'}
 h+='</tbody></table></div>';
 h+='<div class="sec"><h2>Gewinnkurve (Summe in R, nach Gebühren)</h2>'+eqChart(t)+'</div>';
 if(s.n){h+='<div class="ana sec"><b>Zusammenfassung</b><ul>'+
 '<li>Long: '+s.lg+' Trades ('+s.lgw+' gewonnen, '+(s.lg-s.lgw)+' verloren). Short: '+s.sh+' Trades ('+s.shw+' gewonnen, '+(s.sh-s.shw)+' verloren).</li>'+
 '<li>Ø Ergebnis <b class="'+cls(s.avg)+'">'+num(s.avg)+' R</b> pro Trade. Bester Trade '+num(s.best)+' R, schlechtester '+num(s.worst)+' R.</li>'+
 '<li>Längste Gewinnserie '+s.mw+', längste Verlustserie '+s.ml+'. Größter Rückgang der Gewinnkurve '+s.dd.toFixed(1)+' R. Ø Dauer '+dur(s.dur)+'.</li></ul></div>'}
 el.innerHTML=h;
 Array.prototype.forEach.call(el.querySelectorAll("#segR button"),function(b){b.onclick=function(){st.range=+b.dataset.v;renderDet()}});
 Array.prototype.forEach.call(el.querySelectorAll(".mk"),function(m){var x=t[+m.dataset.i];var txt=function(){return "<b>"+(x[1]==1?"Long":"Short")+"</b> Einstieg "+fmt(x[0])+"<br>Kurs "+x[5]+(x[6]?"<br>Stop "+x[6]+" / Ziel "+x[7]:"")+"<br>"+(x[2]==1?"Gewonnen, Ausstieg "+fmt(x[0]+x[3]*60):x[2]==0?"Verloren, Ausstieg "+fmt(x[0]+x[3]*60):"noch offen")+(x[4]!=null?"<br>Ergebnis "+num(x[4])+" R":"")};
  m.onmousemove=function(e){tip(e,txt())};m.onmouseleave=function(e){tip(e,null)}});
 Array.prototype.forEach.call(el.querySelectorAll("tr.tr"),function(tr){tr.onclick=function(){var i=+tr.dataset.i,x=t[i];st.hl=(st.hl===i?null:i);var end=D.kerzen[D.kerzen.length-1][0]+900;if(st.hl!=null&&st.range&&x[0]<end-st.range*3600)st.range=0;renderDet();var pr=$("#pr");if(pr&&st.hl!=null)pr.scrollIntoView({behavior:"smooth",block:"nearest"})}});
 var ch=$("#chit");if(ch){ch.onmousemove=function(e){var sv=$("#pr"),r=sv.getBoundingClientRect(),k=W/r.width,px=(e.clientX-r.left)*k,L=+sv.dataset.l,R=+sv.dataset.r,a=+sv.dataset.a,b=+sv.dataset.b,tt=a+(px-L)/(W-L-R)*(b-a),bd=1e18,bc=null;
  D.kerzen.forEach(function(c){var d=Math.abs(c[0]+450-tt);if(d<bd){bd=d;bc=c}});if(bc)tip(e,"<b>"+fmt(bc[0])+"</b><br>Eröffnung "+bc[1]+"<br>Hoch "+bc[2]+"<br>Tief "+bc[3]+"<br>Schluss "+bc[4])};ch.onmouseleave=function(e){tip(e,null)}}
 var hit=$("#eqhit");if(hit){hit.onmousemove=function(e){var sv=$("#eq"),r=sv.getBoundingClientRect(),k=W/r.width,px=(e.clientX-r.left)*k,L=+sv.dataset.l,R=+sv.dataset.r,a=+sv.dataset.a,b=+sv.dataset.b,tt=a+(px-L)/(W-L-R)*(b-a),best=0,bd=1e18;
  window._eq.forEach(function(p,i){var d=Math.abs(p[0]-tt);if(d<bd){bd=d;best=i}});var p=window._eq[best],cx=sx(p[0],a,b,L,W-R);$("#cx").setAttribute("x1",cx);$("#cx").setAttribute("x2",cx);$("#cx").setAttribute("display","");
  tip(e,fmt(p[0])+"<br>Summe <b>"+num(p[1])+" R</b> nach "+best+" Trades")};hit.onmouseleave=function(e){$("#cx").setAttribute("display","none");tip(e,null)}}}
$("#meta").innerHTML='<span class="live"><i></i>Stand '+D.stand+' <span id="age"></span></span>Die Seite frischt sich in <b id="cd">5:00</b> selbst auf.';
var T0=Date.now();function tick(){var e=Math.floor((Date.now()-T0)/1000),r=Math.max(0,300-e);$("#cd").textContent=Math.floor(r/60)+":"+("0"+r%60).slice(-2);if(D.ts){var m=Math.round((Date.now()/1000-D.ts)/60),a=$("#age");a.textContent="(vor "+(m<1?"weniger als 1":m)+" Min berechnet)";a.className=m>45?"stale":"";if(m>45)a.textContent="(vor "+m+" Min berechnet, älter als erwartet)"}}
tick();setInterval(tick,1000);
Array.prototype.forEach.call(document.querySelectorAll("#segD button"),function(b){b.onclick=function(){st.dir=+b.dataset.v;Array.prototype.forEach.call(document.querySelectorAll("#segD button"),function(x){x.classList.toggle("on",x===b)});renderTab();renderDet()}});
$("#minN").onchange=function(){st.minN=+this.value;renderTab();renderDet()};$("#opn").onchange=function(){st.open=this.checked;renderTab();renderDet()};$("#q").oninput=function(){st.q=this.value.toLowerCase();renderTab();renderDet()};
Array.prototype.forEach.call(document.querySelectorAll("th[data-k]"),function(th){th.onclick=function(){var k=th.dataset.k;if(st.sort==k)st.asc=!st.asc;else{st.sort=k;st.asc=(k=="name")}renderTab()}});
try{var sv0=JSON.parse(sessionStorage.getItem("dash")||"null");if(sv0){st.sel=sv0.sel;st.range=sv0.range||0;st.dir=sv0.dir||0;st.q=sv0.q||"";st.minN=sv0.minN==null?30:sv0.minN;st.open=!!sv0.open;$("#opn").checked=st.open;$("#q").value=st.q;$("#minN").value=String(st.minN);Array.prototype.forEach.call(document.querySelectorAll("#segD button"),function(b){b.classList.toggle("on",+b.dataset.v==st.dir)})}}catch(e){}
if(!rows().length){st.minN=0;$("#minN").value="0";}
renderSum();renderTab();if(!st.sel&&window._rows&&window._rows.length){st.sel=window._rows[0].name;renderTab()}renderDet();
setInterval(function(){try{sessionStorage.setItem("dash",JSON.stringify({sel:st.sel,range:st.range,dir:st.dir,q:st.q,minN:st.minN,open:st.open}))}catch(e){}location.reload()},300000);
</script></body></html>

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


def webseite(alle, ticks, zeiten, k, tage):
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
    ordner = L.VAULT / "Lernen" / "Auswertung"; ordner.mkdir(parents=True, exist_ok=True)
    (ordner / "Strategie-Dashboard.html").write_text(HTML.replace("__DATEN__", json.dumps(daten, separators=(",", ":"))), encoding="utf-8")
    note = ["---", "tags: [lernen, strategie-labor]", "---", "# Strategie-Dashboard", "",
            "Teil von [[Strategie-Vergleich]] - [[Lehrplan Trading]]", "",
            "Alle getesteten Regeln mit jedem einzelnen Paper-Trade, Gewinnkurve und Kurschart. Keine echten Trades, keine Anlageberatung.", "",
            "**Oeffnen:** Datei `Strategie-Dashboard.html` im Ordner `Lernen/Auswertung` per Doppelklick im Finder starten (oeffnet im Browser). "
            "Sie wird jede Nacht um 00:50 neu geschrieben.", "",
            "<iframe src=\"Strategie-Dashboard.html\" style=\"width:100%;height:85vh;border:0\"></iframe>", ""]
    (ordner / "Strategie-Dashboard.md").write_text("\n".join(note), encoding="utf-8")


def main():
    ticks = L.lade_ticks()
    if len(ticks) < 24 * 60:
        print("Zu wenig Kurse (%d)." % len(ticks)); return
    zeiten = [t for t, _ in ticks]
    k = kerzen(ticks)
    d = vorbereiten(k)
    alle = []
    ns = L.lade_wachter()
    for mind in (1.0, 4.0):
        alle.append(("Waechter aktuell (Mindestgewinn %.0f %%)" % mind, L.backtest(ns, ticks, mind)))
    for name, regel in STRATEGIEN:
        try:
            alle.append((name, teste(k, ticks, zeiten, regel, d=d)))
        except Exception as e:                       # eine kaputte Regel darf die anderen nicht stoppen
            print("Regel uebersprungen: %s (%s)" % (name, e))
    zeilen = [(n, L.statistik(t)) for n, t in alle]
    ausstiege = []
    for name, regel in AUSSTIEG_REGELN:
        for st, zi in AUSSTIEGE:
            ausstiege.append((name, st, zi, L.statistik(teste(k, ticks, zeiten, regel, stop_atr=st, ziel_atr=zi, d=d))))
    tage = (zeiten[-1] - zeiten[0]) / 86400.0
    schreiben(zeilen, ausstiege, tage, len(k))
    try:
        webseite(alle, ticks, zeiten, k, tage)
    except Exception as e:
        print("Dashboard nicht geschrieben: %s" % e)
    print("Strategie-Vergleich + Dashboard geschrieben (%d Regeln, %d Ausstiegs-Tests, %d Kerzen)." % (len(zeilen), len(ausstiege), len(k)))


if __name__ == "__main__":
    main()
