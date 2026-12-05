"""Fehler-Lernen fuer das Strategie-Labor (nur Paper Trading, keine Anlageberatung).

Grundsatz: Jede Strategie behaelt IHRE Einstiegsregel unveraendert. Das Lernen darf nur Signale STREICHEN
(wenn ein wiederkehrendes Fehler-Muster erkannt ist), niemals neue erzeugen oder die Regel umbauen.
Es wird ehrlich geprueft (Walk-forward): Ein Signal zum Zeitpunkt T nutzt nur Trades, die vor T beendet waren.
Die Original-Strategie laeuft zum Vergleich daneben weiter. Hilft das Lernen nicht, sieht man es in der Tabelle.
Auch die Zufalls-Kontrollgruppe lernt mit: Bringt Lernen dort genauso viel, ist es Zufall."""
import bisect
from datetime import datetime, timezone

MIN_N = 10            # so viele Trades muss ein Muster mindestens haben, bevor es als Fehler zaehlt
MIN_Z = 1.64          # Stop-Quote muss deutlich (etwa 95 % einseitig) ueber dem Rest liegen
MIN_ABSTAND = 0.15    # und mindestens 15 Prozentpunkte
MAX_R = -0.25         # Ø Ergebnis im Muster (in R, nach Gebuehren) muss klar negativ sein
MAX_FILTER = 2        # hoechstens zwei Filter je Strategie
MIN_REST = 0.40       # es muessen mindestens 40 % der Signale uebrig bleiben (Strategie nicht abschalten)


def merkmale(d, i, richtung, E):
    """Umstaende beim Einstieg. Nur Vergangenheit, kein Blick in die Zukunft."""
    c, a = d["c"], d["atr"]
    m = {"Richtung": richtung}
    e200 = E(d, 200)[i]
    m["Trend (EMA 200)"] = "mit dem Trend" if ((c[i] > e200) == (richtung == "LONG")) else "gegen den Trend"
    vor = [a[j] / c[j] for j in range(max(0, i - 96), i + 1) if c[j]]
    med = sorted(vor)[len(vor) // 2] if vor else 0
    r = a[i] / c[i] / med if med else 1.0
    m["Schwankung"] = "hoch" if r > 1.5 else "niedrig" if r < 0.7 else "normal"
    h = datetime.fromtimestamp(d["t"][i], timezone.utc).hour
    m["Tageszeit"] = "Asien/Nacht" if (h >= 21 or h < 7) else "Europa" if h < 13 else "US"
    m["Wochenende"] = "ja" if datetime.fromtimestamp(d["t"][i], timezone.utc).weekday() >= 5 else "nein"
    if i >= 4 and a[i]:
        lauf = (c[i] - c[i - 4]) * (1 if richtung == "LONG" else -1)
        m["Einstieg nach Lauf"] = "ja (spaet)" if lauf > 2 * a[i] else "nein"
    else:
        m["Einstieg nach Lauf"] = "nein"
    rs = d["rsi"][i]
    m["RSI-Lage"] = ("Long bei hohem RSI" if richtung == "LONG" and rs > 65 else
                     "Short bei tiefem RSI" if richtung == "SHORT" and rs < 35 else "neutral")
    return m


def r_wert(x, fee):
    return (x["rr"] if x["ergebnis"] == "Ziel" else -1.0) - fee / x["risiko_pct"]


def _z(sb, nb, sr, nr):
    p = (sb + sr) / float(nb + nr)
    if p <= 0 or p >= 1 or nb == 0 or nr == 0:
        return 0.0
    se = (p * (1 - p) * (1.0 / nb + 1.0 / nr)) ** 0.5
    return ((sb / float(nb)) - (sr / float(nr))) / se if se else 0.0


def lerne_filter(hist, fee):
    """hist: beendete Trades mit 'm' (Merkmale). Gibt bis zu MAX_FILTER Fehler-Muster zurueck."""
    n = len(hist)
    if n < 2 * MIN_N:
        return []
    kand = {}
    for x in hist:
        for k, v in x["m"].items():
            kand.setdefault((k, v), []).append(x)
    ergebnis = []
    for (k, v), gr in kand.items():
        nb = len(gr)
        rest = [x for x in hist if x["m"].get(k) != v]
        nr = len(rest)
        if nb < MIN_N or nr < MIN_N or nr < MIN_REST * n:
            continue
        sb = sum(1 for x in gr if x["ergebnis"] == "Stop"); sr = sum(1 for x in rest if x["ergebnis"] == "Stop")
        rb = sum(r_wert(x, fee) for x in gr) / nb; rr_ = sum(r_wert(x, fee) for x in rest) / nr
        abst = sb / float(nb) - sr / float(nr)
        z = _z(sb, nb, sr, nr)
        if rb <= MAX_R and abst >= MIN_ABSTAND and z >= MIN_Z and rr_ > rb:
            ergebnis.append(dict(merkmal=k, wert=v, n=nb, stop_quote=100.0 * sb / nb, rest_quote=100.0 * sr / nr, r=rb, z=z))
    ergebnis.sort(key=lambda e: -e["z"])
    gewaehlt = []
    for e in ergebnis:
        if len(gewaehlt) >= MAX_FILTER:
            break
        if any(g["merkmal"] == e["merkmal"] for g in gewaehlt):
            continue            # pro Merkmal nur ein Filter
        gewaehlt.append(e)
    return gewaehlt


def diagnose(x, best_pct, schlecht_pct, ziel_pct):
    """Erklaert in einem Wort, wie ein Stop-Trade verloren ging."""
    if x["minuten"] <= 45 and best_pct < 0.15 * ziel_pct:
        return "sofort gegen uns (kein echter Anlauf)"
    if best_pct >= 0.6 * ziel_pct:
        return "war schon nah am Ziel, dann Umkehr"
    if x["m"].get("Trend (EMA 200)") == "gegen den Trend":
        return "gegen den Trend eingestiegen"
    if x["m"].get("Einstieg nach Lauf") == "ja (spaet)":
        return "zu spaet nach einem Lauf eingestiegen"
    return "normaler Verlust"


def lerne(name, regel, d, k, ticks, zeiten, teste, E, ausgang, fee, stop_atr, ziel_atr, start=60):
    """Fuehrt fuer eine Strategie Fehler-Analyse und Walk-forward-Lernen aus.
    teste(...) und ausgang(...) kommen aus dem Labor. Gibt ein Dict fuer Dashboard und Obsidian zurueck."""
    basis = teste(k, ticks, zeiten, regel, d=d, start=start)
    pos = {t: i for i, t in enumerate(d["t"])}
    hist, ends = [], []
    for x in basis:
        i = pos.get(x["t"])
        if i is None:
            continue
        x = dict(x); x["m"] = merkmale(d, i, x["richtung"], E); x["i"] = i
        x["ende"] = x["t"] + max(x["minuten"], 15) * 60
        hist.append(x); ends.append(x["ende"])
    fertig = [x for x in hist if x["ergebnis"] != "offen"]
    fertig_ends = [x["ende"] for x in fertig]

    cache = {}

    def filter_bei(T):
        h = bisect.bisect_right(fertig_ends, T)
        if h not in cache:
            cache[h] = lerne_filter(fertig[:h], fee)
        return cache[h]

    def gelernt(dd, i):
        r = regel(dd, i)                      # die Regel entscheidet IMMER zuerst und allein
        if r is None:
            return None
        m = merkmale(dd, i, r, E)
        for f in filter_bei(dd["t"][i]):
            if m.get(f["merkmal"]) == f["wert"]:
                return None                   # nur streichen, nie etwas hinzufuegen oder aendern
        return r

    lern_trades = teste(k, ticks, zeiten, gelernt, d=d, start=start)
    # Fehler-Analyse der Stop-Trades
    arten, beispiele = {}, []
    for x in fertig:
        if x["ergebnis"] != "Stop":
            continue
        ziel_pct = 100 * ziel_atr * d["atr"][x["i"]] / d["c"][x["i"]]
        _, _, best, schlecht = ausgang(ticks, zeiten, x["t"], x["richtung"], x["stop"], x["ziel"])
        a = diagnose(x, best, schlecht, ziel_pct)
        arten[a] = arten.get(a, 0) + 1
        beispiele.append([int(x["t"]), x["richtung"], a, x["minuten"], round(best, 2)])
    return dict(name=name, basis=basis, lern=lern_trades, filter=filter_bei(10 ** 12), arten=arten,
                beispiele=beispiele[-5:], stops=sum(arten.values()))
