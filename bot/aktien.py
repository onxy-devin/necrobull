"""Aktien-Zentrale fuer NecroBull: rund 9.000 Aktien, die es bei Trade Republic gibt, mit Kursen, Firmenzahlen, Meldungen, Pruefpunkten und Rangliste.

Laeuft nur auf GitHub, direkt nach der Bitcoin-Seite:   python bot/aktien.py public
Geht hier etwas schief, bleibt die Bitcoin-Seite heil. Jede Quelle wird einzeln geholt, faellt eine aus, gilt der letzte gute Stand.

aktien_quellen.py  holt alles: Yahoo (Kurse, Firmenzahlen, Ueberschriften), SEC (Pflichtmeldungen), EZB (Wechselkurse), FinanzNachrichten.de (Ueberschriften,
                   Analysten), Trade Republic (Liste der handelbaren Aktien), Wikipedia (was die Firma macht)
aktien_tiefe.py    rechnet die Pruefpunkte, die Noten und die Erfahrungswerte
aktien.py          fuehrt alles zusammen, macht die Rangliste und schreibt die Dateien fuer die Seite
Die Regel fuer die Rangliste ist mit echten Kursen von 2022 bis 2026 nachgerechnet, siehe bot/aktien/pruefung.json. Keine Anlageberatung."""
import bisect, copy, gzip, hashlib, json, math, os, struct, sys, time, traceback, urllib.error
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import aktien_quellen as Q
import aktien_tiefe as T
import welt as W
from aktien_quellen import NY, TAG, Netz, viele
from aktien_tiefe import TAGE, eu, groesse, kennzahlen

ORT = Path(__file__).resolve().parent
FEST = ORT / "aktien"
WEB = ORT / "web"
CACHE = Path.home() / ".cache" / "necrobull" / "aktien.json.gz"
SEITE = "https://onxy-devin.github.io/necrobull/"
MUT = {"r": 0.018, "n": 0.028, "m": 0.055}            # ruhig, normal, mutig: so stark darf eine Aktie an einem normalen Tag schwanken
LANG = 63                                             # ab so vielen Handelstagen Haltedauer zaehlt nur noch der Trend, darunter hilft ein kleiner Ruecksetzer mit
BEI_TR, KRYPTO, KLEBT, GENUG, VOLL, ALT, NEBEN, FREMD = 1, 2, 4, 8, 16, 32, 64, 128      # Merkmale je Aktie. NEBEN = zweite Notierung derselben Firma, FREMD = Fonds, Rohstoff oder Kryptowaehrung


# ================================================================ Firmen und Startkurse
ZONEN = {"NY": ("America/New_York", (9, 30), (16, 0)), "EU": ("Europe/Berlin", (9, 0), (17, 35)), "DE": ("Europe/Berlin", (8, 0), (22, 0)), "TYO": ("Asia/Tokyo", (9, 0), (15, 30)), "HK": ("Asia/Hong_Kong", (9, 30), (16, 10)), "SYD": ("Australia/Sydney", (10, 0), (16, 12)),
         "SIN": ("Asia/Singapore", (9, 0), (17, 10)), "BKK": ("Asia/Bangkok", (10, 0), (16, 40)), "JKT": ("Asia/Jakarta", (9, 0), (16, 15)), "NZ": ("Pacific/Auckland", (10, 0), (17, 0)), "JNB": ("Africa/Johannesburg", (9, 0), (17, 10)), "MEX": ("America/Mexico_City", (8, 30), (15, 0)),
         "SAO": ("America/Sao_Paulo", (10, 0), (18, 0)), "TLV": ("Asia/Jerusalem", (9, 45), (17, 35)), "KRY": ("UTC", (0, 0), (24, 0))}
ENDUNG = {"T": "TYO", "HK": "HK", "SS": "HK", "SZ": "HK", "AX": "SYD", "SI": "SIN", "BK": "BKK", "JK": "JKT", "NZ": "NZ", "JO": "JNB", "MX": "MEX", "SA": "SAO", "TA": "TLV", "TO": "NY", "V": "NY", "CN": "NY", "NE": "NY", "F": "DE", "SG": "DE", "MU": "DE", "BE": "DE", "DU": "DE", "HM": "DE", "HA": "DE"}


def markt(sym):
    """An welcher Boerse wird gehandelt? Entscheidet nur, wann neue Kurse zu erwarten sind."""
    return "KRY" if sym.endswith("-EUR") else ENDUNG.get(sym.rsplit(".", 1)[1], "EU") if "." in sym else "NY"


class Firma:
    __slots__ = ("sym", "name", "isin", "reg", "land", "br", "sek", "kap0", "cik", "tr", "krypto", "neben", "fremd", "markt")
    def __init__(s, z): s.sym, s.name, s.isin, s.reg, s.land, s.br, s.sek, s.kap0, s.cik, m = z; s.tr, s.krypto, s.neben, s.fremd = bool(m & BEI_TR), bool(m & KRYPTO), bool(m & NEBEN), bool(m & FREMD); s.markt = markt(s.sym)


def lade_firmen(S=None):
    """Feste Liste plus alles, was der Lauf selbst in der Liste von Trade Republic gefunden hat. Rueckgabe: Firmen, Branchen, Sektoren, Stand, Anzahl mit Startkursen."""
    d = json.loads((FEST / "firmen.json").read_text(encoding="utf-8")); F = [Firma(z) for z in d["firmen"]]; da = {f.sym for f in F}
    for z in ((S or {}).get("neu") or {}).values():
        if isinstance(z, list) and z[0] not in da: F.append(Firma(z)); da.add(z[0])
    return F, d["branchen"], d["sektoren"], d["stand"], d["start"]


def startkurse(firmen, anzahl):
    """Kurse der US-Aktien bis zum 16.12.2026, damit die Seite vom ersten Lauf an rechnen kann. {Kuerzel: Eintrag}"""
    b = gzip.decompress((FEST / "start.bin.gz").read_bytes()); n, m = struct.unpack_from("<HH", b, 0); tage = struct.unpack_from("<%dH" % m, b, 4); o = 4 + 2 * m; out = {}
    if n != anzahl: raise ValueError("Startkurse und Firmenliste passen nicht zusammen")
    for f in firmen[:n]:
        mx, um = struct.unpack_from("<ff", b, o); w = struct.unpack_from("<%dH" % m, b, o + 8); o += 8 + 2 * m
        t = [i for i, x in enumerate(w) if x]
        if t: out[f.sym] = {"ts": 0, "kt": tage[t[-1]] * TAG + 75600, "cur": "USD", "kap": f.kap0, "u": round(um), "d": [tage[i] for i in t], "c": [round(w[i] / 65000 * mx, 4) for i in t]}
    return out


# ================================================================ Kurse
def uebernimm_kurs(alt, neu, jetzt, fx, kap0=None):
    """Neue Kurse einsetzen. Der Boersenwert waechst mit dem Kurs mit (gleicher Tag in beiden Reihen, darum stoert kein Split)."""
    kap = alt.get("kap") if alt and alt.get("kap") else kap0; um = neu["um"] / fx[neu["cur"]] * fx["USD"] if neu["cur"] in fx else 0
    if alt and kap and kap > 0 and alt.get("d"):
        i = {n: k for k, n in enumerate(neu["d"])}
        for k in range(len(alt["d"]) - 1, max(-1, len(alt["d"]) - 30), -1):
            if alt["d"][k] in i: kap = kap * neu["c"][-1] / neu["c"][i[alt["d"][k]]]; break
    n = 452 if um >= 2e6 else 264                                          # wenig gehandelte Aktien brauchen kein zweites Jahr
    return {"ts": int(jetzt), "kt": neu["kt"], "cur": neu["cur"], "kap": round(kap, 4) if kap else kap, "u": round(um), "uv": neu.get("uv"), "dv": neu.get("dv") or [], "zt": neu.get("zt") or [], "d": neu["d"][-n:], "c": neu["c"][-n:]}


def schluss(m, jetzt):
    """(Boerse gerade offen?, Zeitpunkt des letzten Boersenschlusses). Feiertage kennt sie nicht, dann wird nur einmal umsonst nachgesehen."""
    if m == "KRY": return True, jetzt - jetzt % TAG
    z, a, e = ZONEN[m]; z = ZoneInfo(z); n = datetime.fromtimestamp(jetzt, z); offen = n.weekday() < 5 and a <= (n.hour, n.minute) < e
    for k in range(7):
        t = datetime(n.year, n.month, n.day, e[0], e[1], tzinfo=z) - timedelta(days=k)
        if t.weekday() < 5 and t.timestamp() <= jetzt: return offen, t.timestamp()
    return offen, jetzt - TAG


def faellige(firmen, K, wichtig, jetzt, hoechstens):
    """Welche Kurse muessen neu geholt werden? Erst die vorderen, denen ein Boersenschluss fehlt, dann alle ohne Kurs (grosse Firmen zuerst), dann der Rest.
    Kaum gehandelte Aktien nur alle paar Tage, sonst waeren es sinnlos viele Abrufe. Rueckgabe: Kuerzel, dazu wie viele insgesamt faellig sind."""
    L, zu = [], {m: schluss(m, jetzt) for m in ZONEN}
    for f in firmen:
        k = K.get(f.sym) or {}; offen, s = zu[f.markt]; ts = k.get("ts", 0); w = f.sym in wichtig
        if k.get("weg", 0) > jetzt - 7 * TAG: continue
        if not ts: L.append((1, "gmkw".index(groesse(k.get("kap") or f.kap0)) + (3 if f.neben else 0) - (4 if f.fremd else 0), f.sym))
        elif "dv" not in k and not f.fremd: L.append((1.5, -(k.get("u") or 0), f.sym))          # Kurse aus der alten Fassung: dort fehlen die Dividenden
        elif ts < s + 1200 < jetzt:
            u = k.get("u") or 0
            if w or jetzt - ts > (0 if u >= 2e6 or f.fremd else 2 if u >= 2e5 else 5) * TAG: L.append((0 if w else 2, ts, f.sym))
        elif offen and w and jetzt - ts > 2700: L.append((3, ts, f.sym))
    return [x[2] for x in sorted(L)[:hoechstens]], len(L)


# ================================================================ Rangliste, genau wie im Rueckwaertstest
def rang(x):
    """Prozentrang wie im Test: 0 = schlechtester, 1 = bester."""
    o = sorted(range(len(x)), key=lambda i: x[i]); r = [0.0] * len(x)
    for p, i in enumerate(o): r[i] = p / max(1, len(x) - 1)
    return r


def reihenfolge(zeilen, tage, mut, region=None, gross=None):
    """Rangliste nach der getesteten Regel. zeilen = [(Kennung, Branche, Region, Merkmale, a, b, r5, v250, s200, Groesse)]. Rueckgabe: Kennungen, bester zuerst.
    Diese Funktion gibt es genauso in bot/web/aktien.js (rangliste). Aendert sich hier etwas, muss es dort auch geaendert werden."""
    z = [q for q in zeilen if (region is None or q[2] == region) and (gross is None or q[9] == gross) and q[3] & BEI_TR and q[3] & GENUG and not q[3] & (KRYPTO | KLEBT | ALT | NEBEN | FREMD) and q[4] is not None and q[8] is not None and q[8] > 0 and q[7] <= MUT[mut]]
    if len(z) < 10: return []
    a, b, c = rang([q[4] for q in z]), rang([q[5] for q in z]), rang([-q[6] for q in z]); d = [(x + y) / 2 for x, y in zip(a, b)]
    p = d if tage >= LANG else [(2 * x + y) / 3 for x, y in zip(rang(d), c)]
    o = sorted(range(len(z)), key=lambda i: (-p[i], str(z[i][0]))); je, vorn, spaeter = {}, [], []
    for i in o:                                                           # hoechstens zwei aus derselben Branche in jeder Fuenfergruppe vorn
        k = z[i][1]; je[k] = je.get(k, 0) + 1; (vorn if je[k] <= 2 else spaeter).append(z[i][0])
    return vorn + spaeter


# ================================================================ Bilanz: jeder Vorschlag wird festgehalten
def bilanz_alt(B):
    """Eintraege aus der ersten Fassung (nur 1, 2 und 3 Monate) in die neue Form bringen."""
    for z in B["z"]:
        if isinstance(z.get("e"), list): z["e"] = {str(h): [v, a] for h, v, a in zip((21, 42, 63), z["e"], z.pop("a")) if v is not None}
        z.setdefault("r", "k")
    return B


def bilanz_fort(B, namen, listen, K, wert, genug, jetzt):
    """Nach jedem US-Boersenschluss die fuenf besten je Risiko merken, einmal fuer kurze (k) und einmal fuer lange Haltedauer (l), und nach jeder Haltedauer abrechnen.
    listen = {(k oder l, Risiko): Rangliste}. wert = Durchschnitt aller Aktien ueber dieselbe Zeit."""
    offen, zu = schluss("NY", jetzt); heute = datetime.fromtimestamp(zu, NY).date().isoformat(); neu = 0; us = [s for s in genug if markt(s) == "NY"]; frisch = sum(1 for s in us if K[s]["ts"] > zu) / max(1, len(us))
    if B.get("tag") != heute and not offen and jetzt - zu < 20 * 3600 and frisch > 0.9 and all(listen.values()):         # erst wenn fast alle Kurse von heute da sind
        laufend = {(z["s"], z["m"], z["r"]) for z in B["z"] if ("21" if z["r"] == "k" else "63") not in z["e"]}
        for (r, m), L in listen.items():
            for s in L[:5]:
                k = K[s]
                if (s, m, r) in laufend or jetzt - k["kt"] > 4 * TAG: continue
                B["z"].append({"s": s, "n": namen[s], "m": m, "r": r, "t": k["d"][-1], "p": k["c"][-1], "w": k["cur"], "e": {}}); neu += 1
        if neu or any(z["t"] * TAG > zu - TAG for z in B["z"]): B["tag"] = heute
    for z in B["z"]:
        H = [h for h in TAGE if (h < LANG) == (z["r"] == "k")]
        if str(H[-1]) in z["e"]: continue
        k = K.get(z["s"]); i = k["d"].index(z["t"]) if k and z["t"] in k.get("d", []) else None
        if i is None: continue
        z["j"] = round(100 * (k["c"][-1] / k["c"][i] - 1), 1)
        for h in H:
            if str(h) not in z["e"] and len(k["c"]) - 1 - i > h: z["e"][str(h)] = [round(100 * (k["c"][i + h] / k["c"][i] - 1), 1), wert(k["d"][i], k["d"][i + h])]
    B["z"] = [z for r in "kl" for z in [y for y in B["z"] if y["r"] == r][-900:]]; return neu


def durchschnitt(K, genug):
    """Funktion (Tag a, Tag b) -> mittlere Kursaenderung aller gut handelbaren Aktien in Prozent."""
    speicher = {}
    def f(a, b):
        if (a, b) not in speicher:
            x = []
            for s in genug:
                k = K[s]
                try: i, j = k["d"].index(a), k["d"].index(b)
                except ValueError: continue
                x.append(k["c"][j] / k["c"][i] - 1)
            speicher[a, b] = round(100 * sum(x) / len(x), 1) if len(x) > 50 else None
        return speicher[a, b]
    return f


# ================================================================ Ein Lauf
def lade_stand():
    try: return json.loads(gzip.decompress(CACHE.read_bytes()))
    except Exception: return {}


def sichere(S):
    """Erst in eine Nebendatei, dann tauschen: Wird der Lauf mittendrin abgebrochen, bleibt der alte Stand heil."""
    try: CACHE.parent.mkdir(parents=True, exist_ok=True); n = CACHE.with_name(CACHE.name + ".neu"); n.write_bytes(gzip.compress(json.dumps(S, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 4)); os.replace(n, CACHE)
    except Exception as e: print("Aktien: Zwischenspeicher nicht geschrieben (%s)" % e)


def js(o):
    """JSON ohne NaN und Unendlich, daran wuerde der Browser scheitern."""
    try: return json.dumps(o, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except ValueError: return json.dumps(endlich(o), ensure_ascii=False, separators=(",", ":"))


def endlich(o):
    if isinstance(o, float): return o if math.isfinite(o) else None
    if isinstance(o, dict): return {k: endlich(v) for k, v in o.items()}
    return [endlich(v) for v in o] if isinstance(o, (list, tuple)) else o


LANDVON = {"US": "USA", "CA": "Kanada", "DE": "Deutschland", "FR": "Frankreich", "GB": "Großbritannien", "JP": "Japan", "AU": "Australien", "SE": "Schweden", "CH": "Schweiz", "CN": "China", "IT": "Italien", "FI": "Finnland", "BM": "Bermuda", "NO": "Norwegen", "NL": "Niederlande", "ES": "Spanien", "HK": "Hongkong", "GR": "Griechenland", "BE": "Belgien",
           "PL": "Polen", "SG": "Singapur", "TH": "Thailand", "ID": "Indonesien", "ZA": "Südafrika", "DK": "Dänemark", "AT": "Österreich", "IL": "Israel", "MX": "Mexiko", "PT": "Portugal", "IE": "Irland", "LU": "Luxemburg", "HU": "Ungarn", "NZ": "Neuseeland", "BR": "Brasilien", "CZ": "Tschechien", "LT": "Litauen", "LV": "Lettland", "EE": "Estland", "SI": "Slowenien",
           "KY": "China", "JE": "Jersey", "GG": "Guernsey", "CY": "Zypern", "IS": "Island"}
EUROPA = set("DE FR GB SE CH IT FI NO NL ES GR BE PL DK AT PT IE LU HU CZ LT LV EE SI JE GG CY IS IM LI FO MT GI".split())
KANDIDATEN = {"DE000A426PD9": ("X5R.DE", "X5R.SG", "X5R.F", "X5R.MU", "FTG.VI")}      # FIT GROUP: ganz neu an der Boerse, falls die Suche sie noch nicht kennt


SPANNE = {-3: (200, 6000), -2: (10, 200), -1: (2, 10), -4: (0.3, 2), -5: (0.05, 0.3), -6: (0, 0.05)}          # Groessenklassen aus der Firmenliste, in Mrd. Dollar


def boersenwert(f, k, r, fx):
    """Boersenwert in Mrd. Dollar: Zahl der Aktien mal Kurs. None, wenn er nicht zum bisher bekannten Wert passt (zum Beispiel, weil ein Papier mehrere Aktien vertritt)."""
    n = (r.get("n") or r.get("jn") or [[0, 0]])[-1][1]
    if not n or not k.get("c") or k.get("cur") not in fx or f.markt == "NY" and f.isin.startswith("US") and f.land != "USA": return None
    w = float("%.5g" % (n * k["c"][-1] / fx[k["cur"]] * fx["USD"] / 1e9)); alt = k.get("kap") or f.kap0
    if alt and alt > 0: return w if 0.4 < w / alt < 2.5 else None
    a, b = SPANNE.get(int(alt or 0), (0.0002, 6000)); return w if 0.4 * a <= w <= 2.5 * b and w > 0.0002 else None


def neue_firma(isin, trname, r, branchen, sektoren):
    """Aus dem Suchergebnis eine Zeile wie in firmen.json machen."""
    s = r["sym"]; b = Q.branche_von(r.get("industrie") or ""); sek = Q.YSEKTOR.get(r.get("sektor") or "", "Sonstige"); reg = 0 if markt(s) == "NY" and "." not in s else 1 if isin[:2] in EUROPA else 2
    return [s, trname.strip()[:60], isin, reg, LANDVON.get(isin[:2], "Sonstige"), branchen.index(b), sektoren.index(sek), 0, 0, BEI_TR | (NEBEN if "(ADR" in trname else 0)]


def sammle(S, firmen, jetzt, netz, wichtig, branchen, sektoren):
    """Alle Quellen, jede fuer sich. S ist der Zwischenspeicher und wird hier fortgeschrieben."""
    M = S.setdefault("quellen", {}); K = S["k"]; fx = S["fx"]; bekannt = {f.sym: f for f in firmen}
    def ok(name, text): M[name] = [int(jetzt), text]
    def pech(name, e): print("Aktien: %s nicht abrufbar (%s: %s)" % (name, type(e).__name__, str(e)[:90]))
    if jetzt - M.get("Wechselkurse", [0])[0] > 6 * 3600 or "HKD" not in fx:
        try: fx = S["fx"] = Q.hole_fx(netz); ok("Wechselkurse", "Europäische Zentralbank")
        except Exception as e: pech("Wechselkurse", e)
    if (jetzt - M.get("Trade Republic", [0])[0] > 7 * TAG or "kand" not in S) and S.get("tr_versuch", 0) < jetzt - (6 * 3600 if "kand" in S else 1200):
        S["tr_versuch"] = int(jetzt)
        try: L = Q.hole_tr(netz); S["tr"] = Q.tr_abgleich(firmen, L); S["kand"] = Q.tr_kandidaten(firmen, L, S["tr"]); ok("Trade Republic", "%s Einträge in der offiziellen Liste" % eu(len(L))); print("Aktien: Liste von Trade Republic: %d Eintraege, %d Abweichungen, %d noch ohne Kuerzel" % (len(L), len(S["tr"]), len(S["kand"])))
        except Exception as e: pech("Trade Republic", e)
    # Kurse: der groesste Posten
    leer = sum(1 for f in firmen if not K.get(f.sym, {}).get("ts")); gut = 0; hol, alle = faellige(firmen, K, wichtig, jetzt, 420 if leer > 300 else 240)
    for s, r in viele(netz, "Yahoo", hol, lambda s: Q.hole_kurs(netz, s), 5, 0.3):
        if r and r.get("weg"): K.setdefault(s, {})["weg"] = int(jetzt)
        elif r:
            try: K[s] = uebernimm_kurs(K.get(s), r, jetzt, fx, bekannt[s].kap0); gut += 1
            except Exception as e: pech("Kurs " + s, e)
    if gut: ok("Kurse", "Yahoo Finance")
    isin = {(S.get("tr", {}).get(f.sym) or [f.isin])[0] for f in firmen}; F = S.setdefault("feed", {})
    for name, url in Q.FEEDS:
        if jetzt - F.get(name, 0) < (420 if name == "Meldungen" else 1500): continue
        try: n = Q.ordne_meldungen(S.setdefault("n", {}), S.setdefault("ana", {}), Q.hole_feed(netz, url), name, isin, jetzt); F[name] = int(jetzt); ok(name, "FinanzNachrichten.de"); print("Aktien: %d neue %s" % (n, name))
        except Exception as e: pech(name, e)
    # Firmenzahlen von Yahoo: die vorderen jede Woche, alle anderen einmal im Monat
    Z = S.setdefault("fz", {}); wann = lambda s: Z[s].get("ts", 0) if Z.get(s, {}).get("v") == Q.FASSUNG else 0          # Zahlen aus einer alten Fassung gelten als faellig
    L = [f for f in firmen if not f.fremd and K.get(f.sym, {}).get("ts") and jetzt - wann(f.sym) > (6 if f.sym in wichtig else 28) * TAG]; L.sort(key=lambda f: (f.sym not in wichtig, f.neben, wann(f.sym), -(K[f.sym].get("u") or 0))); n0 = nu = 0
    for s, r in viele(netz, "Yahoo Firmenzahlen", [f.sym for f in L[:130]], lambda s: Q.hole_zahlen(netz, s, jetzt), 4, 0.35):
        if not r: continue
        Z[s] = {"ts": int(jetzt), "v": Q.FASSUNG} if r.get("weg") else r; n0 += len(Z[s]) > 2; nu += "u" in r or "ju" in r
        w = boersenwert(bekannt[s], K[s], r, fx)
        if w: K[s]["kap"] = w
    if n0: ok("Firmenzahlen", "Yahoo Finance")
    # Neue Aktien aus der Liste von Trade Republic: Kuerzel suchen (mehr, sobald alle Kurse da sind)
    N, D = S.setdefault("neu", {}), S.get("kand", {}); L = [i for i in D if i not in N or isinstance(N[i], dict) and jetzt - N[i].get("nix", jetzt) > 30 * TAG]; L.sort(key=lambda i: (i not in KANDIDATEN, i[:2] not in ("DE", "US"), i)); n1 = 0
    for i, r in viele(netz, "Yahoo Suche", L[:30 if leer > 300 else 60], lambda i: Q.hole_kuerzel(netz, i), 3, 0.4):
        if r is None: continue
        if not r.get("sym"):
            for s in KANDIDATEN.get(i, ()):
                try: K[s] = uebernimm_kurs(None, Q.hole_kurs(netz, s), jetzt, fx); r = {"sym": s}; break
                except Exception: pass
        s = r.get("sym")
        if not s: N[i] = {"nix": int(jetzt)}
        elif s in bekannt: S.setdefault("tr", {})[s] = [i, 1]; N[i] = {"gleich": s}                       # die Firma ist schon da und hat nur eine neue ISIN
        else: N[i] = neue_firma(i, D[i], r, branchen, sektoren); bekannt[s] = Firma(N[i]); n1 += 1
    # SEC: Sammelblaetter mit Umsatz und Gewinn, dann einzelne Firmen
    R = S.setdefault("fr", {}); ciks = {f.cik for f in firmen if f.cik}; brauche = Q.rahmen_liste(jetzt); neu = 0
    for i, (tag, wann) in enumerate(brauche):
        s = tag + "|" + wann; alt = R.get(s, {}).get("ts", 0)
        if jetzt - alt < (TAG if i < 2 * len(Q.UMSATZ + Q.GEWINN) else 14 * TAG) or neu >= 5: continue
        try: R[s] = {"ts": int(jetzt), "d": Q.hole_rahmen(netz, tag, wann, ciks)}; neu += 1; ok("Umsatz und Gewinn (USA)", "US-Börsenaufsicht SEC"); time.sleep(0.2 * Q.ATEM)
        except urllib.error.HTTPError as e:
            if e.code == 404: R[s] = {"ts": int(jetzt), "d": {}}          # Blatt gibt es (noch) nicht
            else: pech("SEC " + s, e); break
        except Exception as e: pech("SEC " + s, e); break
    for s in [s for s in R if tuple(s.split("|")) not in set(brauche)]: del R[s]
    E = S.setdefault("sec", {}); L = [f for f in firmen if f.cik and f.markt == "NY" and jetzt - E.get(f.sym, {}).get("ts", 0) > (TAG if f.sym in wichtig else 12 * TAG)]
    L.sort(key=lambda f: (f.sym not in wichtig, E.get(f.sym, {}).get("ts", 0), -(K.get(f.sym, {}).get("u") or 0))); cik = {f.sym: f.cik for f in firmen}; n2 = 0
    for s, r in viele(netz, "SEC", [f.sym for f in L[:24]], lambda s: Q.hole_sec(netz, cik[s], jetzt), 3, 0.4):
        if r and not r.get("weg"): E[s] = r; n2 += 1
        elif r: E[s] = {"ts": int(jetzt), "z": [], "m": []}
    if n2: ok("Pflichtmeldungen", "US-Börsenaufsicht SEC")
    # Ueberschriften bei Yahoo Finance zu den vorderen Aktien, alle 8 Stunden, und zu den 300 am meisten gehandelten, zweimal am Tag
    Y = S.setdefault("ym", {}); vo = list(S.get("vorn", []))[:220]; viel = sorted((s for s in K if s in bekannt and not bekannt[s].fremd and not bekannt[s].neben), key=lambda s: -(K[s].get("u") or 0))[:300]; n4 = 0
    L = [s for i in range(300) for l, h in ((vo, 8), (viel, 12)) for s in l[i:i + 1] if s in bekannt and jetzt - Y.get(s, {}).get("ts", 0) > h * 3600]; L = list(dict.fromkeys(L))
    for s, r in viele(netz, "Yahoo Meldungen", L[:25], lambda s: {"z": Q.hole_meldungen(netz, s, bekannt[s].name)}, 3, 0.4):
        if r and "z" in r: Y[s] = {"ts": int(jetzt), "z": [x for x in r["z"] if jetzt - x[0] < 21 * TAG][:8]}; n4 += 1
    for s in [s for s in Y if jetzt - Y[s]["ts"] > 10 * TAG]: del Y[s]
    if n4: ok("Weitere Überschriften", "Yahoo Finance")
    # Wikipedia: in jedem Lauf ein paar Firmen, die vorderen zuerst
    Wi = S.setdefault("wiki", {}); L = [f for f in firmen if not f.fremd and not f.neben and jetzt - Wi.get(f.sym, [0])[0] > 45 * TAG]; L.sort(key=lambda f: (f.sym not in wichtig, -(K.get(f.sym, {}).get("u") or 0))); n3 = 0
    for f in L[:12]:
        try: r = Q.hole_wiki(netz, f.name); Wi[f.sym] = [int(jetzt)] + (r or []); n3 += bool(r); time.sleep(0.15 * Q.ATEM)
        except Exception as e: pech("Wikipedia", e); break
    if n3: ok("Was die Firma macht", "Wikipedia")
    print("Aktien: %d von %d faelligen Kursen, %d Firmenzahlen (%d mit Umsatz), %d neue Aktien (%d noch ohne Kuerzel), %d SEC-Blaetter, %d Firmen bei der SEC, %d mal Ueberschriften. Abrufe %s, Fehler %s, Pausen %s" % (gut, alle, n0, nu, n1, sum(1 for i in D if i not in N), neu, n2, n4, netz.gut, {k: {c: v.count(c) for c in set(v)} for k, v in netz.schlecht.items()}, {k: int(v - jetzt) // 60 for k, v in netz.p.items() if v > jetzt}))


def werte_aus(S, firmen, branchen, sektoren, jetzt):
    """Kennzahlen, Prozentraenge, Branchen. Rueckgabe: je Aktie alle Angaben, Zeilen fuer die Rangliste, Branchen, Bereiche."""
    K, fx, tr, X, Z, neu, krank, fehl = S["k"], S["fx"], S.get("tr", {}), {}, [], {}, S.get("krank", {}), []
    for f in firmen:                                                       # juengster Kurs je Boerse: Wer weit dahinter liegt, wurde noch nicht aufgefrischt und kommt nicht in die Rangliste
        k = K.get(f.sym)
        if k and k.get("c"): neu[f.markt] = max(neu.get(f.markt, 0), k["kt"])
    for f in firmen:
        k = K.get(f.sym)
        if not k or not k.get("c") or f.sym in krank: continue
        z = rate = None
        with T.einzeln(f.sym, fehl):
            z = kennzahlen(k["c"]); rate = fx.get(k["cur"])
            if z and not (k["c"][-1] > 0 and all(math.isfinite(v) for v in z.values() if isinstance(v, float))): z = None; raise ValueError("unbrauchbare Kurse")
        if not z or not rate: continue
        eur = k["c"][-1] / rate; usd = eur * fx["USD"]; kap = k.get("kap") or f.kap0; g = groesse(kap); isin, da = tr.get(f.sym, [f.isin, int(f.tr)]); alt = jetzt - k["kt"] > 16 * TAG or k["kt"] < neu[f.markt] - 4.5 * TAG
        voll = not f.fremd and g != "w" and len(k["c"]) >= 252 and (k.get("u") or 0) >= {"g": 2e7, "m": 1e7, "k": 3e6}[g] and usd >= (5 if f.reg == 0 else 0.3 if g in "gm" else 1)
        m = (BEI_TR if da else 0) | (KRYPTO if f.krypto else 0) | (KLEBT if z["klebt"] and not f.fremd else 0) | (GENUG if voll else 0) | (ALT if alt else 0) | (NEBEN if f.neben else 0) | (FREMD if f.fremd else 0)
        X[f.sym] = dict(f=f, k=k, z=z, m=m, isin=isin, kap=kap, gr=g, cur=k["cur"], eur=eur, fremd=f.fremd); Z.append((f.sym, f.br, f.reg, m) + tuple(r3(z[n]) for n in ("a", "b", "r5", "v250", "s200")) + (g,))
    if fehl: raise T.Kaputt(fehl)
    feld = [q for q in Z if q[3] & GENUG and not q[3] & (NEBEN | ALT) and q[4] is not None]; oa, ob = sorted(q[4] for q in feld), sorted(q[5] for q in feld)
    for x in X.values():
        if x["z"]["a"] is not None and oa and not x["fremd"]: x["pa"], x["pb"] = bisect.bisect_left(oa, x["z"]["a"]) / len(oa), bisect.bisect_left(ob, x["z"]["b"]) / len(ob)
    def gruppe(feld_, namen):
        g = {}
        for x in X.values():
            if x["m"] & GENUG and not x["m"] & (KRYPTO | ALT | NEBEN): g.setdefault(getattr(x["f"], feld_), []).append(x)
        out = {}
        for i, L in g.items():
            r = lambda n: sum(y["z"][n] for y in L if y["z"][n] is not None) / max(1, sum(1 for y in L if y["z"][n] is not None)); out[i] = {"n": namen[i], "z": len(L), "r21": r("r21"), "r126": r("r126"), "r252": r("r252"), "ueber": sum(1 for y in L if (y["z"]["s200"] or 0) > 0) / len(L)}
        return out
    br, se = gruppe("br", branchen), gruppe("sek", sektoren)
    for x in X.values(): b = br.get(x["f"].br); x["branche"] = (b["r126"], b["z"], b["n"]) if b else None
    return X, Z, br, se


def ergaenze(X, S, genug, jetzt):
    """Meldungen, Analysten, Firmenzahlen und SEC zu jeder Aktie, dann Pruefpunkte, Noten und Erfahrungswerte."""
    fx = S["fx"]; E = T.lade_erfahrung(FEST); heute = int(jetzt // TAG); fr = S.get("fr", {}); usd = fx["USD"]; fehl = []
    for s, x in X.items():
        with T.einzeln(s, fehl):
            f, k = x["f"], x["k"]; sec = S.get("sec", {}).get(s) or {}; z = sec.get("z") or [q for q in k.get("zt") or [] if q <= jetzt]
            n = [q + ["FinanzNachrichten.de"] for q in S.get("n", {}).get(x["isin"], []) if not Q.nebensache(q[1])] if x["isin"] else []; da = {q[1] for q in n}
            x["news"] = sorted(n + [q for q in (S.get("ym", {}).get(s) or {}).get("z", []) if q[1] not in da and Q.passt(q[1], f.name, s)], key=lambda q: -q[0])[:14]
            x["ana"], x["sec"] = S.get("ana", {}).get(x["isin"], []) if x["isin"] else [], {**sec, "m": Q.pflicht(sec.get("m"))}; x["naechste"] = min([q for q in k.get("zt") or [] if q > jetzt - 2 * TAG], default=None) or Q.naechste_zahlen(z, jetzt); x["reakt"] = Q.reaktionen(z, k["d"], k["c"])
            x["zahlen"] = {} if x["fremd"] else T.zahlen(S.get("fz", {}).get(s), fx, Q.firmenzahlen(fr, f.cik, jetzt, x["branche"] is not None and x["branche"][2] in T.FINANZ) if f.cik and fr else None, (k["dv"], heute, k["c"][-1]) if k.get("dv") is not None else None, x["kap"] * 1e9 / usd if x["kap"] and x["kap"] > 0 else None)
            x["gefragt"] = bool(x["news"]) or jetzt - (S.get("ym", {}).get(s) or {}).get("ts", 0) < 5 * TAG          # haben wir ueberhaupt nach Meldungen gefragt?
            w = S.get("wiki", {}).get(s, [0])[1:]; x["wiki"] = [Q.ganze_saetze(w[0])] + w[1:] if w else []
    if fehl: raise T.Kaputt(fehl)
    V = T.vergleich(X, genug)
    for s, x in X.items():
        with T.einzeln(s, fehl):
            x["pruef"] = P = T.pruefe(x, jetzt, V, usd); x["pro"], x["con"] = T.sortiert(P, 1), T.sortiert(P, -1); x["zahl"] = T.zaehle(P)
            x["noten"] = None if x["fremd"] else T.noten(x, V); v = x["z"]["v250"] or x["z"]["va"]
            x["erf"] = (T.erfahrung(E, x.get("pa"), x.get("pb"), x["z"]["v250"], x["gr"]) if not x["fremd"] else None) or T.schwankband(v)
    if fehl: raise T.Kaputt(fehl)
    return V


def termine(jetzt):
    """Grosse Wirtschaftstermine der naechsten 12 Monate, mit der Wirkung auf Aktien."""
    A = {"cpi": ("US-Inflation", "Höher als erwartet drückt meistens auf Aktien."), "jobs": ("US-Arbeitsmarkt", "Sehr starke Zahlen sprechen gegen niedrigere Zinsen, das bremst oft."), "fomc": ("Zinsentscheid der Fed", "Der wichtigste Termin für alle Aktien. Niedrigere Zinsen helfen meistens.")}
    return [[t, A[a][0], A[a][1]] for t, a in W.feste_termine() if jetzt - 3600 < t < jetzt + 368 * TAG]


def r3(v): return None if v is None else float("%.4g" % v)


def pausen(S):
    """Merkliste der Pausen. Nach einer Aenderung an den Abrufen (Nummer hochzaehlen) gelten alte Pausen nicht mehr."""
    if S.get("abruf") != 3: S["abruf"] = 3; S["pause"] = {}
    return S.setdefault("pause", {})


FX0 = {"EUR": 1.0, "USD": 1.0707, "GBP": 0.83743, "CHF": 0.9277, "SEK": 11.2465, "DKK": 7.4757, "NOK": 10.6535, "PLN": 4.4253, "JPY": 163.0, "HKD": 8.35, "AUD": 1.63, "CAD": 1.48, "SGD": 1.40}      # nur fuer den allerersten Lauf ohne Netz


def lauf(ordner, jetzt=None, zeit=110, netz=None, neu=False, merken=True):
    """neu = ohne den gesammelten Stand rechnen (Notfall). merken = am Ende sichern, aber nur, wenn alles geklappt hat."""
    jetzt = jetzt or time.time(); S = {} if neu else lade_stand(); firmen, branchen, sektoren, stand, anzahl = lade_firmen(S)
    if not S.get("k"): S = {"k": {}}; print("Aktien: Zwischenspeicher leer, starte mit den Kursen vom %s" % stand)
    if any(f.sym not in S["k"] for f in firmen[:anzahl]): S["k"].update({s: k for s, k in startkurse(firmen, anzahl).items() if not S["k"].get(s, {}).get("c")})
    S.setdefault("fx", dict(FX0)); netz = netz or Netz(pausen(S), jetzt, zeit)
    try: P = json.loads(netz.hole("eigene Seite", SEITE + "aktien_bilanz.json")) if not S.get("bil") else None
    except Exception: P = None
    B = bilanz_alt(S.setdefault("bil", P if P and isinstance(P.get("z"), list) else {"z": [], "seit": int(jetzt)}))
    try: sammle(S, firmen, jetzt, netz, set(S.get("vorn", [])), branchen, sektoren)
    except Exception: print("Aktien: Beim Sammeln ging etwas schief, es geht mit dem letzten Stand weiter\n" + traceback.format_exc()[-900:])
    firmen = lade_firmen(S)[0]; uhr = time.time(); S["krank"] = {s: t for s, t in S.get("krank", {}).items() if t > jetzt - 3 * TAG}; B0 = copy.deepcopy(B)
    import ki_aktien as KA
    for runde in range(6):          # Laesst sich eine Aktie nicht rechnen, bleibt nur sie 3 Tage draussen, und alle anderen werden noch einmal gerechnet
        B = S["bil"] = copy.deepcopy(B0)
        try:
            X, Z, br, se = werte_aus(S, firmen, branchen, sektoren, jetzt)
            L = {(a, g, r, q): reihenfolge(Z, 21 if a == "k" else 126, g, r, q) for a in "kl" for g in MUT for r in (None, 0, 1, 2) for q in (None, "g", "m", "k")}
            haupt = [L[a, g, None, None][:45] for a in "kl" for g in MUT]; S["vorn"] = list(dict.fromkeys([s for i in range(45) for l in haupt for s in l[i:i + 1]] + [s for l in L.values() for s in l[:10]] + [x["f"].sym for x in sorted(X.values(), key=lambda x: -(x["k"].get("u") or 0))[:60]] + [f.sym for f in firmen if f.fremd]))
            genug = [q[0] for q in Z if q[3] & GENUG and not q[3] & (NEBEN | ALT) and q[4] is not None]; namen = {f.sym: f.name for f in firmen}; kurz = {(a, g): L[a, g, None, None] for a in "kl" for g in MUT}
            neu = bilanz_fort(B, namen, kurz, S["k"], durchschnitt(S["k"], genug), genug, jetzt); V = ergaenze(X, S, genug, jetzt)
            if (S.get("ki_ab") or [0])[0] != KA.TIEF["v"]: S["ki_ab"] = [KA.TIEF["v"], int(jetzt)]          # neue Anweisungen fuer die KI: aeltere Pruefungen gelten nicht mehr
            D = schreibe(ordner, S, firmen, X, br, se, branchen, sektoren, B, jetzt); KA.schreibe({**D, "markt": V["markt"]}, X, kurz, ordner, jetzt)
            break
        except T.Kaputt as e:
            print("Aktien: FEHLER bei einzelnen Aktien, sie bleiben 3 Tage draussen: %s" % e)
            if runde == 5 or len(e.l) > 300: raise
            S["krank"].update({s: int(jetzt) for s, _ in e.l})
    if merken: sichere(S)
    print("Aktien: %d auf der Liste, %d mit Kurs, davon %d frisch, %d gut handelbar, %d mit Firmenzahlen, %d Vorschlaege in der Bilanz (%d neu), gerechnet in %.0f s. Vorn (1 Monat, mittel): %s" % (len(firmen), len(X), sum(1 for x in X.values() if x["k"]["ts"]), len(genug), sum(1 for x in X.values() if x["zahlen"].get("bis")), len(B["z"]), neu, time.time() - uhr, ", ".join(namen[s] for s in kurz["k", "n"][:5])))
    return D, X, kurz, S


# Merkmale in Spalte m: die acht oben, dazu ab Bit 8 die Groesse der Firma (0 gross, 1 mittel, 2 klein, 3 winzig)
SPALTEN = ("s", "n", "isin", "reg", "land", "br", "sek", "kap", "eur", "cur", "m", "a", "b", "r5", "r21", "r126", "r252", "v250", "s200", "kt", "nz", "nn")      # Spalten der Tabelle, dieselbe Reihenfolge steht in aktien.json


def schreibe(ordner, S, firmen, X, br, se, branchen, sektoren, B, jetzt):
    """Alle Dateien fuer die Seite: aktien.json (Tabelle der gut handelbaren), aktien_mehr.json (alle uebrigen), aktien_test.json (Test und Rueckblick),
    aktien/<Kuerzel>.json (eine Aktie), aktien_bilanz.json, aktien.html"""
    import ki as KI
    ordner = Path(ordner); (ordner / "aktien").mkdir(parents=True, exist_ok=True); laender = sorted({f.land for f in firmen}); waehr = sorted({x["cur"] for x in X.values()}); li, wi = {l: i for i, l in enumerate(laender)}, {w: i for i, w in enumerate(waehr)}; haupt, rest, fehl = [], [], []
    for f in firmen:
        s, x = f.sym, X.get(f.sym)
        if not x: rest.append([s, f.name, f.isin, f.reg, li[f.land], f.br, f.sek, f.kap0 or None, None, None, (BEI_TR if f.tr else 0) | (NEBEN if f.neben else 0) | (FREMD if f.fremd else 0) | "gmkw".index(groesse(f.kap0)) << 8] + [None] * 8 + [0, 0, 0]); continue
        with T.einzeln(s, fehl):
            k, q = x["k"], x["z"]
            z = [s, f.name, x["isin"], f.reg, li[f.land], f.br, f.sek, r3(x["kap"]), float("%.6g" % x["eur"]), wi[x["cur"]], x["m"] | "gmkw".index(x["gr"]) << 8] + [r3(q[n]) for n in ("a", "b", "r5", "r21", "r126", "r252")] + [r3(q["v250"] or (q["va"] if x["fremd"] else None)), r3(q["s200"]), int(k["kt"]), x["naechste"] or 0, len(x["news"])]
            if any(isinstance(v, float) and not math.isfinite(v) for v in z): raise ValueError("unendliche Zahl")
            (haupt if x["m"] & (GENUG | FREMD) else rest).append(z)
            c = k["c"][-252:]; mx = max(c); d = k["d"][-252:]; a = k["c"]; n = len(a); sm = [sum(a[i - 199:i + 1]) / 200 if i >= 199 else None for i in range(max(0, n - 252), n, 5)]        # Schnitt der letzten 200 Tage, jeder fuenfte Punkt genuegt
            x["eins"] = {"s": s, "ts": int(jetzt), "kt": k["kt"], "px": k["c"][-1], "c": [round(y / mx * 9999) for y in c], "mx": float("%.6g" % mx), "l": [y and round(y / mx * 9999) for y in sm], "d0": d[0], "d": [b - a for a, b in zip(d, d[1:])], "pro": x["pro"], "con": x["con"], "neutral": [q[2] for q in x["pruef"] if q[1] == 0], "zahl": x["zahl"],
                         "noten": x["noten"], "erf": x["erf"], "zahlen": x["zahlen"], "reakt": x["reakt"], "naechste": x["naechste"], "sec": x["sec"].get("m", []), "news": x["news"], "ana": x["ana"], "wiki": x["wiki"], "rueck": r3(q["rueck"]), "wo": q["wo"], "u": round((k.get("u") or 0) / S["fx"]["USD"])}
    if fehl: raise T.Kaputt(fehl)
    import aktien_dividende as AD
    try: dividende = AD.liste(X, int(jetzt // TAG), lambda x: not x["fremd"] and x["m"] & BEI_TR and not x["m"] & (KRYPTO | ALT | NEBEN | KLEBT) and (x["m"] & GENUG or x["gr"] in "gm"))
    except Exception: dividende = None; print("Aktien: Dividenden-Liste ging diesmal nicht\n" + traceback.format_exc()[-700:])
    for x in X.values():
        if x.get("eins") is not None and x.get("div"): x["eins"]["div"] = {**x["div"], "l": [[a, r3(b)] for a, b in (x["k"].get("dv") or [])[-9:]], "cur": x["cur"]}
    nach = {x["isin"]: s for s, x in X.items() if x["isin"]}; news = sorted([[n[0], nach[i], n[1], n[2], "FinanzNachrichten.de"] for i, l in S.get("n", {}).items() if i in nach for n in l if not Q.nebensache(n[1])], reverse=True)[:40]; ana = sorted([[a[0], nach[i]] + a[1:] for i, l in S.get("ana", {}).items() if i in nach for a in l], reverse=True)[:40]
    g = lambda G: sorted([[b["n"], b["z"], r3(b["r21"]), r3(b["r126"]), r3(b["r252"]), r3(b["ueber"])] for b in G.values() if b["n"] != "Sonstige"], key=lambda y: -y[3]); spalte = lambda L: [list(q) for q in zip(*L)] if L else [[] for _ in SPALTEN]
    fertig = [z for z in B["z"] if z["r"] == "k" and "21" in z["e"]]; test = {"pruefung": json.loads((FEST / "pruefung.json").read_text(encoding="utf-8")), "rueckblick": json.loads((FEST / "rueckblick.json").read_text(encoding="utf-8"))}
    D = {"v": 2, "ts": int(jetzt), "kt": max((x["k"]["kt"] for x in X.values()), default=0), "ki": KI.adresse(), "kiab": (S.get("ki_ab") or [0, 0])[1], "usd": S["fx"]["USD"], "laender": laender, "waehrungen": waehr, "branchen": branchen, "sektoren": sektoren, "sp": SPALTEN, "w": spalte(haupt), "anz": {"alle": len(haupt) + len(rest), "tr": sum(1 for z in haupt + rest if z[10] & BEI_TR), "mehr": len(rest)},
         "br": g(br), "se": g(se), "news": news, "ana": ana, "termine": termine(jetzt), "quellen": [[k] + v for k, v in sorted(S.get("quellen", {}).items())], "bilanz": {"seit": B.get("seit"), "n": len(B["z"]), "fertig": len(fertig), "plus": sum(1 for z in fertig if z["e"]["21"][0] > 0)}, "bau": bau()}
    for name, o in (("aktien.json", D), ("aktien_mehr.json", {"ts": int(jetzt), "laender": laender, "waehrungen": waehr, "w": spalte(rest)}), ("aktien_test.json", test), ("aktien_bilanz.json", B)) + ((("aktien_dividende.json", {"ts": int(jetzt), "sp": AD.SPALTEN, "w": dividende}),) if dividende else ()): (ordner / name).write_text(js(o), encoding="utf-8")
    (ordner / "aktien.html").write_text(html_seite(D["bau"]), encoding="utf-8"); return {**D, **test, "bilanz": B}


# ================================================================ Die Seite selbst
DATEIEN = ("aktien.html", "seite.css", "aktien.css", "hell.css", "konto.css", "himmel.css", "handy.js", "himmel.js", "klang.js", "konto.js", "haus.js", "feste.js", "firma.js", "aktien.js", "ki.js")
def bau():
    h = hashlib.sha1()
    for n in DATEIEN: h.update((WEB / n).read_bytes())
    return h.hexdigest()[:10]


def html_seite(kennung):
    import seite as SE
    lies = lambda n: (WEB / n).read_text(encoding="utf-8")
    css = (lies("seite.css") + "\n" + lies("aktien.css") + lies("hell.css") + lies("konto.css") + lies("himmel.css")).replace("__SCHRIFT_TAFEL__", SE._b64("tafel.woff2")).replace("__SCHRIFT_TEXT__", SE._b64("text.woff2"))
    s = lies("aktien.html").replace("__BAU__", kennung).replace("/*CSS*/", css)
    s = s.replace("/*HANDY*/", SE.handy())
    for a, *b in (("/*THREE*/", "three.min.js"), ("/*HAUS*/", "haus.js", "feste.js"), ("/*FIRMA*/", "firma.js"), ("/*APP*/", "aktien.js"), ("/*KI*/", "ki.js")): s = s.replace(a, "\n".join(map(lies, b)))
    return s


def start(ziel):
    """Geht etwas grundsaetzlich schief: erst der letzte gute Stand ohne neue Daten, dann die Startkurse. Beides ueberschreibt den gesammelten Stand nicht."""
    for was, dann in (({}, "neuer Versuch mit dem letzten guten Stand"), ({"zeit": 0, "merken": False}, "neuer Versuch mit den Startkursen"), ({"zeit": 40, "neu": True, "merken": False}, "die Seite kommt diesmal ohne Zahlen")):
        try: return lauf(ziel, **was)
        except Exception: print("Aktien: FEHLER, %s\n%s" % (dann, traceback.format_exc()[-1500:]))
    Path(ziel).mkdir(exist_ok=True); (Path(ziel) / "aktien.html").write_text(html_seite(bau()), encoding="utf-8")


if __name__ == "__main__":
    t = time.time(); start(sys.argv[1] if len(sys.argv) > 1 else "public")
    print("Aktien: fertig nach %.0f Sekunden" % (time.time() - t))
