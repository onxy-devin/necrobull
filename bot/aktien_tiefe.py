"""Gruendliche Pruefung jeder Aktie: Kennzahlen aus dem Kurs, Firmenzahlen, rund 30 einzelne Pruefpunkte, sechs Noten und Erfahrungswerte.

Alles hier ist gerechnet, nichts geraten. Die KI bekommt genau diese Ergebnisse und darf keine anderen Zahlen nennen.
Die Erfahrungswerte (bot/aktien/erfahrung.json) sagen, was seit 2022 aus US-Aktien in aehnlicher Lage wurde. Keine Anlageberatung."""
import bisect, contextlib, json, math
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

BERLIN = ZoneInfo("Europe/Berlin")
TAG = 86400
TAGE = (5, 10, 15, 21, 42, 63, 84, 105, 126, 147, 168, 189, 210, 231, 252)      # Haltedauer in Handelstagen: 1, 2, 3 Wochen, dann 1 bis 12 Monate
KAL = (7, 14, 21, 30, 61, 91, 122, 152, 183, 213, 243, 274, 304, 335, 365)       # dasselbe in Kalendertagen
DAUER = ("1 Woche", "2 Wochen", "3 Wochen", "1 Monat") + tuple("%d Monate" % m for m in range(2, 13))
DAUERN = ("1 Woche", "2 Wochen", "3 Wochen", "1 Monat") + tuple("%d Monaten" % m for m in range(2, 13))     # "nach 2 Monaten"
KURZ = 75                                             # der kleine Ruecksetzer half im Test nur bis zu 2 Monaten Haltedauer


# ================================================================ Texte
def eu(v, n=0): return ("{:,.%df}" % n).format(abs(v)).replace(",", "X").replace(".", ",").replace("X", ".")
def pz(v, n=0): return ("+" if v > 0.5 * 10 ** -n else "−" if v < -0.5 * 10 ** -n else "") + eu(v, n) + " %"
def geld(v, cur="€"):
    a = abs(v); s = "−" if v < 0 else ""
    return s + (eu(a / 1e9, 1 if a < 1e11 else 0) + " Mrd. " if a >= 1e9 else eu(a / 1e6, 0 if a >= 1e7 else 1) + " Mio. " if a >= 5e4 else eu(a) + " ") + cur
MON = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
def tagtext(t): d = datetime.fromtimestamp(t, BERLIN); return "%d. %s" % (d.day, MON[d.month - 1])
def tagjahr(t): d = datetime.fromtimestamp(t, BERLIN); return "%d. %s %d" % (d.day, MON[d.month - 1], d.year)
def ndatum(n): d = date(1970, 1, 1) + timedelta(days=n); return "%d. %s" % (d.day, MON[d.month - 1])
def viertel(p): return max(1, min(99, int(round(100 * p))))
def mal(n, eins, viele): return "%s %s" % (eu(n), eins if n == 1 else viele)


# ================================================================ Kennzahlen aus der Kursreihe
def streu(x): m = sum(x) / len(x); return math.sqrt(max(0.0, sum((y - m) ** 2 for y in x) / len(x)))


def kennzahlen(c):
    """Trend je Schwankung (12 und 6 Monate, ohne den letzten Monat), Veraenderungen, Abstand zu den Linien, Rueckschlaege. None, wenn zu kurz."""
    n = len(c)
    if n < 22: return None
    g = lambda k: c[-1] / c[-1 - k] - 1 if n > k else None
    r = [c[i] / c[i - 1] - 1 for i in range(max(1, n - 250), n)]; j = c[-252:]; hoch, rueck = j[0], 0.0
    for y in j:
        if y > hoch: hoch = y
        elif y / hoch - 1 < rueck: rueck = y / hoch - 1
    w = [c[-1 - 5 * i] / c[-6 - 5 * i] - 1 for i in range(26)] if n >= 132 else None; ti = min(range(len(r)), key=lambda i: r[i])
    k = {"v20": streu(r[-20:]), "r5": g(5), "r21": g(21), "r63": g(63), "r126": g(126), "r252": g(250), "s50": c[-1] / (sum(c[-50:]) / 50) - 1 if n >= 50 else None, "hoch": c[-1] / max(c[-250:]) - 1, "a": None, "b": None, "v250": None, "s200": None,
         "va": streu(r) if len(r) >= 60 else None, "rueck": rueck if n >= 132 else None, "wo": sum(1 for y in w if y > 0) if w else None, "tief": r[ti], "tiefi": len(r) - 1 - ti}
    if n >= 252:
        v = streu(r); k["v250"] = v; k["s200"] = c[-1] / (sum(c[-200:]) / 200) - 1
        if v > 0: k["a"], k["b"] = (c[-22] / c[-251] - 1) / v, (c[-22] / c[-127] - 1) / v
    k["klebt"] = k["v20"] <= 0.0045 or (k["v20"] < 0.007 and max(r) > 0.12)              # Uebernahme laeuft: der Kurs klebt am Angebot
    return k


def groesse(kap):
    """g ab 10 Mrd., m ab 2 Mrd., k ab 300 Mio., w darunter oder unbekannt. Negative Zahlen sind Groessenklassen aus der Firmenliste."""
    if not kap: return "w"
    if kap < 0: return {-3: "g", -2: "g", -1: "m", -4: "k"}.get(int(kap), "w")
    return "g" if kap >= 10 else "m" if kap >= 2 else "k" if kap >= 0.3 else "w"


GTEXT = {"g": "große Firma", "m": "mittlere Firma", "k": "kleine Firma", "w": "sehr kleine Firma"}
def kaptext(kap, usd): return geld(kap * 1e9 / usd) if kap and kap > 0 else {-3: "über 200 Mrd. €", -2: "über 10 Mrd. €", -1: "2 bis 10 Mrd. €", -4: "300 Mio. bis 2 Mrd. €", -5: "50 bis 300 Mio. €", -6: "unter 50 Mio. €"}.get(int(kap) if kap else 0, "unbekannt")


# ================================================================ Ein Fehler bei einer Aktie darf nicht den ganzen Lauf umwerfen
class Kaputt(Exception):
    """Diese Aktien lassen sich nicht rechnen. l = [(Kuerzel, Grund)]"""
    def __init__(s, l): super().__init__("; ".join("%s (%s)" % q for q in l[:6]) + (" und %d weitere" % (len(l) - 6) if len(l) > 6 else "")); s.l = l


@contextlib.contextmanager
def einzeln(sym, fehl):
    """Merkt sich den Fehler und macht mit der naechsten Aktie weiter. Danach wirft der Aufrufer Kaputt(fehl)."""
    try: yield
    except Exception as e: fehl.append((sym, "%s: %s" % (type(e).__name__, str(e)[:80])))


# ================================================================ Erfahrungswerte: was wurde aus Aktien in aehnlicher Lage?
WILD = 0.3          # mehr als 30 % an einem normalen Tag: Das sind Pfennigaktien oder kaputte Kurse, daraus laesst sich nichts ableiten
def _proz(x): return round(100 * (math.exp(min(x, 2.4)) - 1), 1)          # hoechstens rund +1.000 %, sonst wird die Zahl unsinnig gross


def lade_erfahrung(ort): return json.loads((Path(ort) / "erfahrung.json").read_text(encoding="utf-8"))


def erfahrung(E, pa, pb, v, gr):
    """Je Haltedauer [schlechteste 10 %, unteres Viertel, Mitte, oberes Viertel, beste 10 %, im Plus von 100, Faelle]. Die ersten fuenf in Prozent, passend zur Schwankung dieser Aktie."""
    if pa is None or not v or v > WILD: return None
    tr = bisect.bisect_right(E["grenzen"], (pa + pb) / 2) - 1; vk = 0 if v <= E["schwankung"][0] else 1 if v <= E["schwankung"][1] else 2
    return [[_proz(z * v * math.sqrt(h)) for z in w[:5]] + [w[5], w[6]] for h, w in zip(E["tage"], E["t"]["gmkw".index(gr)][vk][max(0, tr)])]


def schwankband(v):
    """Fuer Fonds, Rohstoffe und Muenzen gibt es keine Erfahrungswerte. Hier zaehlt nur die eigene Schwankung (Normalverteilung, Mitte 0)."""
    return [[_proz(z * v * math.sqrt(h)) for z in (-1.28, -0.67, 0, 0.67, 1.28)] + [None, 0] for h in TAGE] if v and v <= WILD else None


# ================================================================ Firmenzahlen in eine Form bringen (alles in Euro)
def _tage(s): return (date.fromisoformat(s) - date(1970, 1, 1)).days


def _vorjahr(L):
    """Letzter Wert und der Wert ein Jahr davor."""
    a, b = L[-1]; t = _tage(a); v = [y for x, y in L[:-1] if abs(t - _tage(x) - 365) <= 25]; return a, b, v[0] if v else None


def zahlen(z, fx, sec=None, dv=None, kap=None):
    """Aus den Rohwerten von Yahoo (oder der SEC): letzter Zeitraum gegen denselben ein Jahr davor, Marge, freies Geld, Schulden, Bewertung.
    kap = Boersenwert von heute in Euro. dv = (Dividenden, heutiger Tag, Kurs) oder None, wenn wir die Dividenden noch nicht kennen."""
    z = z or {}; o = {}; rate = 1 / fx[z["w"]] if z.get("w") in fx else None
    def paar(k):
        q, j = z.get(k) or [], z.get("j" + k) or []
        if q and j and _tage(j[-1][0]) - _tage(q[-1][0]) > 100: q = []
        if q:
            a, b, v = _vorjahr(q); g = _tage(q[-1][0]) - _tage(q[-2][0]) if len(q) > 1 else 91
            return a, b, v, "h" if 150 < g < 220 else "q" if g < 150 else "j"
        if j: a, b, v = _vorjahr(j); return a, b, v, "j"
        return None
    u, g = paar("u"), paar("g"); sb = ((sec or {}).get("u") or (sec or {}).get("g") or [None])[0]; yb = (u or g or [None])[0]
    if sb and yb and sec.get("g") and (_tage(sb) - _tage(yb) > 45 or not (u and g) and sec.get("u") and _tage(sb) >= _tage(yb) - 20): u = g = None          # die Boersenaufsicht hat schon das naechste Quartal oder ist vollstaendiger
    if u or g:
        o["bis"], o["art"], o["q"] = (u or g)[0], (u or g)[3], "Yahoo Finance"
        for n, p in (("u", u), ("g", g)):
            if p and p[0] == o["bis"]:
                if rate: o[n] = [float("%.4g" % (p[1] * rate)), None if p[2] is None else float("%.4g" % (p[2] * rate))]
                if p[2]: o[n + "w"] = round(100 * (p[1] / p[2] - 1), 1) if p[2] > 0 else None
        if u and g and u[0] == g[0] and u[1] > 0 and g[1] <= u[1]: o["marge"] = round(100 * g[1] / u[1], 1)
        if g and rate and "g" not in o and 0 < _tage(o["bis"]) - _tage(g[0]) < 200: o["ga"], o["gab"], o["gaa"] = [float("%.4g" % (g[1] * rate)), None if g[2] is None else float("%.4g" % (g[2] * rate))], g[0], g[3]          # neuester Umsatz ist da, der Gewinn dazu noch nicht: den aus dem Quartal davor mit seinem Datum merken
        q = z.get("u") or []
        if len(q) >= 6:                                                   # Wachstum im Quartal davor, um zu sehen, ob es schneller oder langsamer wird
            a, b, v = _vorjahr(q[:-1]); o["uw0"] = round(100 * (b / v - 1), 1) if v and v > 0 else None
    elif sec and (sec.get("u") or sec.get("g")):
        r = 1 / fx["USD"]; o["bis"], o["art"], o["q"] = (sec.get("u") or sec["g"])[0], "q", "US-Börsenaufsicht SEC" + (" und Yahoo Finance" if z.get("f") or z.get("e") else "")
        for n in "ug":
            p = sec.get(n)
            if p and p[0] == o["bis"]: o[n] = [float("%.4g" % (p[1] * r)), None if p[2] is None else float("%.4g" % (p[2] * r))]; o[n + "w"] = round(100 * (p[1] / p[2] - 1), 1) if p[2] and p[2] > 0 else None
        if o.get("u") and o.get("g") and o["u"][0] > 0: o["marge"] = round(100 * o["g"][0] / o["u"][0], 1)
    f, ju = z.get("f") or [], z.get("ju") or []
    if rate:
        if len(f) >= 4 and _tage(f[-1][0]) - _tage(f[-4][0]) < 300: o["f"] = float("%.4g" % (rate * sum(b for _, b in f[-4:])))
        elif z.get("jf"): o["f"] = float("%.4g" % (rate * z["jf"][-1][1]))
        for k, n in (("s", "schuld"), ("c", "kasse"), ("e", "eigen")):
            if z.get(k): o[n] = float("%.4g" % (rate * z[k][-1][1]))
        if len(ju) >= 3: o["jahre"] = [[a[:4], float("%.4g" % (rate * b)), next((float("%.4g" % (rate * y)) for x, y in z.get("jg") or [] if x == a), None)] for a, b in ju]
    n = z.get("n") or z.get("jn") or []
    if len(n) >= 2:
        a, b, v = _vorjahr(n)
        if v and 0.3 < b / v < 3.5: o["mehr"] = round(100 * (b / v - 1), 1)
    if kap and rate:                                                      # Bewertung: Boersenwert von heute durch die letzten zwoelf Monate
        def jahr(k):
            q, j = z.get(k) or [], z.get("j" + k) or []
            if len(q) >= 4 and 240 < _tage(q[-1][0]) - _tage(q[-4][0]) < 310: return rate * sum(b for _, b in q[-4:])
            return rate * j[-1][1] if j else None
        for n, w in (("kgv", jahr("g")), ("kuv", jahr("u")), ("kbv", o.get("eigen"))):
            if w and w > 0 and 0.01 < kap / w < 5000: o[n] = float("%.3g" % (kap / w))
    if dv and dv[2]: s = sum(b for a, b in dv[0] if a > dv[1] - 372); o["div"] = round(100 * s / dv[2], 1) if s < 0.4 * dv[2] else None          # 0 heisst: in den letzten 12 Monaten keine
    return {k: v for k, v in o.items() if v is not None}


def wannz(z): m = MON[int(z["bis"].split("-")[1]) - 1]; return {"q": "im Quartal bis Ende %s", "h": "im Halbjahr bis Ende %s", "j": "im Jahr bis Ende %s"}[z["art"]] % m


# ================================================================ Vergleichswerte: was ist in der Branche normal?
def vergleich(X, genug):
    """Medianwerte je Branche und sortierte Reihen fuer die Noten."""
    def median(L): L = sorted(L); return L[len(L) // 2]
    je, V = {}, {"v": [], "w": [], "m": [], "br": {}}
    for s in genug:
        x = X[s]; z = x["zahlen"]; V["v"].append(x["z"]["v250"])
        if z.get("uw") is not None: V["w"].append(z["uw"])
        if z.get("marge") is not None: V["m"].append(z["marge"])
        for k in ("kgv", "kuv", "marge", "uw"):
            if z.get(k) is not None: je.setdefault((x["f"].br, k), []).append(z[k])
    for (b, k), L in je.items():
        if len(L) >= 6: V["br"].setdefault(b, {})[k] = median(L)
    for k in "vwm": V[k].sort()
    V["markt"] = sum(X[s]["z"]["r126"] for s in genug) / len(genug) if genug else 0; return V


def _rang(L, v): return bisect.bisect_left(L, v) / len(L) if len(L) >= 30 else None


# ================================================================ Die Pruefpunkte
FINANZ = {"Banken", "Versicherungen", "Börsen und Vermögensverwalter", "Kredite und Karten", "Baukredite", "Immobilienkredite", "Mischkonzerne"}      # Schulden und Marge haben hier eine andere Bedeutung


def pruefe(x, jetzt, V, usd):
    """Rund 30 Punkte: [Gruppe, Stand (1 gut, 0 unauffaellig, -1 schlecht, None ohne Daten), Text, 1 = im Test geprueft, ab welchem Tag er gilt (negativ: nur bis zu so vielen Tagen)]."""
    P, k, z, f, fremd = [], x["z"], x["zahlen"], x["f"], x["fremd"]; p = lambda g, st, t, test=0, tag=1: P.append([g, st, t, test, tag]); g = lambda n: 100 * k[n]; b = x.get("branche"); vb = V["br"].get(f.br, {})
    if k["klebt"] and not fremd: p("Trend", -1, "Der Kurs bewegt sich fast nicht mehr. Meist heißt das: Die Firma wird gerade übernommen, dann ist kaum noch Luft nach oben.", 1)
    # ---- Trend
    if k["a"] is None:
        p("Trend", -1, "Die Aktie ist noch kein ganzes Jahr an der Börse. Die Regel kann sie noch nicht beurteilen." if not fremd else "Es gibt noch kein ganzes Jahr an Kursen.", 1); [p("Trend", None, t) for t in ("Trend in 12 Monaten", "Trend in 6 Monaten", "Schnitt der letzten 200 Tage")]
    else:
        pa, pb = x.get("pa"), x.get("pb")
        if k["r252"] > 0.1 and (fremd or pa >= 0.6): p("Trend", 1, "Starker Aufwärtstrend: %s in 12 Monaten.%s" % (pz(g("r252")), "" if fremd else " Gemessen am Auf und Ab ist das besser als bei %d von 100 Aktien." % viertel(pa)), 0 if fremd else 1)
        elif k["r252"] <= 0: p("Trend", -1, "Kein Aufwärtstrend: %s in 12 Monaten." % pz(g("r252")), 0 if fremd else 1)
        else: p("Trend", 0, "12 Monate: %s, das ist Mittelmaß." % pz(g("r252")))
        if k["r126"] > 0.08 and (fremd or pb >= 0.6): p("Trend", 1, "Der Trend lebt noch: %s in den letzten 6 Monaten." % pz(g("r126")), 0 if fremd else 1)
        elif k["r126"] < -0.05: p("Trend", -1, "In den letzten 6 Monaten ging es abwärts: %s." % pz(g("r126")))
        else: p("Trend", 0, "6 Monate: %s, nichts Besonderes." % pz(g("r126")))
        if k["s200"] <= 0: p("Trend", -1, "Der Kurs liegt %s %% unter seinem Schnitt der letzten 200 Tage. Der große Trend zeigt nach unten." % eu(g("s200")), 0 if fremd else 1)
        elif k["s200"] > 0.45: p("Trend", -1, "Schon weit gelaufen: %s %% über dem Schnitt der letzten 200 Tage. Nach solchen Läufen sind Rückschläge oft heftig." % eu(g("s200")))
        else: p("Trend", 0, "Der Kurs liegt %s %% über seinem Schnitt der letzten 200 Tage." % eu(g("s200")))
        if -0.12 < k["r5"] < -0.02 and k["s200"] > 0 and k["r252"] > 0.1 and not fremd: p("Trend", 1, "Kleine Verschnaufpause: %s in 5 Tagen, bei gutem Trend. Das hat im Test bei kurzer Haltedauer (bis 2 Monate) etwas geholfen." % pz(g("r5")), 1, -KURZ)
        elif k["r5"] > 0.12: p("Trend", -1, "Gerade erst stark gesprungen: %s in 5 Tagen. Im Test liefen Aktien ohne frischen Sprung danach etwas besser." % pz(g("r5")), 1)
        else: p("Trend", 0, "5 Tage: %s." % pz(g("r5")))
        if k["r21"] < -0.1: p("Trend", -1, "Der letzte Monat war schwach: %s." % pz(g("r21")))
        elif k["s50"] < -0.02 and k["s200"] > 0: p("Trend", -1, "Der Kurs ist unter seinen Schnitt der letzten 50 Tage gefallen. Der Trend wackelt.")
        else: p("Trend", 0, "Letzter Monat: %s." % pz(g("r21")))
    if k["wo"] is None: p("Trend", None, "Wie gleichmäßig der Kurs steigt")
    elif k["wo"] >= 17: p("Trend", 1, "Es geht gleichmäßig nach oben: %d der letzten 26 Wochen waren im Plus." % k["wo"])
    elif k["wo"] <= 9: p("Trend", -1, "Die meisten Wochen liefen schlecht: Nur %d der letzten 26 waren im Plus." % k["wo"])
    else: p("Trend", 0, "%d der letzten 26 Wochen waren im Plus." % k["wo"])
    if k["hoch"] <= -0.3: p("Trend", -1, "Der Kurs liegt %s %% unter seinem Höchststand der letzten 12 Monate." % eu(g("hoch")))
    else: p("Trend", 0, "Der Kurs ist auf dem höchsten Stand seit 12 Monaten." if k["hoch"] > -0.005 else "Der Kurs liegt %s %% unter seinem Höchststand der letzten 12 Monate." % eu(g("hoch")))
    if not fremd:
        if b and b[1] >= 5:
            if b[0] > 0.12: p("Trend", 1, "Die ganze Branche läuft gut: %s im Schnitt %s in 6 Monaten." % (b[2], pz(100 * b[0])))
            elif b[0] < -0.08: p("Trend", -1, "Die ganze Branche ist schwach: %s im Schnitt %s in 6 Monaten." % (b[2], pz(100 * b[0])))
            else: p("Trend", 0, "Die Branche %s: im Schnitt %s in 6 Monaten." % (b[2], pz(100 * b[0])))
            if k["r126"] is not None:
                d = k["r126"] - b[0]
                p("Trend", 1 if d >= 0.15 else -1 if d <= -0.15 else 0, "Stärker als die eigene Branche: %s statt %s in 6 Monaten." % (pz(g("r126")), pz(100 * b[0])) if d >= 0.15 else "Schwächer als die eigene Branche: %s statt %s in 6 Monaten." % (pz(g("r126")), pz(100 * b[0])) if d <= -0.15 else "Läuft etwa so wie die eigene Branche.")
        else: p("Trend", None, "Vergleich mit der Branche")
    # ---- Risiko
    v = k["v250"] or k["va"]
    if not v: p("Risiko", None, "Schwankung")
    elif v > 0.035: p("Risiko", -1, "Sehr sprunghaft: Bewegungen von %s %% an einem ganz normalen Tag." % eu(100 * v, 1), 0 if fremd else 1)
    elif v < 0.016: p("Risiko", 1, "Ruhiger Kurs: Er bewegt sich an einem normalen Tag nur um etwa %s %%." % eu(100 * v, 1))
    else: p("Risiko", 0, "Normale Schwankung: etwa %s %% am Tag." % eu(100 * v, 1))
    if v: p("Risiko", -1 if k["v20"] > 1.7 * v else 0, "Zuletzt viel unruhiger als sonst." if k["v20"] > 1.7 * v else "Zuletzt nicht unruhiger als sonst.")
    if k["rueck"] is None: p("Risiko", None, "Größter Rückschlag")
    else: p("Risiko", -1 if k["rueck"] < -0.35 else 1 if k["rueck"] > -0.12 else 0, "Größter Rückschlag in 12 Monaten: %s." % pz(g("rueck")) if k["rueck"] <= -0.12 else "In 12 Monaten ging es nie mehr als %s %% von oben nach unten." % eu(g("rueck")))
    if k["tief"] < -0.12: p("Risiko", -1, "An einem einzigen Tag ging es schon um %s %% runter (%s)." % (eu(100 * k["tief"]), ndatum(x["k"]["d"][-1 - k["tiefi"]])))
    else: p("Risiko", 0, "Schlechtester Tag in 12 Monaten: %s." % pz(g("tief")))
    if not fremd:
        gr, kt = groesse(x["kap"]), kaptext(x["kap"], usd)
        if gr == "w": p("Risiko", -1, "Sehr kleine Firma (Börsenwert %s). Solche Kurse springen stark, und Kauf- und Verkaufspreis liegen weit auseinander." % kt if x["kap"] else "Der Börsenwert ist unbekannt.")
        elif gr == "k": p("Risiko", -1, "Kleine Firma (Börsenwert %s). Im Test half die Regel bei kleinen Firmen kaum." % kt)
        else: p("Risiko", 0, "%s, Börsenwert %s." % (GTEXT[gr][0].upper() + GTEXT[gr][1:], kt))
        u = (x["k"].get("u") or 0) / usd
        if u < 1e6: p("Risiko", -1, "Wird kaum gehandelt: etwa %s am Tag. Dann bekommst du schnell einen schlechten Preis." % geld(u))
        else: p("Risiko", 0, "Wird genug gehandelt: etwa %s am Tag." % geld(u))
    # ---- Firmenzahlen
    if not fremd:
        wz = wg = wannz(z) if z.get("bis") else ""; u, ge = z.get("u"), z.get("g"); fin = b and b[2] in FINANZ
        if z.get("uw") is None: p("Zahlen", None, "Umsatz")
        elif z["uw"] >= 8: p("Zahlen", 1, "Die Firma wächst: %s Umsatz %s, %s zum Vorjahr." % (geld(u[0]) if u else "mehr", wz, pz(min(z["uw"], 999))))
        elif z["uw"] <= -3: p("Zahlen", -1, "Der Umsatz schrumpft: %s %s, %s zum Vorjahr." % (geld(u[0]) if u else "weniger", wz, pz(z["uw"])))
        else: p("Zahlen", 0, "Der Umsatz ist etwa gleich geblieben: %s zum Vorjahr." % pz(z["uw"]))
        if z.get("uw") is not None and z.get("uw0") is not None:
            d = z["uw"] - z["uw0"]; p("Zahlen", 1 if d >= 5 and z["uw"] > 5 else -1 if d <= -8 else 0, "Das Wachstum wird schneller: %s nach %s im Quartal davor." % (pz(z["uw"]), pz(z["uw0"])) if d >= 5 and z["uw"] > 5 else "Das Wachstum lässt nach: %s nach %s im Quartal davor." % (pz(z["uw"]), pz(z["uw0"])) if d <= -8 else "Das Wachstum ist etwa so wie im Quartal davor.")
        else: p("Zahlen", None, "Wachstum wird schneller oder langsamer")
        if not ge and z.get("ga"): ge, wg = z["ga"], wannz({"bis": z["gab"], "art": z["gaa"]})
        if not ge: p("Zahlen", None, "Gewinn")
        elif ge[0] < 0: p("Zahlen", -1, "Die Firma macht Verlust: %s %s%s." % (geld(-ge[0]), wg, "" if ge[1] is None else ", ein Jahr davor waren es %s Gewinn" % geld(ge[1]) if ge[1] > 0 else ", ein Jahr davor %s" % geld(-ge[1])))
        elif ge[1] is not None and ge[1] < 0: p("Zahlen", 1, "Aus Verlust ist Gewinn geworden: %s %s." % (geld(ge[0]), wg))
        elif ge[1] and ge[0] / ge[1] >= 1.12: p("Zahlen", 1, "Der Gewinn steigt: %s %s, %s zum Vorjahr." % (geld(ge[0]), wg, pz(min(100 * (ge[0] / ge[1] - 1), 999))))
        elif ge[1] and ge[0] / ge[1] <= 0.85: p("Zahlen", -1, "Der Gewinn sinkt: %s %s, %s zum Vorjahr." % (geld(ge[0]), wg, pz(100 * (ge[0] / ge[1] - 1))))
        else: p("Zahlen", 0, "Der Gewinn: %s %s." % (geld(ge[0]), wg))
        m, mb = z.get("marge"), vb.get("marge")
        if m is None or fin: p("Zahlen", None, "Gewinn je Euro Umsatz")
        elif mb is not None and m >= max(5, 1.4 * mb) and m >= mb + 4: p("Zahlen", 1, "Von 100 € Umsatz bleiben %s € Gewinn, in der Branche sind %s € normal." % (eu(m), eu(mb) if mb >= 0 else "minus " + eu(mb)))
        elif mb is not None and 0 < m <= 0.5 * mb: p("Zahlen", -1, "Von 100 € Umsatz bleiben nur %s € Gewinn, in der Branche sind %s € normal." % (eu(m, 1 if m < 3 else 0), eu(mb)))
        else: p("Zahlen", 0, "Von 100 € Umsatz bleiben %s € Gewinn." % eu(m) if m >= 0 else "Auf 100 € Umsatz kommen %s € Verlust." % eu(m))
        fr = z.get("f")
        if fr is None or fin: p("Zahlen", None, "Geld, das übrig bleibt")
        elif fr < 0: p("Zahlen", -1, "Die Firma gibt mehr Geld aus, als sie einnimmt: In 12 Monaten fehlten %s." % geld(-fr))
        else: p("Zahlen", 1 if x["kap"] and x["kap"] > 0 and fr * usd / (x["kap"] * 1e9) >= 0.05 else 0, "Nach allen Ausgaben blieben %s in 12 Monaten übrig." % geld(fr))
        sc, ka, ei = z.get("schuld"), z.get("kasse"), z.get("eigen")
        if fin or (sc is None and ei is None): p("Zahlen", None, "Schulden")
        elif ei is not None and ei < 0: p("Zahlen", -1, "Die Schulden sind größer als alles, was der Firma gehört.")
        elif sc is not None and ka is not None and ka > sc: p("Zahlen", 1, "Mehr Geld auf dem Konto als Schulden: %s gegen %s." % (geld(ka), geld(sc)))
        elif sc is not None and ei and sc / ei > 2: p("Zahlen", -1, "Hohe Schulden: %s, das ist das %s-Fache des eigenen Geldes." % (geld(sc), eu(sc / ei, 1)))
        else: p("Zahlen", 0, "Die Schulden sind im normalen Bereich.")
        me = z.get("mehr")
        if me is None: p("Zahlen", None, "Zahl der Aktien")
        elif me >= 5: p("Zahlen", -1, "Es gibt %s %% mehr Aktien als vor einem Jahr. Dadurch gehört dir von der Firma weniger." % eu(me))
        elif me <= -2: p("Zahlen", 1, "Die Firma kauft eigene Aktien zurück: Es gibt %s %% weniger als vor einem Jahr." % eu(me))
        else: p("Zahlen", 0, "Die Zahl der Aktien ist etwa gleich geblieben.")
        # ---- Preis
        kg, kb = z.get("kgv"), vb.get("kgv")
        if kg and kb: p("Preis", 1 if kg <= 0.7 * kb else -1 if kg >= 1.8 * kb else 0, ("Günstiger als die Branche: " if kg <= 0.7 * kb else "Teurer als die Branche: " if kg >= 1.8 * kb else "Preis wie in der Branche üblich: ") + "Du zahlst das %s-Fache des Jahresgewinns, üblich ist das %s-Fache." % (eu(kg), eu(kb)))
        elif z.get("kuv") and vb.get("kuv"): ku, kb = z["kuv"], vb["kuv"]; p("Preis", 1 if ku <= 0.6 * kb else -1 if ku >= 2.5 * kb else 0, ("Günstiger als die Branche: " if ku <= 0.6 * kb else "Teurer als die Branche: " if ku >= 2.5 * kb else "Preis wie in der Branche üblich: ") + "Du zahlst das %s-Fache des Jahresumsatzes, üblich ist das %s-Fache." % (eu(ku, 1), eu(kb, 1)))
        else: p("Preis", None, "Bewertung")
        if z.get("div"): p("Preis", 0, "Dividende: etwa %s %% im Jahr." % eu(z["div"], 1))
        elif z.get("div") == 0: p("Preis", 0, "Keine Dividende in den letzten 12 Monaten.")
        else: p("Preis", None, "Dividende")
        # ---- Meldungen
        R = x.get("reakt") or []
        if R and jetzt / TAG - R[0][0] < 100: p("Meldungen", 1 if R[0][1] >= 4 else -1 if R[0][1] <= -4 else 0, "Die letzten Quartalszahlen kamen %s an: %s am Tag danach (%s)." % ("gut" if R[0][1] >= 4 else "schlecht" if R[0][1] <= -4 else "ruhig", pz(R[0][1]), ndatum(R[0][0])))
        else: p("Meldungen", None, "Reaktion auf die letzten Quartalszahlen")
        n = x.get("naechste")
        if n:
            sp = sum(abs(q[1]) for q in R) / len(R) if R else 0
            p("Meldungen", -1, "Quartalszahlen kommen etwa am %s (aus dem Vorjahr geschätzt).%s" % (tagtext(n), " An so einem Tag sprang der Kurs zuletzt im Schnitt um %s %% nach oben oder unten." % eu(sp) if sp >= 1 else ""), 0, max(1, math.ceil((n - jetzt) / TAG)))
        else: p("Meldungen", None, "Termin der nächsten Quartalszahlen")
        A, je = [q for q in x.get("ana") or [] if jetzt - q[0] < 100 * TAG], {}
        for q in A: je.setdefault(q[1], q)
        A = list(je.values()); k_, h_, s_ = [q for q in A if q[2] > 0], [q for q in A if q[2] == 0], [q for q in A if q[2] < 0]
        if k_ and len(k_) > len(h_) + len(s_): p("Meldungen", 1, "Analysten raten zum Kauf: %s." % ", ".join("%s (%s)" % (q[1], tagtext(q[0])) for q in k_[:3]))
        if s_: p("Meldungen", -1, "Analysten raten zum Verkauf: %s." % ", ".join("%s (%s)" % (q[1], tagtext(q[0])) for q in s_[:3]))
        if A and not s_ and not (len(k_) > len(h_)): p("Meldungen", 0, "Analysten sind sich nicht einig: %d raten zum Kauf, %d zum Halten." % (len(k_), len(h_)))
        if not A: p("Meldungen", None, "Rat der Analysten")
        schon = set()
        for m in (x.get("sec") or {}).get("m", []):
            if m[2] and m[1] not in schon and jetzt - m[0] < 45 * TAG: schon.add(m[1]); p("Meldungen", 1 if m[2] > 0 else -1, "Meldung an die Börsenaufsicht vom %s: %s." % (tagtext(m[0]), m[1]))
        n = len(x["news"])
        if not n and not x.get("gefragt"): p("Meldungen", None, "aktuelle Meldungen")
        else: p("Meldungen", 0, "Keine Meldungen in den letzten 3 Wochen." if not n else "%s in den letzten 3 Wochen." % mal(n, "Meldung", "Meldungen"))
    if x["cur"] != "EUR": p("Risiko", -1, "Der Kurs läuft in %s. Wird der Euro stärker, verlierst du beim Umrechnen." % WAEHRD.get(x["cur"], "einer anderen Währung"))
    return P


WAEHRD = {"USD": "Dollar", "GBP": "Pfund", "CHF": "Franken", "JPY": "Yen", "HKD": "Hongkong-Dollar", "AUD": "australischen Dollar", "CAD": "kanadischen Dollar", "SEK": "schwedischen Kronen", "NOK": "norwegischen Kronen", "DKK": "dänischen Kronen", "PLN": "Zloty", "SGD": "Singapur-Dollar", "ZAR": "Rand", "THB": "Baht", "IDR": "Rupiah", "MXN": "mexikanischen Peso", "BRL": "Real", "ILS": "Schekel", "NZD": "neuseeländischen Dollar", "HUF": "Forint", "CZK": "tschechischen Kronen", "TRY": "Lira", "ISK": "isländischen Kronen", "CNY": "Yuan", "INR": "Rupien", "KRW": "Won"}


# ================================================================ Sechs Noten von 0 bis 100
def noten(x, V):
    """[[Name, Note oder None, woher sie kommt]]. 50 ist Mittelmass. Die Reihenfolge der Aktien haengt nur am Trend und am Risiko, der Rest ist Zusatz-Info."""
    z, k = x["zahlen"], x["z"]; vb = V["br"].get(x["f"].br, {}); hu = lambda q: None if q is None else max(1, min(99, int(round(100 * q)))); o = []
    o.append(["Trend", hu((x["pa"] + x["pb"]) / 2) if x.get("pa") is not None else None, "6 und 12 Monate, gemessen am Auf und Ab"])
    r = _rang(V["v"], k["v250"]) if k["v250"] else None; o.append(["Ruhe", hu(1 - r) if r is not None else None, "wie wenig der Kurs schwankt"])
    r = _rang(V["w"], z["uw"]) if z.get("uw") is not None else None; o.append(["Wachstum", hu(r), "Umsatz gegen das Vorjahr"])
    r = _rang(V["m"], z["marge"]) if z.get("marge") is not None and not (x.get("branche") and x["branche"][2] in FINANZ) else None; o.append(["Gewinn", hu(r), "Gewinn je Euro Umsatz"])
    p = None
    if z.get("kgv") and vb.get("kgv"): p = 0.5 - 0.35 * math.log(z["kgv"] / vb["kgv"])
    elif z.get("kuv") and vb.get("kuv"): p = 0.5 - 0.28 * math.log(z["kuv"] / vb["kuv"])
    o.append(["Preis", hu(max(0.02, min(0.98, p))) if p is not None else None, "günstig oder teuer gegen die Branche"])
    m = [q[1] for q in x["pruef"] if q[0] == "Meldungen" and q[1] is not None and not q[2].startswith("Quartalszahlen kommen")]
    o.append(["Stimmung", hu(0.5 + 0.18 * sum(m)) if any(m) or len(m) >= 3 else None, "Analysten, Meldungen, letzte Quartalszahlen"]); return o


# ================================================================ Was wiegt am schwersten?
# Anfang des Textes, Thema, Gewicht. Danach sind die Gruende auf der Seite und fuer die KI sortiert. Aus jedem Thema kommt zuerst nur ein Grund nach vorn.
_DAFUER = [("Starker Aufwärtstrend", "trend", 9), ("Der Trend lebt noch", "trend", 7), ("Es geht gleichmäßig", "trend", 5), ("Kleine Verschnaufpause", "trend", 3), ("Stärker als die eigene", "trend", 5), ("Die ganze Branche", "branche", 1), ("Aus Verlust", "gewinn", 9), ("Der Gewinn steigt", "gewinn", 8),
           ("Von 100 €", "gewinn", 5), ("Die Firma wächst", "umsatz", 8), ("Das Wachstum", "umsatz", 6), ("Günstiger als", "preis", 7), ("Die letzten Quartalszahlen", "zahlentag", 6), ("Analysten", "analysten", 5), ("Mehr Geld auf dem Konto", "geld", 5), ("Nach allen Ausgaben", "geld", 6), ("Die Firma kauft eigene", "geld", 4),
           ("Ruhiger Kurs", "ruhe", 5), ("In 12 Monaten ging es nie", "ruhe", 4), ("Meldung an die", "meldung", 5)]
_DAGEGEN = [("Der Kurs bewegt sich fast nicht", "trend", 10), ("Der Kurs liegt %", "trend", 9), ("Kein Aufwärtstrend", "trend", 8), ("Die Aktie ist noch kein", "trend", 8), ("In den letzten 6 Monaten", "trend", 6), ("Schwächer als die eigene", "trend", 6), ("Schon weit gelaufen", "trend", 6), ("Gerade erst stark", "trend", 6), ("Der letzte Monat", "trend", 5), ("Der Kurs ist unter seinen", "trend", 4),
            ("Die meisten Wochen", "trend", 3), ("Die ganze Branche", "branche", 3), ("Die Firma macht Verlust", "gewinn", 8), ("Der Gewinn sinkt", "gewinn", 7), ("Von 100 €", "gewinn", 4), ("Der Umsatz schrumpft", "umsatz", 7), ("Das Wachstum", "umsatz", 5), ("Die Schulden sind größer", "geld", 8), ("Die Firma gibt mehr Geld", "geld", 7), ("Hohe Schulden", "geld", 6), ("Es gibt %", "geld", 4),
            ("Teurer als", "preis", 6), ("Sehr sprunghaft", "ruhe", 6), ("Zuletzt viel unruhiger", "ruhe", 5), ("Größter Rückschlag", "ruhe", 4), ("An einem einzigen Tag", "ruhe", 3), ("Sehr kleine Firma", "groesse", 6), ("Kleine Firma", "groesse", 4), ("Wird kaum gehandelt", "groesse", 7), ("Der Börsenwert", "groesse", 2),
            ("Die letzten Quartalszahlen", "zahlentag", 5), ("Quartalszahlen kommen", "termin", 3), ("Analysten", "analysten", 5), ("Meldung an die", "meldung", 8), ("Der Kurs läuft", "waehrung", 1)]


def wiegt(q):
    """(Thema, Gewicht) zu einem Punkt [Text, im Test geprueft, ab Tag], der gut oder schlecht ist."""
    def in_(l):
        for a, thema, w in l:
            if q[0].startswith(a.split("%")[0]) and ("%" not in a or q[0][len(a) - 1:len(a)].isdigit()): return thema, w
    t = q[0]
    if t.startswith("Der Kurs liegt") and "Höchststand" in t: return "ruhe", 4
    return in_(_DAGEGEN if q[3] < 0 else _DAFUER) or ("sonst", 2)


def sortiert(P, gut):
    """Die Punkte dafuer (gut = 1) oder dagegen (-1), das Wichtigste zuerst. Ein naher Zahlentermin zaehlt mehr."""
    l = [q[2:] for q in P if q[1] == gut]; w = lambda q: 7 if q[0].startswith("Quartalszahlen kommen") and q[2] <= 14 else wiegt(q + [gut])[1]
    return sorted(l, key=lambda q: -w(q))


def die_besten(l, gut, n=2):
    """Die n staerksten Gruende aus verschiedenen Themen."""
    aus, da = [], set()
    for q in l:
        th = wiegt(list(q) + [gut])[0]
        if th not in da and th not in ("branche", "waehrung", "termin"): da.add(th); aus.append(q)
    return aus[:n]


def zaehle(P): return {"n": len(P), "gut": sum(1 for q in P if q[1] == 1), "neutral": sum(1 for q in P if q[1] == 0), "schlecht": sum(1 for q in P if q[1] == -1), "ohne": sum(1 for q in P if q[1] is None)}
