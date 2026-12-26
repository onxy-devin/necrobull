"""Dividenden-Liste fuer die Aktien-Seite: Was hat eine Aktie in den letzten 12 Monaten gezahlt, wie oft, wird es mehr, und woran erkennt man eine Falle?
Grundlage sind die Zahlungen, die Yahoo mit den Kursen liefert (aktien_quellen.hole_kurs). Es wird nichts extra abgerufen. Keine Anlageberatung."""

SPALTEN = ("s", "y", "w", "n", "x", "p", "so", "q")
# s Kuerzel | y Prozent im Jahr, ohne Sonderzahlung | w Prozent mehr oder weniger als im Jahr davor | n Zahlungen im Jahr | x naechster Stichtag (Tagnummer, aus dem Vorjahr geschaetzt)
# p so viel Prozent vom Gewinn gehen dafuer drauf, -1 = Verlust | so 1 = es gab eine Sonderzahlung | q Punkte von 0 bis 100 fuer "ausgewogen"


def rhythmus(tage):
    """Zahlungen im Jahr: 12, 4, 2 oder 1. Es zaehlt der Abstand im Schnitt, denn viele zahlen im April und im August, also mal nach vier und mal nach acht Monaten."""
    t = [x for x in tage if x > tage[-1] - 800] if tage else []
    if len(t) < 2: return 1
    m = (t[-1] - t[0]) / (len(t) - 1); return 12 if m < 46 else 4 if m < 125 else 2 if m < 250 else 1


def _ohne_sonder(l, frueher=(), kurs=0):
    """Betraege, bei denen auffaellig grosse Einmalzahlungen auf das Uebliche gekuerzt sind. Rueckgabe: (Betraege, gab es eine?)
    Bei ein oder zwei Zahlungen im Jahr zaehlt der Vergleich mit frueher, aber nur, wenn die Summe auffaellig hoch ist (ueber 10 % vom Kurs)."""
    if len(l) >= 3: m = sorted(l)[(len(l) - 1) // 2]; grenze = 2.2 * m
    elif frueher and kurs and sum(l) > .1 * kurs: m = sorted(frueher)[len(frueher) // 2]; grenze = 2.2 * max(frueher)
    else: return list(l), False
    return [m if a > grenze else a for a in l], any(a > grenze for a in l)


def werte(dv, heute, kurs, kgv=None, verlust=False, z=None, gross="g"):
    """dv = [[Tagnummer, Betrag je Aktie]], aelteste zuerst, in der Waehrung des Kurses. Rueckgabe: dict oder None, wenn es keine laufende Dividende gibt."""
    dv = [(int(a), float(b)) for a, b in dv or [] if b and b > 0 and a <= heute + 3]; z = z or {}
    jahr = [q for q in dv if q[0] > heute - 372]
    if not jahr or not kurs or kurs <= 0: return None
    alt = [q for q in dv if q[0] <= heute - 372]
    if len(jahr) < 3 and not alt and sum(q[1] for q in jahr) > .12 * kurs: return None          # die erste Zahlung ueberhaupt und gleich so viel: das ist eine einmalige Ausschuettung
    b, so = _ohne_sonder([q[1] for q in jahr], [q[1] for q in alt], kurs); n = rhythmus([a for a, _ in alt] + [q[0] for q, c in zip(jahr, b) if c == q[1]])
    if n == 12 and len(b) < 11: summe = sum(b) / len(b) * 12          # von frueher sind nur die letzten neun Zahlungen gespeichert
    else: summe = sum(b)
    y = 100 * summe / kurs
    if y > 40: return None                                            # so etwas gibt es nur bei falschen Daten oder einer Aufloesung
    davor = [q for q in dv if heute - 372 - 365 < q[0] <= heute - 372]; w = None
    if davor and len(davor) >= len(jahr) - (1 if len(jahr) > 4 else 0) and (len(davor) <= len(jahr) + 1):
        v, so2 = _ohne_sonder([q[1] for q in davor]); v = sum(v) / len(v) * len(b)
        if v > 0: w = max(-95, min(400, 100 * (sum(b) / v - 1)))
    if n == 12: x = jahr[-1][0] + 30
    else: x = min([a + 364 for a, _ in jahr if a + 364 > heute] or [0])
    while n == 12 and x <= heute: x += 30
    p = -1 if verlust else round(y * kgv) if kgv and kgv > 0 else None
    return {"y": round(y, 1), "w": None if w is None else round(w), "n": n, "x": x, "p": p, "so": int(so), "q": punkte(y, w, p, z, gross)}


def _stufe(v, L):
    """Zwischen den Stuetzstellen [(Wert, Punkte)] gerade verbinden"""
    if v <= L[0][0]: return L[0][1]
    for (a, x), (b, y) in zip(L, L[1:]):
        if v <= b: return x + (y - x) * (v - a) / (b - a)
    return L[-1][1]


def punkte(y, w, p, z, gross):
    """Ausgewogen heisst: ordentlich, aber nicht verdaechtig hoch, wachsend, vom Gewinn gedeckt, ruhiger Kurs, grosse Firma. Eine Faustregel, kein getestetes Verfahren."""
    f = 28 * _stufe(y, [(0, 0), (2, .6), (4, 1), (6, .95), (8, .5), (10, .2), (13, 0)]) + 16 * (.5 if w is None else _stufe(w, [(-20, 0), (0, .65), (10, 1)])) + 18 * (.45 if p is None else 0 if p < 0 else _stufe(p, [(60, 1), (85, .6), (100, .25), (130, 0)]))
    v, r = z.get("v250"), z.get("r252"); f += 16 * (.5 if v is None else _stufe(100 * v, [(1.1, 1), (3.2, 0)])) + 12 * {"g": 1, "m": .7, "k": .35}.get(gross, .1) + 10 * (.5 if r is None else _stufe(100 * r, [(-35, 0), (-5, 1)])); return round(f)


def liste(X, heute, nehmen):
    """X = alle ausgewerteten Aktien (aktien.werte_aus und ergaenze). nehmen(x) sagt, ob eine Aktie in die Liste darf. Rueckgabe: Spalten in der Reihenfolge SPALTEN, beste zuerst"""
    Z = []
    for s, x in X.items():
        if not nehmen(x): continue
        za = x.get("zahlen") or {}; g = za.get("g"); d = werte(x["k"].get("dv"), heute, x["k"]["c"][-1], za.get("kgv"), bool(g and g[0] is not None and g[0] < 0), x["z"], x["gr"]); x["div"] = d
        if d and d["y"] >= .1: Z.append([s] + [d[k] for k in SPALTEN[1:]])
    Z.sort(key=lambda q: -q[7]); return [list(q) for q in zip(*Z)] if Z else [[] for _ in SPALTEN]
