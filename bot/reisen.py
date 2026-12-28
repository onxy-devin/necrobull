"""NecroBull Reise-Zentrale: sammelt Hotels, Haeuser, Preise, Airbnbs, Wetter, Fahrzeiten und Hinweise fuer rund 400 Reiseziele in aller Welt und baut daraus reisen.html.
Laeuft bei GitHub gleichzeitig mit aktien.py. Es wird nichts gebucht und nichts verkauft. Die Quellen stehen in reisen_quellen.py, die Ziele in reisen/orte.json.
Je Lauf wird nur ein Stueck geholt (hoechstens anderthalb Minuten), der Rest kommt in den naechsten Laeufen. Was einmal da ist, bleibt im Zwischenspeicher.
Preis eines Hotels an einem Tag = Grundpreis x Saison des Ortes. Den Grundpreis misst eine Woche im Jahr, die Saison messen vier Hotels je Ort in allen zwoelf Monaten.
Den genauen Preis fuer die gewaehlten Tage holt die Seite live ueber den KI-Dienst (worker.js), die Rechnung hier ist fuer die Vorauswahl."""
import gzip, hashlib, json, math, os, re, sys, threading, time, traceback
from calendar import monthrange
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ORT = Path(__file__).resolve().parent
sys.path.insert(0, str(ORT))
import aktien_quellen as AQ
import reisen_quellen as Q

FEST, WEB = ORT / "reisen", ORT / "web"
CACHE = Path.home() / ".cache" / "necrobull" / "reisen.json.gz"
TAG = 86400
VERLAUF_ORT, VERLAUF_TAGE, VERLAUF_LAUF = 6, 90, 40      # Preis-Verlauf: Hotels je Ziel, so viele Tage aufheben, Messungen je Lauf
JE_ORT, MESS, SPITZE = 120, 4, 14                       # Hotels je Ziel, Hotels fuer die Saison, Hotels, deren Preis zuerst geholt wird
VORRANG = "Südtirol"                                     # Gegend, deren Haeuser zuerst einen Preis bekommen
ALT_LISTE, ALT_PREIS, ALT_SAISON, ALT_KARTE, ALT_TOPF, ALT_FAHRT = 14 * TAG, 30 * TAG, 45 * TAG, 90 * TAG, 25 * TAG, 60 * TAG
FASSUNG, JE_HAUS, WETTER_TAG = 2, 25, 8500                  # Listen neu holen, wenn sie aus einer aelteren Fassung sind; Haeuser je Ziel; Open-Meteo erlaubt 10.000 Abrufe am Tag, grosse Zeitraeume zaehlen mehrfach
# Toepfe: Erst ganze Laender, dann ganze Erdteile, beliebte Hotels zuerst. Jedes Hotel wandert zu dem Ziel, in dessen Umkreis es liegt.
ERDTEIL = {"n": ("g4",), "s": ("g4",), "i": ("g4",), "o": ("g4",), "a": ("g21", "g6"), "z": ("g2",), "e": ("g2",), "f": ("g6",), "k": ("g147237", "g291958"), "u": ("g19",), "d": ("g13",), "p": ("g8",)}
# Uebliche Saison, bis die eigene Messung da ist (1 = Durchschnitt des Jahres)
SAISON = {"mittelmeer": [.68, .68, .72, .82, .90, 1.08, 1.32, 1.38, 1.10, .88, .72, .72], "ruhig": [1.10, 1.08, 1.04, 1.0, .92, .92, 1.0, 1.0, .92, .96, .98, 1.08], "winter": [1.18, 1.18, 1.10, 1.0, .82, .72, .70, .74, .82, 1.0, 1.12, 1.32], "nord": [.76, .76, .80, .90, 1.0, 1.10, 1.36, 1.36, 1.05, .92, .76, .92], "berg": [1.14, 1.20, 1.06, .84, .78, .92, 1.14, 1.20, 1.0, .86, .74, 1.18]}
WINTERSONNE = {"AE", "OM", "TH", "MV", "LK", "IN", "DO", "MX", "JM", "CU", "US", "KE"}
DATEIEN = ("reisen.html", "seite.css", "aktien.css", "reisen.css", "wahl.css", "wischen.css", "anfrage.css", "hell.css", "konto.css", "himmel.css", "handy.js", "himmel.js", "klang.js", "konto.js", "haus.js", "feste.js", "terminal.js", "reisen_kern.js", "karte.js", "reisen_plan.js", "berge.js", "kasse.js", "wahl.js", "wischen.js", "anfrage.js", "reisen_ki.js", "reisen.js", "ki.js")


KARTE = FEST / "karte.json"


def lade_orte(): return json.loads((FEST / "orte.json").read_text(encoding="utf-8"))


def lade_stand():
    try: return json.loads(gzip.decompress(CACHE.read_bytes()))
    except Exception: return {}


def sichere(S):
    """Erst in eine Nebendatei, dann tauschen: Wird der Lauf mittendrin abgebrochen, bleibt der alte Stand heil."""
    try: CACHE.parent.mkdir(parents=True, exist_ok=True); n = CACHE.with_name(CACHE.name + ".neu"); n.write_bytes(gzip.compress(js(S).encode("utf-8"), 4)); os.replace(n, CACHE)
    except Exception as e: print("Reisen: Zwischenspeicher nicht geschrieben (%s)" % e)


def endlich(o):
    if isinstance(o, float): return o if math.isfinite(o) else None
    if isinstance(o, dict): return {k: endlich(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [endlich(v) for v in o]
    return o


def js(o):
    try: return json.dumps(o, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except ValueError: return json.dumps(endlich(o), ensure_ascii=False, separators=(",", ":"))


def heute(jetzt): return datetime.fromtimestamp(jetzt, timezone.utc).date()


# ================================================================ Rechnen
def bayes(note, stimmen): return (note * stimmen + 4.1 * 120) / (stimmen + 120)      # wenige Stimmen zaehlen weniger
def beliebt(h): return (bayes(h[4], h[5]) - 3) * math.log10(h[5] + 10)               # Reihenfolge: gut bewertet und oft bewertet


def art_der_saison(o):
    la, lo = o["p"]
    if o.get("berg"): return "berg"
    if o.get("neu"): return "winter" if abs(la) < 24 and not o.get("stadt") else "mittelmeer" if 33.5 < la < 46 and -11 < lo < 45 and not o.get("binnen") and not o.get("stadt") else "nord" if la >= 46 and not o.get("stadt") else "ruhig"
    return "winter" if o["l"] in WINTERSONNE else "mittelmeer" if 33.5 < la < 47 and lo > -10 and not o.get("binnen") and not o.get("stadt") else "ruhig"


def saison(K, o):
    """[Faktor je Monat oder None, wenn fast alles zu hat], und ob es gemessen ist. Je Messhotel zaehlt nur das Verhaeltnis zu seinem eigenen Jahresmittel."""
    f, zu, alle = [[] for _ in range(12)], [0] * 12, [0] * 12; H = {}
    for mm, q in (K or {}).get("m", {}).items():
        for d, x in q.items(): H.setdefault(d, {})[int(mm) - 1] = x[0]
    for v in H.values():
        p = [x for x in v.values() if x]
        if len(v) < 9 or len(p) < 3: continue
        mi = sum(p) / len(p)
        for m, x in v.items():
            alle[m] += 1
            if x: f[m].append(x / mi)
            else: zu[m] += 1
    if not any(f): return SAISON[art_der_saison(o)], 0
    med = [sorted(q)[len(q) // 2] if len(q) % 2 else sum(sorted(q)[len(q) // 2 - 1:len(q) // 2 + 1]) / 2 if q else None for q in f]
    return [None if alle[m] and zu[m] > alle[m] / 2 else round(min(3.5, max(.3, med[m])), 2) if med[m] else None if alle[m] else 1.0 for m in range(12)], 1


def zweiter_samstag(j, m):
    d = date(j, m, 1); return d + timedelta(days=(5 - d.weekday()) % 7 + 7)


def woche(monat, jetzt):
    """Messwoche fuer einen Monat: ab dem zweiten Samstag, dieses oder naechstes Jahr, mindestens fuenf Tage in der Zukunft."""
    h = heute(jetzt); v = zweiter_samstag(h.year, monat)
    if v < h + timedelta(days=5): v = zweiter_samstag(h.year + 1, monat)
    return v, v + timedelta(days=7)


def messmonat(f, jetzt):
    """Monat fuer den Grundpreis: nahe am Jahresmittel, offen, und in den naechsten 25 bis 300 Tagen."""
    h, k = heute(jetzt), []
    for m in range(1, 13):
        if f[m - 1] is None: continue
        t = (woche(m, jetzt)[0] - h).days
        if 25 <= t <= 300: k.append((abs(math.log(f[m - 1])) + t / 2500, m))
    return min(k)[1] if k else woche(1 + (h.month + 1) % 12, jetzt)[0].month


# ================================================================ Sammeln
def fehler(was, e): print("Reisen: %s ging nicht (%s: %s)" % (was, type(e).__name__, str(e)[:110]))


def listen(S, O, netz, jetzt, bis):
    """Hotels je Ziel. Schluessel, die nicht passen, fallen durch den Umkreis von selbst heraus."""
    H = S.setdefault("h", {}); a = []
    for o in O["orte"]:
        e = H.get(o["id"]) or {}; k = ",".join(o["k"]); gleich = e.get("k", k if e.get("l") else "") == k and e.get("f", 1) == FASSUNG
        if not o["k"] or gleich and jetzt - e.get("t", 0) < (ALT_LISTE if e.get("l") else 6 * 3600 if not o.get("neu") else 5 * TAG): continue
        n = o.get("seiten", 1 if o.get("neu") else 2); a += [(o["id"], k, s, ab) for k in o["k"] for s, ab in [("popularity", i * 100) for i in range(n)] + ([] if o.get("neu") else [("best_value", 0)])]
    if not a: return
    a.sort(key=lambda q: bool((H.get(q[0]) or {}).get("l"))); neu, schloss = {}, threading.Lock(); orte = {o["id"]: o for o in O["orte"]}; soll = {}
    for q in a: soll[q[0]] = soll.get(q[0], 0) + 1
    a = a[:260]                                                                          # mehr schafft ein Lauf nicht, der Rest kommt in den naechsten
    def eine(q):
        if time.monotonic() > bis: return
        for versuch in range(2):
            try: _, l = Q.hole_hotels(netz, q[1], q[3], q[2]); break
            except AQ.Pause: return
            except Exception as e:
                if versuch: return fehler("Hotelliste %s" % q[0], e)
                time.sleep(1.2 * AQ.ATEM)
        with schloss: neu.setdefault(q[0], []).append(l)
    with ThreadPoolExecutor(5) as ex: list(ex.map(eine, a))
    for i, teile in neu.items():
        o, d = orte[i], {}
        for l in teile:
            for h in l:
                if brauchbar(h) and Q.km(h[6], h[7], *o["p"]) <= o["km"]: d[h[0]] = h
        if len(teile) < soll[i] and (H.get(i) or {}).get("l"): continue                 # nicht alle Seiten da: alte Liste behalten, naechstes Mal wieder versuchen
        l = sorted(d.values(), key=beliebt, reverse=True); l = [h for h in l if not haus(h)][:JE_ORT + 40] + [h for h in l if haus(h)][:JE_HAUS + 15]; H[i] = {"t": jetzt if len(teile) == soll[i] else jetzt - ALT_LISTE + 3600, "k": ",".join(o["k"]), "f": FASSUNG, "l": l}
        if len(l) < 5 and not o.get("neu"): print("Reisen: %s hat nur %d Hotels" % (i, len(l)))
    fertig = [i for i in neu if len(neu[i]) == soll[i]]
    if neu: print("Reisen: Hotellisten fuer %d Ziele geholt, noch offen %d" % (len(fertig), len(soll) - len(fertig)))


def toepfe(S, O, netz, jetzt, bis):
    """Fuer neue Ziele: Listen ganzer Laender durchgehen, danach die der Erdteile, bis jedes Ziel genug Hotels hat. Hoechstens 3000 Eintraege je Topf gibt die Quelle her."""
    X, T, B = S.setdefault("hx", {}), S.setdefault("tp", {}), S.get("_berge") or {}; lk = {o["l"]: o["lk"] for o in O["orte"] if o.get("lk")}; a = []
    neue = [{**o, "lk": lk.get(o["l"])} if o.get("berg") else o for o in O["orte"] if o.get("neu") and not (o.get("berg") and len(B.get(o["id"], [])) >= 8)]          # Wandergegenden ohne eigene Liste (Schwarzwald, Allgaeu, Harz) kommen mit in den Topf
    n = {o["id"]: len(X.get(o["id"], {})) + len(B.get(o["id"], []) if o.get("berg") else ((S.get("h") or {}).get(o["id"]) or {}).get("l") or []) for o in neue}
    def fertig(k): e = T.get(k) or {}; return e.get("ab", 0) >= min(3000, e.get("n", 3000)) and jetzt - e.get("t", 0) < ALT_TOPF
    gruppen = {}
    for o in neue:
        if o.get("lk"): gruppen.setdefault(o["lk"], []).append(o)
    for o in neue:                                                                       # Erdteile erst, wenn das Land durch ist
        if n[o["id"]] < 8 and (not o.get("lk") or fertig(o["lk"])):
            for k in ERDTEIL[O["laender"][o["l"]].get("g", "n")]: gruppen.setdefault(k, []).append(o)
    for r, (k, l) in enumerate(gruppen.items()):
        e = T.setdefault(k, {"ab": 0, "t": 0}); w = sum(1 for o in l if o.get("berg"))
        if w > e.get("w", 0): e["ab"] = 0                                                # neue Gegenden im Topf: noch einmal von vorn
        e["w"] = w
        if e["ab"] >= min(3000, e.get("n", 3000)):
            if jetzt - e["t"] < ALT_TOPF: continue
            e["ab"] = 0
        if e["ab"] and all(n[o["id"]] >= o.get("je", JE_ORT) + 10 for o in l): e["ab"] = 3000; continue      # alle Ziele voll: der Rest des Topfes ist egal
        a += [((j, r), k, e["ab"] + 100 * j) for j in range(6) if e["ab"] + 100 * j < min(3000, e.get("n", 3000))]
    if not a: return
    kasten = [(o["id"], *o["p"], o["km"], o["km"] / 110.6, o["km"] / (111.3 * max(.2, math.cos(math.radians(o["p"][0]))))) for o in neue]; schloss = threading.Lock(); da, neu_ = {}, [0, 0]
    def eine(q):
        if time.monotonic() > bis: return
        try: ges, l = Q.hole_hotels(netz, q[1], q[2])
        except AQ.Pause: return
        except Exception as e: return fehler("Topf %s ab %d" % q[1:], e)
        for h in l:
            if not brauchbar(h): continue
            w = min(((Q.km(h[6], h[7], la, lo) / km, i) for i, la, lo, km, dy, dx in kasten if abs(h[6] - la) <= dy and abs(h[7] - lo) <= dx), default=(9, None))
            if w[0] <= 1:
                with schloss: X.setdefault(w[1], {})[str(h[0])] = h + [jetzt]; neu_[1] += 1
        with schloss: da.setdefault(q[1], []).append(q[2]); T[q[1]]["n"] = ges; neu_[0] += 1
    with ThreadPoolExecutor(5) as ex: list(ex.map(eine, sorted(a)[:60]))
    for k, l in da.items():                                                              # nur bis zur ersten Luecke weiterruecken
        e = T[k]
        while e["ab"] in l: e["ab"] += 100
        if e["ab"] >= min(3000, e["n"]): e["t"] = jetzt
    for i in X: X[i] = {d: h for d, h in X[i].items() if jetzt - h[-1] < 70 * TAG}
    print("Reisen: Toepfe: %d Seiten, %d Hotels zugeordnet, Ziele ohne Hotels noch %d, unter fuenf %d" % (neu_[0], neu_[1], sum(1 for o in neue if not X.get(o["id"]) and not n[o["id"]]), sum(1 for o in neue if max(n[o["id"]], len(X.get(o["id"], {}))) < 5)))


def haus(h): return h[10] in (5, 6)                                                      # Hof, Villa oder Ferienhaus
def brauchbar(h): return h[4] >= 3 and h[5] >= (3 if h[10] in (3, 5, 6) else 15)         # kleine Haeuser haben selten viele Bewertungen


def bergliste():
    """Wandergegenden: Die Listen sammelt berge.py, hier kommen sie aus dessen Zwischenspeicher dazu."""
    try:
        import berge as BE
        return {i: [h[:11] for h in BE.beste(list(v.values()))] for i, v in (BE.lade().get("h") or {}).items()}
    except Exception as e: fehler("Berge aus dem Speicher", e); return {}


def hotels(S, O):
    """Unterkuenfte je Ziel, jede nur einmal: Sie gehoert zu dem Ziel, dessen Mitte sie am naechsten ist. Haeuser zaehlen getrennt, sonst verdraengen die Hotels mit vielen Bewertungen alle Villen."""
    wo, B, X = {}, S.get("_berge") or {}, S.get("hx") or {}
    for o in O["orte"]:
        i = o["id"]
        for h in (B.get(i, []) if o.get("berg") else ((S.get("h") or {}).get(i) or {}).get("l") or []) + [x[:11] for x in X.get(i, {}).values()]:
            w = Q.km(h[6], h[7], *o["p"]) / o["km"]
            if h[0] not in wo or w < wo[h[0]][0]: wo[h[0]] = (w, i, h)
    aus = {o["id"]: [] for o in O["orte"]}
    for _, i, h in wo.values(): aus[i].append(h)
    for o in O["orte"]:
        l = sorted(aus[o["id"]], key=beliebt, reverse=True); b = o.get("berg"); art = (lambda h: h[10] in (3, 5, 6)) if b else haus; ho, ha = [h for h in l if not art(h)][:o.get("je", JE_ORT)], [h for h in l if art(h)][:90 if b else JE_HAUS]
        if b: l = [h for p in zip(ho, ha) for h in p] + ho[len(ha):] + ha[len(ho):]      # abwechselnd, damit auch die Haeuser frueh einen Preis bekommen
        else: l = sorted(ho + ha, key=lambda h: (haus(h) and beliebt(h) + .6 or beliebt(h)), reverse=True)
        aus[o["id"]] = l
    return aus


def aufgaben(S, O, H, jetzt):
    """Welche Preise fehlen am meisten? [(Rang, Ziel, Hotel, Monat oder 0)], Rang 0 bis 4 = fehlt noch, 5 = nur alt.
    Zuerst die sechs besten Hotels jedes Ziels, damit die Suche ueberall schnell etwas findet und es einen mittleren Preis gibt, dann die Saison am ersten Messhotel, dann die 14 besten, der Rest danach."""
    P, K, a = S.setdefault("p", {}), S.setdefault("k", {}), []
    for i, o in enumerate(O["orte"]):
        l = H[o["id"]]
        if not l: continue
        da = {h[0] for h in l}; k = K.setdefault(o["id"], {"h": [], "m": {}}); k["h"] = ([d for d in k["h"] if d in da] + [h[0] for h in l if h[0] not in k["h"] and not haus(h)])[:MESS if o.get("berg") or not o.get("neu") else 2]
        for j, d in enumerate(k["h"]):
            for m in range(1, 13):
                x = k["m"].get("%02d" % m, {}).get(str(d))
                if x is None: a.append(((1 if j == 0 else 3, j, i, m), o["id"], d, m))
                elif jetzt - x[1] > ALT_SAISON: a.append(((5, x[1], i, m), o["id"], d, m))
        for n, h in enumerate(l):
            x = P.get(str(h[0])); vor = o.get("r") == VORRANG and h[10] in (3, 5, 6)                       # Haeuser in Suedtirol ganz zuerst, danach fragt die Familie
            if x is None: a.append(((0 if vor or n < (16 if o.get("berg") else 6) else 2 if n < (40 if o.get("berg") else SPITZE) else 4, n - 1000 * vor, i, 0), o["id"], h[0], 0))
            elif jetzt - x[2] > (ALT_PREIS if x[0] else ALT_PREIS / 3): a.append(((5, x[2], i, 0), o["id"], h[0], 0))
    return sorted(a)


def tagnr(d): return (d - date(1970, 1, 1)).days


def reisewoche(f, jetzt):
    """Reisewoche fuer den Preis-Verlauf: der zweite Samstag eines Monats, 60 bis 230 Tage voraus, offen und etwas teurer als der Durchschnitt, also meistens die schoene Zeit."""
    h = heute(jetzt); l = []
    for n in range(1, 9):
        j, m = h.year + (h.month - 1 + n) // 12, (h.month - 1 + n) % 12; v = zweiter_samstag(j, m + 1)
        if f[m] and 60 <= (v - h).days <= 230: l.append((abs(f[m] - 1.1), v))
    return min(l)[1] if l else woche(messmonat(f, jetzt), jetzt)[0]


def verlauf_liste(S, O, H, jetzt):
    """Welche Preise werden heute nachgemessen? Je Ziel die beliebtesten Hotels mit Preis, jeden Tag einmal und immer dieselbe Reisewoche. Wer schon eine Reihe hat, kommt zuerst dran und bleibt dabei."""
    V, P, n0, a, da = S.setdefault("vl", {}), S.get("p") or {}, tagnr(heute(jetzt)), [], set()
    for o in O["orte"]:
        l = [h for h in H[o["id"]] if str(h[0]) in V or (P.get(str(h[0])) or [0])[0]]; l = sorted(l, key=lambda h: str(h[0]) not in V)[:VERLAUF_ORT if not o.get("neu") else 4 if o.get("berg") else 2 if o["je"] > 40 else 0]; f = None
        for h in l:
            d = str(h[0]); da.add(d); e = V.get(d)
            if not e or e["v"] - n0 < 10: f = f or saison((S.get("k") or {}).get(o["id"]), o)[0]; e = V[d] = {"v": tagnr(reisewoche(f, jetzt)), "l": []}          # die Reise steht bevor: mit einer neuen Woche von vorn
            if (e["l"] or [[0]])[-1][0] < n0 and jetzt - e.get("t", 0) > 3 * 3600: a.append((not e["l"], (e["l"] or [[0]])[-1][0], h[1], h[0], e["v"]))
    for d in [d for d in V if d not in da]: del V[d]
    return sorted(a)


def verlauf(S, O, H, netz, jetzt, bis):
    a = verlauf_liste(S, O, H, jetzt); n0, z, schloss = tagnr(heute(jetzt)), [0, 0], threading.Lock()
    def eine(q):
        if time.monotonic() > bis: return
        e = S["vl"][str(q[3])]; von = date(1970, 1, 1) + timedelta(days=q[4])
        try: p = Q.glaubhaft(Q.hole_raten(netz, q[2], q[3], von.isoformat(), (von + timedelta(days=7)).isoformat())) or 0
        except AQ.Pause: return
        except Exception as x:
            with schloss:
                z[1] += 1; e["t"] = jetzt
                if z[1] < 3: fehler("Preis-Verlauf", x)
            return
        with schloss: z[0] += 1; e["l"] = (e["l"] + [[n0, p]])[-VERLAUF_TAGE:]
    if a:
        with ThreadPoolExecutor(5) as ex: list(ex.map(eine, a[:VERLAUF_LAUF]))
        print("Reisen: Preis-Verlauf: %d von %d Hotels gemessen, %d Fehler, heute offen %d" % (z[0], len(S["vl"]), z[1], max(0, len(a) - z[0])))


def verlauf_kurz(e):
    """[Tag der Anreise, [erster Tag, Preis, Tage bis zur naechsten Aenderung, Preis, ...]], nur Aenderungen und der letzte Tag. Preis 0 heisst: an dem Tag gab es kein Angebot."""
    o, l = [], e["l"]
    for n, (t, p) in enumerate(l):
        if n and n < len(l) - 1 and p == l[n - 1][1]: continue
        o += [t if not o else t - vor, p]; vor = t
    return [e["v"], o]


def preise(S, O, netz, jetzt, bis):
    H = hotels(S, O); verlauf(S, O, H, netz, jetzt, min(bis, time.monotonic() + 20)); a = aufgaben(S, O, H, jetzt); offen = sum(1 for q in a if q[0][0] < 5); orte = {o["id"]: o for o in O["orte"]}
    if not a: return
    nr = {h[0]: h[1] for l in H.values() for h in l}; f = {i: saison(S["k"].get(i), orte[i])[0] for i in orte}; schloss, z = threading.Lock(), [0, 0, 0]; a = a[:300 if offen > 2000 else 240 if offen else 12]
    def eine(q):
        if time.monotonic() > bis: return
        _, i, d, m = q; mm = m or messmonat(f[i], jetzt); von, zu = woche(mm, jetzt)
        try: l = Q.hole_raten(netz, nr[d], d, von.isoformat(), zu.isoformat())
        except AQ.Pause: return
        except Exception as e:
            with schloss:
                z[2] += 1
                if z[2] < 3: fehler("Preis", e)
            return
        p = Q.glaubhaft(l) or 0
        with schloss:
            z[0] += 1; z[1] += p > 0
            if m: S["k"][i]["m"].setdefault("%02d" % m, {})[str(d)] = [p, jetzt]
            if not m or p and str(d) not in S["p"] and mm == messmonat(f[i], jetzt): S["p"][str(d)] = [p, mm, jetzt, len(l), l[0][0] if l else 0, l[-1][0] if l else 0]
    with ThreadPoolExecutor(6 if offen > 500 else 4) as ex: list(ex.map(eine, a))
    # Preise von Hotels, die es in keiner Liste mehr gibt, nach einem Vierteljahr vergessen
    for d in [d for d, x in S["p"].items() if int(d) not in nr and jetzt - x[2] > ALT_KARTE]: del S["p"][d]
    print("Reisen: %d Preise geholt (%d mit Angebot, %d Fehler), %d fehlen noch" % (z[0], z[1], z[2], max(0, offen - z[0])))


def entfernungen(S, i, H, fest, osm=None):
    """Meer und Strand je Unterkunft. Erst mit der groben Linie, mit OpenStreetMap genauer. [Meer, Strand, Sand, Name des Strandes, genau]"""
    M = S.setdefault("m", {}); l = [("", h[0], h[6], h[7], h[2]) for h in H.get(i, [])] + [("b", b[0], b[10], b[11], None) for b in ((S.get("b") or {}).get("l") or {}).get(i, [])]
    if osm is None: l = [q for q in l if q[0] + str(q[1]) not in M]
    if not l: return 0
    breite = l[0][2]; meer, strand = Q.Kueste(breite), Q.Kueste(breite)
    for g in (osm["kueste"] if osm and osm["kueste"] else fest.get(i, [])): meer.dazu(g)
    for g, info in (osm["strand"] if osm else []): strand.dazu(g, info)
    for art, d, la, lo, name in l:
        a, _ = meer.abstand(la, lo); b, info = strand.abstand(la, lo, 15000); info = info or ("", 0)
        M[art + str(d)] = [None if a is None else round(a), None if b is None else round(b), info[1], info[0], int(osm is not None)]
        if osm and name:
            s = Q.sterne_finden(la, lo, name, osm["sterne"])
            if s: S.setdefault("s", {})[str(d)] = s
    return len(l)


def karte(S, O, netz, jetzt, H, fest):
    """OpenStreetMap: je Lauf zwei Ziele, auf jedem der beiden Server eins. Klappt eins nicht, tauschen sie beim naechsten Mal."""
    C, M = S.setdefault("osm", {}), S.get("m") or {}; l_ = []
    for n, o in enumerate(O["orte"]):
        i = o["id"]; e = C.get(i, {}); l = [str(h[0]) for h in H[i]] + ["b" + str(b[0]) for b in ((S.get("b") or {}).get("l") or {}).get(i, [])]
        if not l or o.get("binnen") or jetzt - e.get("v", 0) < 3 * 3600 or i in ("malediven",): continue
        grob = sum(1 for d in l if not (M.get(d) or [0] * 5)[4]) / len(l)
        if e.get("t") and jetzt - e["t"] < ALT_KARTE and (grob < .1 or jetzt - e["t"] < TAG): continue
        l_.append(((bool(e.get("t")), e.get("n", 0), n), i))
    wahl = [i for _, i in sorted(l_)[:2]]; nr = S.get("osmnr", 0)
    def eins(q):
        n, i = q; p = [(h[6], h[7]) for h in H[i]] + [(b[10], b[11]) for b in ((S.get("b") or {}).get("l") or {}).get(i, [])]; la, lo = sorted(x[0] for x in p), sorted(x[1] for x in p)
        try: return Q.hole_osm(netz, [la[0] - .03, lo[0] - .04, la[-1] + .03, lo[-1] + .04], nr + n)
        except AQ.Pause: return None
        except Exception as x: return x
    with ThreadPoolExecutor(2) as ex: r = list(ex.map(eins, enumerate(wahl)))
    if any(not isinstance(osm, dict) for osm in r): S["osmnr"] = (nr + 1) % 2
    for i, osm in zip(wahl, r):
        e = C.setdefault(i, {}); e["v"] = jetzt
        if osm is None: continue
        if not isinstance(osm, dict): e["n"] = e.get("n", 0) + 1; fehler("Karte %s" % i, osm); continue
        n = entfernungen(S, i, H, fest, osm); C[i] = {"t": jetzt, "v": jetzt, "s": len(osm["sterne"]), "b": len(osm["strand"])}
        print("Reisen: Karte %s: %d Unterkuenfte, %d Straende, %d Hotels mit Sternen" % (i, n, len(osm["strand"]), len(osm["sterne"])))


def wetterpunkt(S, o, H):
    """Fuer das Wetter ein echtes Hotel nahe am Strand, mitten unter den anderen. Die Mitte einer Insel liegt oft im Gebirge, dort ist es zehn Grad kaelter."""
    l, M = H[o["id"]], S.get("m") or {}; nah = [h for h in l if (M.get(str(h[0])) or [None])[0] is not None and M[str(h[0])][0] <= 1000]
    if o.get("binnen") or o.get("stadt") or len(nah) < 5: nah = l
    nah = nah[:60]
    if len(nah) < 5: return tuple(o["p"])
    b = min(nah, key=lambda h: sorted(Q.km(h[6], h[7], x[6], x[7]) for x in nah)[len(nah) // 2]); return b[6], b[7]


def wetter(S, O, netz, jetzt, H):
    """Wetter der letzten drei Jahre (neue Ziele: zwei), je Lauf ein paar Ziele, das bleibt dann ein Jahr so stehen. Der Dienst zaehlt je zwei Wochen einen Abruf, darum gibt es eine Grenze fuer den Tag."""
    W = S.setdefault("w", {}); j = heute(jetzt).year; n = 0; Z = S.setdefault("wz", {}); tag = str(tagnr(heute(jetzt))); Z = S["wz"] = {tag: Z.get(tag, 0)}; offen = sum(1 for o in O["orte"] if not (W.get(o["id"]) or {}).get("t"))
    for o in O["orte"]:
        jahre = 2 if o.get("neu") else 3
        if Z[tag] > WETTER_TAG - 120: return
        if not H[o["id"]]: continue
        i = o["id"]; e = W.get(i, {}); la, lo = wetterpunkt(S, o, H)
        if e.get("t") and not e.get("o"):                                              # frueher zaehlte die Mitte des Ziels: weit weg vom neuen Punkt gilt das nicht mehr
            l = H[i][:40]; a = (sorted(h[6] for h in l)[len(l) // 2], sorted(h[7] for h in l)[len(l) // 2]) if len(l) > 4 and o["km"] < 80 else o["p"]
            if Q.km(*a, la, lo) <= 8: e["o"] = [round(a[0], 3), round(a[1], 3)]
        falsch = bool(e.get("t")) and not e.get("o"); neu = not e.get("t") or falsch or jetzt - e["t"] >= 330 * TAG
        if not neu and (e.get("meer") or o.get("binnen")) or jetzt - e.get("v", 0) < 4 * 3600 and not (falsch and not e.get("noch")): continue
        e = W.setdefault(i, {}); e["v"] = jetzt
        if falsch: e["noch"] = 1                                                        # einmal sofort neu messen, danach wie alle hoechstens alle vier Stunden
        try:
            if neu: Z[tag] += 26 * jahre; e.update(zip(("tag", "nacht", "sonne", "regen"), Q.hole_wetter(netz, la, lo, [j - jahre, j - 1])), t=jetzt, von=j - jahre, bis=j - 1, o=[round(la, 3), round(lo, 3)])
            if not o.get("binnen") and (neu or not e.get("meer")): Z[tag] += 26; e["meer"] = Q.hole_meer(netz, *(o.get("see") or (la, lo)), j - 1)
        except AQ.Pause: return
        except Exception as x: fehler("Wetter %s" % i, x)
        n += 1
        if n == (8 if offen > 20 else 3): return


def fahrten(S, O, netz, jetzt, bis):
    """Kilometer und Minuten mit dem Auto von allen Startorten zu allen Zielen, die man mit dem Auto erreicht. Wenige grosse Anfragen, danach zwei Monate Ruhe."""
    A = S.setdefault("au", {}); z = [o for o in O["orte"] if o.get("auto") and jetzt - (A.get(o["id"]) or {}).get("t", 0) > ALT_FAHRT]; st = O.get("start") or []
    if not z or not st or jetzt - A.get("v", 0) < 1800: return
    A["v"] = jetzt; n = 0
    for i in range(0, min(len(z), 200), 45):
        if time.monotonic() > bis: break
        t = z[i:i + 45]
        try: K, M = Q.hole_fahrten(netz, [s[2:4] for s in st], [o["p"] for o in t])
        except AQ.Pause: return
        except Exception as x: fehler("Fahrzeiten", x); break
        for j, o in enumerate(t): A[o["id"]] = {"t": jetzt, "k": [r[j] for r in K], "m": [r[j] for r in M]}; n += 1
        time.sleep(1.5 * AQ.ATEM)
    print("Reisen: Fahrzeiten fuer %d Ziele geholt" % n)


def amt(S, O, netz, jetzt):
    """Reisehinweise alle drei Stunden, Einreise-Regeln je Land einmal in der Woche."""
    A = S.setdefault("a", {}); laender = {l.get("amt", k) for k, l in O["laender"].items()} - {"DE"}
    if jetzt - A.get("t", 0) > 3 * 3600:
        try: A["l"] = Q.hole_hinweise(netz, laender); A["t"] = jetzt
        except AQ.Pause: return
        except Exception as x: return fehler("Reisehinweise", x)
    E = A.setdefault("e", {}); f = sorted((k for k in A.get("l", {}) if jetzt - (E.get(k) or {}).get("t", 0) > 7 * TAG or A["l"][k][3] > (E.get(k) or {}).get("t", 0)), key=lambda k: (E.get(k) or {}).get("t", 0))
    for k in f[:9]:
        try: E[k] = {**Q.hole_einreise(netz, A["l"][k][0]), "t": jetzt}
        except AQ.Pause: return
        except Exception as x: E.setdefault(k, {})["t"] = jetzt - 7 * TAG + 7200; fehler("Einreise %s" % k, x)


def ferien(S, netz, jetzt):
    F = S.setdefault("f", {}); h = heute(jetzt)
    if jetzt - F.get("t", 0) < 7 * TAG or jetzt - F.get("v", 0) < 3 * 3600: return
    F["v"] = jetzt
    try: F["l"] = Q.hole_ferien(netz, h.isoformat(), (h + timedelta(days=500)).isoformat()); F["t"] = jetzt
    except AQ.Pause: pass
    except Exception as x: fehler("Ferien", x)


def geldkurse(S, netz, jetzt):
    if jetzt - S.get("fxt", 0) < TAG: return
    try: S["fx"] = AQ.hole_fx(netz); S["fxt"] = jetzt
    except AQ.Pause: pass
    except Exception as x: fehler("Wechselkurse", x)


BNB_FASSUNG = "+sauna"                                       # hochzaehlen, wenn alle Listen noch einmal gelesen werden sollen
BNB_GELD = {"TR": "TRY", "TH": "THB", "ZA": "ZAR", "BR": "BRL", "MX": "MXN", "US": "USD", "GB": "GBP", "DK": "DKK", "NO": "NOK", "SE": "SEK", "CZ": "CZK", "HU": "HUF", "CH": "CHF", "JP": "JPY", "HK": "HKD", "SG": "SGD", "CA": "CAD", "AU": "AUD"}


def airbnbs(S, O, netz, jetzt, fest, sekunden):
    """Inside Airbnb: einmal am Tag nach neuen Listen sehen, je Lauf hoechstens eine grosse Datei lesen."""
    B = S.setdefault("b", {}); B.setdefault("l", {}); D = B.setdefault("d", {})
    if jetzt - B.get("t", 0) > TAG:
        try: B["quelle"] = Q.hole_bnb_liste(netz); B["t"] = jetzt
        except AQ.Pause: return
        except Exception as x: B["t"] = jetzt - TAG + 3600; fehler("Inside Airbnb", x)
    gebiet = {}
    for o in O["orte"]:
        for g in o.get("bnb", []): gebiet.setdefault(g, []).append(o)
    offen = [g for g in gebiet if g in B.get("quelle", {}) and (S.get("fx") or {"EUR": 1}).get(BNB_GELD.get(gebiet[g][0]["l"], "EUR")) and (D.get(g) or [""])[0] != B["quelle"][g][0] + BNB_FASSUNG and jetzt - (D.get(g) or ["", 0])[1] > 6 * 3600]
    if not offen: return
    g = min(offen, key=lambda g: (D.get(g) or ["", 0])[1]); datum, url = B["quelle"][g]; o = gebiet[g]; w = BNB_GELD.get(o[0]["l"], "EUR"); kurs = (S.get("fx") or {"EUR": 1}).get(w)
    if not kurs: return
    try: n, mit, l = Q.hole_bnbs(netz, url, [(x["id"], *x["p"], x["km"]) for x in o], kurs, 100 if o[0].get("neu") else 170, sekunden=sekunden)
    except Exception as x: D[g] = [(D.get(g) or [""])[0], jetzt, 0]; return fehler("Airbnbs %s" % g, x)
    D[g] = [datum + BNB_FASSUNG, jetzt, n]
    for i, t in l.items():
        if t: B["l"][i] = t; B.setdefault("stand", {})[i] = datum
    print("Reisen: Airbnbs %s vom %s: %d gelesen, behalten %s, passende mit Preis %d" % (g, datum, n, {i: len(t) for i, t in l.items()}, mit))


def fluege(S, O, netz, jetzt, token, bis):
    """Echte Flugpreise, wenn Devin ein Token hinterlegt hat: reihum alle Strecken und Monate."""
    F = S.setdefault("fl", {})
    if not token: return
    h = heute(jetzt); monate = ["%d-%02d" % (h.year + (h.month - 1 + i) // 12, (h.month - 1 + i) % 12 + 1) for i in range(11)]; ziele = []
    for o in O["orte"]:
        if o["f"][0] not in ziele: ziele.append(o["f"][0])
    a = []
    for x, ab in enumerate(O["ab"]):
        for y, z in enumerate(ziele):
            for n, m in enumerate(monate):
                e = (F.get(ab + z) or {}).get(m); t = e.get("t", 0) if e else 0
                if jetzt - t > 2.5 * TAG: a.append((t, x // 6, n, x, y, ab, z, m))
    z = [0, 0, 0]; schloss = threading.Lock()
    def eine(q):
        if time.monotonic() > bis: return
        try: r = Q.hole_fluege(netz, token, q[5], q[6], q[7])
        except AQ.Pause: return
        except Exception as x:
            with schloss:
                z[2] += 1
                if z[2] < 3: print("Reisen: Flugpreise gingen nicht (%s)" % type(x).__name__)        # nie den Text, dort koennte das Token stehen
            return
        with schloss: z[0] += 1; z[1] += bool(r); F.setdefault(q[5] + q[6], {})[q[7]] = {**r, "t": jetzt}
    with ThreadPoolExecutor(6) as ex: list(ex.map(eine, sorted(a)[:90]))
    for k in F:
        for m in [m for m in F[k] if m < monate[0]]: del F[k][m]
    print("Reisen: Fluege: %d Strecken und Monate gefragt, %d mit Preis, %d Fehler, %d offen" % (z[0], z[1], z[2], max(0, len(a) - z[0])))


def sammle(S, O, netz, jetzt, zeit):
    t0 = time.monotonic(); fest = Q.kueste_fest(FEST / "kueste.json.gz"); ende = t0 + zeit; S["_berge"] = bergliste()
    listen(S, O, netz, jetzt, t0 + zeit * .4)
    try: toepfe(S, O, netz, jetzt, t0 + zeit * .55)
    except Exception: print("Reisen: FEHLER bei den Toepfen\n" + traceback.format_exc()[-900:])
    H = hotels(S, O)
    for i in H: entfernungen(S, i, H, fest)
    geldkurse(S, netz, jetzt); w = [lambda: preise(S, O, netz, jetzt, ende - 6), lambda: karte(S, O, netz, jetzt, H, fest), lambda: wetter(S, O, netz, jetzt, H), lambda: amt(S, O, netz, jetzt), lambda: ferien(S, netz, jetzt), lambda: fahrten(S, O, netz, jetzt, ende - 8),
                                    lambda: airbnbs(S, O, netz, jetzt, fest, max(8, ende - time.monotonic() - 4)), lambda: fluege(S, O, netz, jetzt, os.environ.get("TRAVELPAYOUTS_TOKEN", "").strip(), ende - 6)]
    def sicher(f):
        try: f()
        except Exception: print("Reisen: FEHLER beim Sammeln\n" + traceback.format_exc()[-900:])
    with ThreadPoolExecutor(len(w)) as ex: list(ex.map(sicher, w))
    H = hotels(S, O)
    for i in H: entfernungen(S, i, H, fest)
    # Aufraeumen: Entfernungen und Sterne nur fuer das, was noch gezeigt wird
    da = {str(h[0]) for l in H.values() for h in l} | {"b" + str(b[0]) for l in S["b"]["l"].values() for b in l}
    for k in [k for k in S["m"] if k not in da]: del S["m"][k]
    S.pop("_berge", None); return H


# ================================================================ Ergebnis
SP_H = ("z", "d", "g", "n", "u", "r", "c", "la", "lo", "b", "f", "a", "s", "m", "t", "sa", "sn", "p", "pm", "pn", "e", "web")
SP_B = ("z", "d", "n", "a", "pe", "sz", "be", "p", "mn", "r", "c", "la", "lo", "b", "e", "sh", "m", "t")


def spalten(sp, zeilen): return {"sp": sp, "w": [list(x) for x in zip(*zeilen)] if zeilen else [[] for _ in sp]}


def werte_aus(S, O, H, jetzt):
    M, P, ST = S.get("m") or {}, S.get("p") or {}, S.get("s") or {}; hz, bz, orte, namen = [], [], [], []
    try:
        import ausstattung as AU
        hat = AU.Fertig().hat                                                            # Sauna, Pool und Co. laut eigener Website des Hauses
    except Exception as x: fehler("Ausstattung", x); hat = lambda k: (None, "")
    B = S.get("b") or {}; A = S.get("a") or {}
    for n, o in enumerate(O["orte"]):
        i = o["id"]; f, gemessen = saison((S.get("k") or {}).get(i), o); mitte = []
        for h in H[i]:
            u = h[3]; g = h[1]
            if o.get("neu"): u = re.match(r"g(\d+)-d\d+", u or ""); g = int(u[1]) if u else g; u = ""          # neue Ziele ohne die lange Adresse, Tripadvisor leitet von der kurzen weiter
            m = M.get(str(h[0])) or [None, None, 0, "", 0]; p = P.get(str(h[0])); basis = pm = pn = None
            if p and p[0]: k = f[p[1] - 1] or 1; basis, pm, pn = round(p[0] / k), p[1], p[3]; mitte.append(basis)
            elif p: basis = 0          # schon gefragt, aber keine Buchungsseite hatte ein Angebot
            if m[3] and m[3] not in namen: namen.append(m[3])
            hz.append([n, h[0], g, h[2], u, h[4], h[5], h[6], h[7], h[8], h[9], h[10], ST.get(str(h[0]), 0), m[0], m[1], m[2], namen.index(m[3]) if m[3] else -1, basis, pm, pn, *hat(h[0])])
        for b in B.get("l", {}).get(i, []):
            m = M.get("b" + str(b[0])) or [None, None]; bz.append([n, b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7], b[8], b[9], b[10], b[11], b[12], b[13], b[14], m[0], m[1]])
        w = (S.get("w") or {}).get(i, {}); q = {k: o[k] for k in ("id", "n", "l", "r", "p", "km", "f", "art", "i", "g", "d", "auto", "wo", "al", "hoch", "zeit") if k in o}; q.update({k: 1 for k in ("stadt", "binnen", "insel", "mi", "berg") if o.get(k)})
        q["s"] = f; q["sg"] = gemessen; q["nh"] = sum(1 for h in H[i] if not haus(h)); q["nw"] = sum(1 for h in H[i] if h[10] in (3, 5, 6)); q["nb"] = len(B.get("l", {}).get(i, [])); q["mp"] = sorted(mitte)[len(mitte) // 2] if len(mitte) > 4 else None
        if w.get("tag"): q["w"] = [w["tag"], w["nacht"], w["sonne"], w["regen"], w.get("meer")]
        if B.get("stand", {}).get(i): q["bs"] = B["stand"][i]
        if ((S.get("osm") or {}).get(i) or {}).get("t"): q["kt"] = 1          # Strandkarte ist da, vorher weiss die Seite nicht, wo Sand liegt
        orte.append(q)
    laender = {}
    for k, l in O["laender"].items():
        x = (A.get("l") or {}).get(l.get("amt", k)); e = (A.get("e") or {}).get(k) or {}; laender[k] = {**l, "hin": x[1:] if x else None, "ein": {q: e.get(q, "") for q in ("pass", "perso", "visum", "seite")} if e.get("pass") or e.get("visum") else None}
    fl = S.get("fl") or {}; ab = {}
    for k, v in fl.items():
        r = {m: [x.get(t) for t in "kml"] for m, x in v.items() if any(x.get(t) for t in "kml")}
        if r: ab.setdefault(k[:3], {})[k[3:]] = r
    import seite as SE, ki as KI
    try: ki = KI.adresse()
    except Exception: ki = None
    mit = sum(1 for h in hz if h[17]); stand = {"hotels": len(hz), "preis": mit, "sterne": sum(1 for h in hz if h[12]), "saison": sum(1 for q in orte if q["sg"]), "wetter": sum(1 for q in orte if "w" in q), "bnb": len(bz), "karte": sum(1 for v in (S.get("osm") or {}).values() if v.get("t")), "fluege": sum(len(x) for x in ab.values()), "hinweise": A.get("t", 0), "sauna": sum(1 for h in hz if (h[20] or 0) & 4096) + sum(1 for b in bz if b[14] & 4096), "web": sum(1 for h in hz if h[20] is not None)}
    w0 = next((w for w in (S.get("w") or {}).values() if w.get("von")), {})
    return {"D": {"bau": bau(), "ts": jetzt, "ki": ki, "laender": laender, "gruppen": O.get("gruppen") or {}, "start": [s[:4] for s in O.get("start") or []], "ab": O["ab"], "flughafen": O["flughafen"], "orte": orte, "ferien": (S.get("f") or {}).get("l") or {}, "flug": sorted(ab), "wj": [w0.get("von"), w0.get("bis")], "stand": stand},
            "hotels": {"ts": jetzt, "strand": namen, **spalten(SP_H, hz)}, "bnb": {"ts": jetzt, **spalten(SP_B, bz)}, "fluege": ab, "auto": {"ts": jetzt, "z": {o["id"]: [a["k"], a["m"]] for o in O["orte"] for a in [(S.get("au") or {}).get(o["id"])] if a}}, "verlauf": {"ts": jetzt, "w": {d: verlauf_kurz(e) for d, e in (S.get("vl") or {}).items() if e["l"]}}}


def bau():
    h = hashlib.sha1()
    for n in DATEIEN: h.update((WEB / n).read_bytes())
    return h.hexdigest()[:10]


def html_seite(kennung):
    import seite as SE
    lies = lambda n: (WEB / n).read_text(encoding="utf-8")
    css = "\n".join(lies(n) for n in ("seite.css", "aktien.css", "reisen.css", "wahl.css", "wischen.css", "anfrage.css", "hell.css", "konto.css", "himmel.css")).replace("__SCHRIFT_TAFEL__", SE._b64("tafel.woff2")).replace("__SCHRIFT_TEXT__", SE._b64("text.woff2")); s = lies("reisen.html").replace("__BAU__", kennung).replace("/*CSS*/", css)
    s = s.replace("/*HANDY*/", SE.handy())
    for a, *b in (("/*THREE*/", "three.min.js"), ("/*HAUS*/", "haus.js", "feste.js"), ("/*TERMINAL*/", "terminal.js"), ("/*KERN*/", "reisen_kern.js"), ("/*KARTE*/", "karte.js"), ("/*PLAN*/", "reisen_plan.js"), ("/*BERGE*/", "berge.js"), ("/*KASSE*/", "kasse.js"), ("/*WAHL*/", "wahl.js"), ("/*WISCHEN*/", "wischen.js"), ("/*ANFRAGE*/", "anfrage.js"), ("/*FRAGEN*/", "reisen_ki.js"), ("/*APP*/", "reisen.js"), ("/*KI*/", "ki.js")): s = s.replace(a, "\n".join(map(lies, b)))
    return s


def schreibe(ordner, E):
    p = Path(ordner); p.mkdir(parents=True, exist_ok=True); (p / "reisen").mkdir(exist_ok=True)
    (p / "reisen.html").write_text(html_seite(E["D"]["bau"]), encoding="utf-8"); (p / "reisen.json").write_text(js(E["D"]), encoding="utf-8"); (p / "reisen" / "hotels.json").write_text(js(E["hotels"]), encoding="utf-8"); (p / "reisen" / "airbnb.json").write_text(js(E["bnb"]), encoding="utf-8")
    for k, v in E["fluege"].items(): (p / "reisen" / ("flug_%s.json" % k)).write_text(js(v), encoding="utf-8")
    (p / "reisen" / "verlauf.json").write_text(js(E["verlauf"]), encoding="utf-8")
    (p / "reisen" / "auto.json").write_text(js(E["auto"]), encoding="utf-8")
    for n in ("karte.json", "ideen.json"):          # Landflaechen fuer die Weltkarte und Ideen fuer den Reiseplan, aendern sich nur von Hand
        if (FEST / n).exists(): (p / "reisen" / n).write_bytes((FEST / n).read_bytes())
    import ki_reisen as KR
    (p / "ki_reisen.json").write_text(js(KR.wissen(E)), encoding="utf-8")


def lauf(ordner, jetzt=None, zeit=100, netz=None, merken=True, neu=False):
    jetzt = int(jetzt or time.time()); O, S = lade_orte(), {} if neu else lade_stand(); netz = netz or AQ.Netz(S.setdefault("pausen", {}), jetzt, zeit)
    if not zeit: S["_berge"] = bergliste()
    H = sammle(S, O, netz, jetzt, zeit) if zeit else hotels(S, O); S.pop("_berge", None)
    E = werte_aus(S, O, H, jetzt); schreibe(ordner, E)
    if merken: sichere(S)
    s = E["D"]["stand"]; print("Reisen: %d Ziele, %d Hotels (%d mit Preis, %d mit Sternen), Saison gemessen %d, Wetter %d, Karte %d, Airbnbs %d, Fluege %s, mit Sauna %d" % (len(O["orte"]), s["hotels"], s["preis"], s["sterne"], s["saison"], s["wetter"], s["karte"], s["bnb"], s["fluege"] or "aus", s["sauna"]))
    return E, S


def start(ziel):
    """Geht etwas grundsaetzlich schief: erst der letzte gute Stand ohne neue Daten, dann die leere Seite. Beides ueberschreibt den gesammelten Stand nicht."""
    for was, dann in (({}, "neuer Versuch mit dem letzten guten Stand"), ({"zeit": 0, "merken": False}, "neuer Versuch ohne Daten"), ({"zeit": 0, "merken": False, "neu": True}, "die Reise-Seite fehlt diesmal")):
        try: return lauf(ziel, **was)
        except Exception: print("Reisen: FEHLER, %s\n%s" % (dann, traceback.format_exc()[-1500:]))


if __name__ == "__main__":
    t = time.time(); start(sys.argv[1] if len(sys.argv) > 1 else "public"); print("Reisen: fertig nach %.0f Sekunden" % (time.time() - t))
