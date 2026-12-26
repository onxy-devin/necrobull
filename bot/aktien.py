"""Aktien-Zentrale fuer NecroBull: sammelt Kurse, Meldungen und Firmenzahlen und rechnet daraus Punkte, Gruende und Risiken.

Laeuft nur auf GitHub, direkt nach der Bitcoin-Seite:   python bot/aktien.py public
Geht hier etwas schief, bleibt die Bitcoin-Seite heil. Jede Quelle wird einzeln geholt, faellt eine aus, gilt der letzte gute Stand.

Quellen (alle oeffentlich, ohne Schluessel): Yahoo (Kurse), SEC (Pflichtmeldungen und Umsatz und Gewinn der US-Firmen),
EZB (Wechselkurse), FinanzNachrichten.de (Ueberschriften und Analysten, nur Ueberschrift, Quelle, Zeit und Link),
Trade Republic (Liste der handelbaren Aktien), Wikipedia (ein, zwei Saetze, was die Firma macht, mit Link). Startkurse bis 16.12.2026 liegen in bot/aktien/ (oeffentliche Nasdaq-Tageslisten).
Die Punkte-Regel ist mit echten Kursen von 2022 bis 2026 nachgerechnet, siehe bot/aktien/pruefung.json. Keine Anlageberatung."""
import bisect, email.utils, gzip, hashlib, html, io, json, math, re, struct, sys, threading, time, traceback, urllib.error, urllib.request, zlib
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import welt as W

ORT = Path(__file__).resolve().parent
FEST = ORT / "aktien"
WEB = ORT / "web"
CACHE = Path.home() / ".cache" / "necrobull" / "aktien.json.gz"
SEITE = "https://onxy-devin.github.io/necrobull/"
NY, BERLIN = ZoneInfo("America/New_York"), ZoneInfo("Europe/Berlin")
UA = {"User-Agent": "Mozilla/5.0 (compatible; necrobull-dashboard)", "Accept": "*/*"}
UA_SEC = {"User-Agent": "NecroBull onxy-devin@users.noreply.github.com", "Accept-Encoding": "gzip, deflate"}      # genau diese Angaben verlangt die SEC: wer fragt, und gepackte Antworten
TAG, ATEM = 86400, 1.0                                # ATEM: Pausen zwischen den Abrufen (im Test 0)
MUT = {"r": 0.018, "n": 0.028, "m": 0.055}            # ruhig, normal, mutig: so stark darf eine Aktie an einem normalen Tag schwanken
TAGE = {1: 21, 2: 42, 3: 63}                          # Haltedauer in Handelstagen
BEI_TR, KRYPTO, KLEBT, GENUG, VOLL, ALT = 1, 2, 4, 8, 16, 32          # Merkmale je Aktie


# ================================================================ Holen
class Pause(Exception): pass


class Netz:
    """Holt Adressen, zaehlt mit und macht Pause, sobald eine Seite "zu viel" sagt."""
    @staticmethod
    def grund(wer, e):
        """Was die Seite zur Absage schreibt, kurz ins Protokoll. So sieht man, ob es an der Angabe, am Tempo oder an der Adresse liegt."""
        try: b = e.read(6000); b = gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b; tx = re.sub(r"\s+", " ", re.sub(r"<(script|style).*?</\1>|<[^>]+>", " ", b.decode("utf-8", "replace"), flags=re.S)).strip()
        except Exception: tx = ""
        print("Aktien: %s sagt %s: %s" % (wer, e.code, tx[:260] or "ohne Begründung"))
    def __init__(s, pausen, jetzt, zeit): s.p, s.jetzt, s.ende, s.gut, s.schlecht, s.schloss = pausen, jetzt, time.monotonic() + zeit, {}, {}, threading.Lock()
    def rest(s): return s.ende - time.monotonic()
    def hole(s, wer, url, kopf=UA, timeout=12):
        if s.p.get(wer, 0) > s.jetzt or s.rest() < 1: raise Pause(wer)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=kopf), timeout=min(timeout, max(2, s.rest()))) as r: b, art = r.read(), (r.headers.get("Content-Encoding") or "").lower()
            if art == "gzip": b = gzip.decompress(b)
            elif art == "deflate": b = zlib.decompress(b) if b[:1] == b"x" else zlib.decompress(b, -15)
            with s.schloss: s.gut[wer] = s.gut.get(wer, 0) + 1; s.p.pop(wer + " Absagen", None)
            return b
        except urllib.error.HTTPError as e:
            with s.schloss:
                s.schlecht.setdefault(wer, []).append(str(e.code))
                if e.code in (401, 403, 429, 503, 999):
                    if s.p.get(wer, 0) <= s.jetzt: s.p[wer + " Absagen"] = n = s.p.get(wer + " Absagen", 0) + 1; s.p[wer] = int(s.jetzt + min(3 * 3600, 1200 * n)); s.grund(wer, e)        # erst 20 Minuten Pause, bei jeder weiteren Absage laenger
            raise
        except Exception as e:
            with s.schloss:
                f = s.schlecht.setdefault(wer, []); f.append(type(e).__name__)
                if len(f) > 25 and s.gut.get(wer, 0) < 5: s.p[wer] = int(s.jetzt + 1800)
            raise


def viele(netz, wer, liste, f, faeden, pause):
    """Ruft f fuer alle Eintraege auf, ein paar gleichzeitig, mit Atempause. Rueckgabe: [(Eintrag, Ergebnis oder None)]"""
    def einer(x):
        try: r = f(x)
        except Pause: return x, None
        except urllib.error.HTTPError as e: r = {"weg": 1} if e.code == 404 else None
        except Exception: r = None
        time.sleep(pause * ATEM); return x, r
    if not liste: return []
    with ThreadPoolExecutor(faeden) as ex: return list(ex.map(einer, liste))


# ================================================================ Firmen und Startkurse
class Firma:
    __slots__ = ("sym", "name", "isin", "reg", "land", "br", "sek", "kap0", "cik", "tr", "krypto")
    def __init__(s, z): s.sym, s.name, s.isin, s.reg, s.land, s.br, s.sek, s.kap0, s.cik, m = z; s.tr, s.krypto = bool(m & 1), bool(m & 2)


def lade_firmen():
    d = json.loads((FEST / "firmen.json").read_text(encoding="utf-8")); return [Firma(z) for z in d["firmen"]], d["branchen"], d["sektoren"], d["stand"]


def startkurse(firmen):
    """Kurse bis zum 16.12.2026, damit die Seite vom ersten Lauf an rechnen kann. {Kuerzel: Eintrag}"""
    b = gzip.decompress((FEST / "start.bin.gz").read_bytes()); n, m = struct.unpack_from("<HH", b, 0); tage = struct.unpack_from("<%dH" % m, b, 4); o = 4 + 2 * m; out = {}
    for f in [x for x in firmen if x.reg == 0][:n]:
        mx, um = struct.unpack_from("<ff", b, o); w = struct.unpack_from("<%dH" % m, b, o + 8); o += 8 + 2 * m
        t = [i for i, x in enumerate(w) if x]
        if t: out[f.sym] = {"ts": 0, "kt": tage[t[-1]] * TAG + 75600, "cur": "USD", "kap": f.kap0, "u": round(um), "d": [tage[i] for i in t], "c": [round(w[i] / 65000 * mx, 4) for i in t]}
    return out


# ================================================================ Kurse (Yahoo)
def hole_kurs(netz, sym):
    """Zwei Jahre Tageskurse einer Aktie, bereinigt um Aktiensplits."""
    r = json.loads(netz.hole("Yahoo", "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=2y&interval=1d" % urllib.request.quote(sym)))["chart"]["result"][0]
    m, q = r["meta"], r["indicators"]["quote"][0]; cur = m.get("currency") or "USD"; teil = 1.0
    if cur in ("GBp", "GBX"): cur, teil = "GBP", 100.0                    # London nennt Kurse in Pence
    off = m.get("gmtoffset") or 0; d, c, u = [], [], []
    for t, x, v in zip(r.get("timestamp") or [], q["close"], q.get("volume") or [0] * len(q["close"])):
        if x is None or x <= 0: continue
        n = int((t + off) // TAG)
        if d and n <= d[-1]: c[-1], u[-1] = x / teil, (v or 0) * x / teil; continue
        d.append(n); c.append(x / teil); u.append((v or 0) * x / teil)
    p, t = m.get("regularMarketPrice"), m.get("regularMarketTime")
    if not c: raise ValueError("leer")
    if p and t:
        n = int((t + off) // TAG)
        if n == d[-1]: c[-1] = p / teil
        elif n > d[-1] and 0.4 < p / teil / c[-1] < 2.5: d.append(n); c.append(p / teil); u.append(0)
    um = sorted(u[-21:-1] or [0]); return {"kt": int(t or d[-1] * TAG + 72000), "cur": cur, "um": um[len(um) // 2], "d": d[-452:], "c": [float("%.6g" % x) for x in c[-452:]]}


def uebernimm_kurs(alt, neu, jetzt, fx):
    """Neue Kurse einsetzen. Der Boersenwert waechst mit dem Kurs mit (gleicher Tag in beiden Reihen, darum stoert kein Split)."""
    kap = alt.get("kap") if alt else None
    if alt and kap and kap > 0 and alt.get("d"):
        i = {n: k for k, n in enumerate(neu["d"])}
        for k in range(len(alt["d"]) - 1, max(-1, len(alt["d"]) - 30), -1):
            if alt["d"][k] in i: kap = kap * neu["c"][-1] / neu["c"][i[alt["d"][k]]]; break
    return {"ts": int(jetzt), "kt": neu["kt"], "cur": neu["cur"], "kap": round(kap, 3) if kap else kap, "u": round(neu["um"] / fx.get(neu["cur"], 1) * fx["USD"]), "d": neu["d"], "c": neu["c"]}


def schluss(reg, jetzt):
    """(Boerse gerade offen?, Zeitpunkt des letzten Boersenschlusses). Feiertage kennt sie nicht, dann wird nur einmal umsonst nachgesehen."""
    z, a, e = (NY, (9, 30), (16, 0)) if reg == 0 else (BERLIN, (9, 0), (17, 35)); n = datetime.fromtimestamp(jetzt, z); offen = n.weekday() < 5 and a <= (n.hour, n.minute) < e
    for k in range(7):
        t = datetime(n.year, n.month, n.day, e[0], e[1], tzinfo=z) - timedelta(days=k)
        if t.weekday() < 5 and t.timestamp() <= jetzt: return offen, t.timestamp()
    return offen, jetzt - TAG


def faellige(firmen, K, wichtig, jetzt, hoechstens):
    """Welche Kurse muessen neu geholt werden? Erst alle, denen ein Boersenschluss fehlt, in der Boersenzeit zusaetzlich die wichtigen."""
    L, zu = [], {r: schluss(r, jetzt) for r in (0, 1)}
    for f in firmen:
        k = K.get(f.sym) or {}; offen, s = zu[f.reg]; ts = k.get("ts", 0)
        if k.get("weg", 0) > jetzt - 7 * TAG: continue
        if ts < s + 1200 and jetzt > s + 1200: L.append((0 if f.sym in wichtig else 1, -min(jetzt - ts, 10 * TAG), f.sym))
        elif offen and f.sym in wichtig and jetzt - ts > 2700: L.append((2, ts, f.sym))
    return [x[2] for x in sorted(L)[:hoechstens]], len(L)


# ================================================================ Kennzahlen, genau wie im Rueckwaertstest
def kennzahlen(c):
    """Aus der Kursreihe: Trend je Schwankung (12 und 6 Monate, ohne den letzten Monat), Veraenderungen, Abstand zu den Linien. None, wenn zu kurz."""
    n = len(c)
    if n < 22: return None
    g = lambda k: c[-1] / c[-1 - k] - 1 if n > k else None
    r = [c[i] / c[i - 1] - 1 for i in range(max(1, n - 250), n)]
    def streu(x): m = sum(x) / len(x); return math.sqrt(max(0.0, sum((y - m) ** 2 for y in x) / len(x)))
    k = {"v20": streu(r[-20:]), "r5": g(5), "r21": g(21), "r63": g(63), "r126": g(126), "r252": g(250), "s50": c[-1] / (sum(c[-50:]) / 50) - 1 if n >= 50 else None, "hoch": c[-1] / max(c[-250:]) - 1, "a": None, "b": None, "v250": None, "s200": None}
    if n >= 252:
        v = streu(r); k["v250"] = v; k["s200"] = c[-1] / (sum(c[-200:]) / 200) - 1
        if v > 0: k["a"], k["b"] = (c[-22] / c[-251] - 1) / v, (c[-22] / c[-127] - 1) / v
    k["klebt"] = k["v20"] <= 0.0045 or (k["v20"] < 0.007 and max(r) > 0.12)              # Uebernahme laeuft: der Kurs klebt am Angebot
    return k


def rang(x):
    """Prozentrang wie im Test: 0 = schlechtester, 1 = bester."""
    o = sorted(range(len(x)), key=lambda i: x[i]); r = [0.0] * len(x)
    for p, i in enumerate(o): r[i] = p / max(1, len(x) - 1)
    return r


def reihenfolge(zeilen, monate, mut, region=None):
    """Rangliste nach der getesteten Regel. zeilen = [(Kennung, Branche, Region, Merkmale, a, b, r5, v250, s200)]. Rueckgabe: Kennungen, bester zuerst.
    Diese Funktion gibt es genauso in bot/web/aktien.js (rangliste). Aendert sich hier etwas, muss es dort auch geaendert werden."""
    z = [q for q in zeilen if (region is None or q[2] == region) and q[3] & BEI_TR and q[3] & GENUG and not q[3] & (KRYPTO | KLEBT | ALT) and q[4] is not None and q[8] is not None and q[8] > 0 and q[7] <= MUT[mut]]
    if len(z) < 10: return []
    a, b, c = rang([q[4] for q in z]), rang([q[5] for q in z]), rang([-q[6] for q in z]); d = [(x + y) / 2 for x, y in zip(a, b)]
    p = d if monate == 3 else [(2 * x + y) / 3 for x, y in zip(rang(d), c)]
    o = sorted(range(len(z)), key=lambda i: (-p[i], str(z[i][0]))); je, vorn, spaeter = {}, [], []
    for i in o:                                                           # hoechstens zwei aus derselben Branche in jeder Fuenfergruppe vorn
        k = z[i][1]; je[k] = je.get(k, 0) + 1; (vorn if je[k] <= 2 else spaeter).append(z[i][0])
    return vorn + spaeter


# ================================================================ Trade Republic, Wechselkurse
def hole_tr(netz):
    """Offizielle Liste aller Aktien bei Trade Republic (PDF, Zeilen "ISIN Name")."""
    from pypdf import PdfReader
    b = netz.hole("Trade Republic", "https://assets.traderepublic.com/assets/files/DE/Instrument_Universe_DE_en.pdf", timeout=40); z = re.compile(r"^([A-Z]{2}[A-Z0-9]{9}\d)\s+(.+?)\s*$"); out = {}
    for p in PdfReader(io.BytesIO(b)).pages:
        for l in (p.extract_text() or "").split("\n"):
            m = z.match(l)
            if m: out[m.group(1)] = m.group(2)
    if len(out) < 5000: raise ValueError("nur %d Zeilen" % len(out))
    return out


def tr_abgleich(firmen, liste):
    """{Kuerzel: [ISIN, bei TR]} fuer alles, was von der festen Firmenliste abweicht. Fehlt die ISIN, hilft der genaue Name."""
    weg = set("inc corp corporation co company ltd limited plc sa nv ag se the holdings holding group class cl reit adr ads".split())
    n = lambda s: " ".join(w for w in re.sub(r"[^a-z0-9]+", " ", re.sub(r"\(.*?\)", " ", s.lower())).split() if w not in weg); nach = {}
    for i, x in liste.items(): nach.setdefault(n(x), []).append(i)
    out = {}
    for f in firmen:
        isin, da = f.isin, f.isin in liste
        if not da and f.reg == 0:
            k = [i for i in nach.get(n(f.name), []) if i[:2] == (isin[:2] or "US")]
            if len(k) == 1: isin, da = k[0], True
        if isin != f.isin or da != f.tr: out[f.sym] = [isin, int(da)]
    vorher, weg_ = sum(1 for f in firmen if f.tr), sum(1 for f in firmen if f.tr and out.get(f.sym, [0, 1])[1] == 0)
    if weg_ > 0.4 * vorher: raise ValueError("%d von %d Aktien waeren ploetzlich weg, das kann nicht stimmen" % (weg_, vorher))
    return out


def hole_fx(netz):
    b = netz.hole("EZB", "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml").decode("utf-8"); out = {"EUR": 1.0}
    for w, k in re.findall(r"currency=['\"]([A-Z]{3})['\"]\s+rate=['\"]([\d.]+)['\"]", b): out[w] = float(k)
    if "USD" not in out: raise ValueError("ohne Dollar")
    return out


# ================================================================ Firmenzahlen und Pflichtmeldungen (SEC)
ART = {"1.01": ("Wichtiger Vertrag unterschrieben", 0), "1.02": ("Wichtiger Vertrag beendet", 0), "1.03": ("Insolvenz angemeldet", -1), "1.05": ("Hackerangriff gemeldet", -1), "2.01": ("Firma oder Firmenteil gekauft oder verkauft", 0),
       "2.02": ("Quartalszahlen veröffentlicht", 0), "2.03": ("Neue Schulden aufgenommen", 0), "2.04": ("Schulden werden sofort fällig", -1), "2.05": ("Umbau oder Stellenabbau beschlossen", 0), "2.06": ("Große Abschreibung", -1),
       "3.01": ("Ärger mit den Börsenregeln, Rauswurf möglich", -1), "3.02": ("Neue Aktien ausgegeben", 0), "4.01": ("Wirtschaftsprüfer gewechselt", 0), "4.02": ("Alte Zahlen sind falsch und werden korrigiert", -1), "5.01": ("Neuer Haupteigentümer", 0),
       "5.02": ("Wechsel in der Chefetage", 0), "5.07": ("Abstimmung der Aktionäre", 0), "7.01": ("Mitteilung an Anleger", 0), "8.01": ("Weitere wichtige Mitteilung", 0)}
FORM = {"SC 13D": ("Großer Investor ist eingestiegen", 1), "SCHEDULE 13D": ("Großer Investor ist eingestiegen", 1), "NT 10-Q": ("Quartalsbericht kommt zu spät", -1), "NT 10-K": ("Jahresbericht kommt zu spät", -1),
        "424B5": ("Verkauf neuer Aktien", -1), "424B4": ("Verkauf neuer Aktien", -1), "10-Q": ("Quartalsbericht", 0), "10-K": ("Jahresbericht", 0)}
UMSATZ = ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "RevenuesNetOfInterestExpense")
GEWINN = ("NetIncomeLoss",)


def _zeit(s):
    try: return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
    except Exception: return 0


def hole_sec(netz, cik, jetzt):
    """Pflichtmeldungen einer US-Firma: Tage der Quartalszahlen (8-K, Punkt 2.02) und was in den letzten 60 Tagen gemeldet wurde."""
    r = json.loads(netz.hole("SEC", "https://data.sec.gov/submissions/CIK%010d.json" % cik, UA_SEC))["filings"]["recent"]; z, m = [], []
    for form, tag, an, items, nr, dok in zip(r["form"], r["filingDate"], r["acceptanceDateTime"], r["items"], r["accessionNumber"], r["primaryDocument"]):
        t = _zeit(an) or _zeit(tag + "T21:00:00+00:00"); punkte = [x.strip() for x in (items or "").split(",") if x.strip()]
        if form == "8-K" and "2.02" in punkte and len(z) < 9: z.append(t)
        if jetzt - t > 60 * TAG or len(m) >= 8: continue
        if form == "8-K":
            p = [ART[x] for x in punkte if x in ART and x != "9.01"]; p.sort(key=lambda x: x[1])
            if p: text, note = "; ".join(dict.fromkeys(x[0] for x in p[:2])), p[0][1]
            else: continue
        elif form in FORM: text, note = FORM[form]
        else: continue
        m.append([t, text, note, "https://www.sec.gov/Archives/edgar/data/%d/%s/%s" % (cik, nr.replace("-", ""), dok or "")])
    return {"ts": int(jetzt), "z": z, "m": m}


def quartal(t): d = datetime.fromtimestamp(t, timezone.utc); return d.year * 4 + (d.month - 1) // 3        # laufendes Quartal als Zahl
def qname(q): return "CY%dQ%d" % (q // 4, q % 4 + 1)


def rahmen_liste(jetzt):
    """Welche Sammelblaetter der SEC brauchen wir? Die letzten zwei fertigen Quartale und dieselben ein Jahr davor (dazu die Jahreswerte, falls das vierte fehlt)."""
    q = quartal(jetzt - 35 * TAG) - 1; out = []
    for k in (q, q - 1, q - 4, q - 5): out += [(tag, qname(k)) for tag in UMSATZ + GEWINN]
    for k in (q, q - 1):
        if k % 4 == 3:                                                    # viertes Quartal: viele melden nur das ganze Jahr
            for j in (k // 4, k // 4 - 1): out += [(tag, w) for tag in UMSATZ[:1] + GEWINN for w in ["CY%d" % j] + ["CY%dQ%d" % (j, i) for i in (1, 2, 3)]]
    return list(dict.fromkeys(out))


def hole_rahmen(netz, tag, wann, ciks):
    d = json.loads(netz.hole("SEC", "https://data.sec.gov/api/xbrl/frames/us-gaap/%s/USD/%s.json" % (tag, wann), UA_SEC, 30))["data"]
    return {str(x["cik"]): [x["end"], x["val"]] for x in d if x["cik"] in ciks}


def aus_rahmen(R, tag, q, cik):
    """Wert eines Quartals, notfalls Jahr minus die ersten drei Quartale."""
    g = lambda w: ((R.get(tag + "|" + w) or {}).get("d") or {}).get(cik); x = g(qname(q))
    if x or q % 4 != 3: return x
    t = [g("CY%d" % (q // 4))] + [g("CY%dQ%d" % (q // 4, i)) for i in (1, 2, 3)]
    return [t[0][0], t[0][1] - sum(y[1] for y in t[1:])] if all(t) else None


def firmenzahlen(R, cik, jetzt):
    """Umsatz und Gewinn im letzten gemeldeten Quartal und im selben Quartal ein Jahr davor (in Dollar)."""
    c, q0, out = str(cik), quartal(jetzt - 35 * TAG) - 1, {}
    for name, tags in (("u", UMSATZ), ("g", GEWINN)):
        for q in (q0, q0 - 1):
            b = [(x, aus_rahmen(R, t, q - 4, c)) for t in tags for x in [aus_rahmen(R, t, q, c)] if x]
            if b: x, v = max(b, key=lambda y: abs(y[0][1])); out[name] = [x[0], x[1], v[1] if v else None]; break
    return out


def naechste_zahlen(z, jetzt):
    """Geschaetzter Tag der naechsten Quartalszahlen: gleicher Termin wie vor einem Jahr (genau 52 Wochen spaeter)."""
    if len(z) < 4: return None
    k = [t + 364 * TAG for t in z if t + 364 * TAG > jetzt - 2 * TAG and t + 364 * TAG > z[0] + 45 * TAG]
    if k: return min(k)
    t = z[0] + 91 * TAG; return t if t > jetzt - 2 * TAG else None


def reaktionen(z, d, c, reg=0):
    """Kursbewegung am ersten Handelstag nach den letzten Quartalszahlen: [[Tag, Prozent]], neueste zuerst."""
    out = []
    for t in z[:4]:
        n = datetime.fromtimestamp(t, NY); tag = int((datetime(n.year, n.month, n.day) - datetime(1970, 1, 1)).days) + (1 if (n.hour, n.minute) >= (15, 30) else 0)
        i = next((k for k, x in enumerate(d) if x >= tag), None)
        if i and d[i] - tag < 5: out.append([d[i], round(100 * (c[i] / c[i - 1] - 1), 1)])
    return out


# ================================================================ Meldungen und Analysten
FEEDS = (("Meldungen", "https://www.finanznachrichten.de/rss-aktien-nachrichten"), ("Analysten", "https://www.finanznachrichten.de/rss-aktien-analysen"))
MUELL = re.compile(r"Net Asset Value|Stimmrecht|Voting Right|Directors'? Dealing|\bNAV\b|Optionsschein|Zertifikat|Hebel|Knock|DGAP-DD|EQS-DD|Total Voting|Holding\(s\) in|Transaction in Own|Form 8\.|Gewinnen Sie|Webinar", re.I)
KAUF = re.compile(r"^(strong |conviction )?buy|outperform|overweight|kaufen|^add$|accumulate|übergewichten|positiv", re.I)
VERK = re.compile(r"sell|underperform|underweight|reduce|verkaufen|reduzieren|untergewichten|negativ", re.I)


def bankname(s):
    fest = {"jpmorgan": "JPMorgan", "bofa": "BofA"}
    return " ".join(fest.get(w.lower(), w if len(w) <= 3 or not w.isupper() else w.capitalize()) for w in s.split())


def hole_feed(netz, url):
    """[(Zeit, ISINs, Titel, Link)] eines Nachrichten-Feeds. Die ISIN steht dort in einem eigenen Feld."""
    out = []
    for it in ET.fromstring(netz.hole("FinanzNachrichten", url)).iter("item"):
        ti, li, da, isin = "", "", "", []
        for x in it:
            n = x.tag.split("}")[-1].lower(); tx = (x.text or "").strip()
            if n == "title": ti = html.unescape(re.sub(r"<[^>]+>", "", tx))
            elif n == "link": li = tx
            elif n == "pubdate": da = tx
            elif n == "isin": isin += re.findall(r"[A-Z]{2}[A-Z0-9]{9}\d", tx)
        try: t = int(email.utils.parsedate_to_datetime(da).timestamp())
        except Exception: t = _zeit(da)
        if ti and t and li.startswith("https://"): out.append((t, isin, ti[:170], li))
    return out


def ordne_meldungen(N, A, neu, art, bekannt, jetzt):
    """Neue Eintraege je ISIN einsortieren. N = Meldungen, A = Analysten. Rueckgabe: Anzahl neuer Eintraege."""
    n = 0
    for t, isin, ti, li in neu:
        if art == "Analysten":
            m = re.match(r"^(.+?) stuft (.+?) auf ['‘„\"](.+?)['’“\"]", ti)
            if not m: continue
            u = 1 if KAUF.search(m.group(3)) else -1 if VERK.search(m.group(3)) else 0
            for i in isin:
                L = A.setdefault(i, []); b = bankname(m.group(1))
                if i in bekannt and not any(x[0] == t and x[1] == b for x in L): L.append([t, b, u, m.group(3)[:24], li]); n += 1
        elif not MUELL.search(ti):
            for i in isin[:4]:
                L = N.setdefault(i, [])
                if i in bekannt and not any(x[2] == li or x[1] == ti for x in L): L.append([t, ti, li]); n += 1
    for D, tage, hoechstens in ((N, 21, 12), (A, 120, 12)):
        for i in list(D):
            D[i] = sorted([x for x in D[i] if jetzt - x[0] < tage * TAG], key=lambda x: -x[0])[:hoechstens]
            if not D[i]: del D[i]
    return n


# ================================================================ Was macht die Firma? (Wikipedia, CC BY-SA, immer mit Link)
FIRMA = re.compile(r"Unternehmen|Konzern|Hersteller|Anbieter|Betreiber|Entwickler|Bank|Versicher|Gesellschaft|Reederei|Holding|Händler|Kette|Dienstleister|Produzent|Betreib", re.I)
RECHT = set("inc corp corporation co company companies ltd limited plc sa nv ag se spa ab asa oyj the holdings holding group gruppe unternehmen konzern lp".split())


def _worte(s): return [w for w in re.sub(r"[^a-z0-9äöüß]+", " ", re.sub(r"\(.*?\)", " ", s.lower())).split() if w not in RECHT]


def hole_wiki(netz, name):
    """[Text, Adresse] oder None. Genommen wird nur eine Seite, deren Titel zum Firmennamen passt und die von einer Firma handelt."""
    u = "https://de.wikipedia.org/w/api.php?action=query&format=json&generator=search&gsrlimit=3&prop=extracts%7Cinfo&exintro=1&explaintext=1&exsentences=2&exlimit=3&inprop=url&gsrsearch=" + urllib.request.quote(name + " Unternehmen")
    s = sorted(((json.loads(netz.hole("Wikipedia", u, UA_SEC)).get("query") or {}).get("pages") or {}).values(), key=lambda x: x.get("index", 9)); n = _worte(name)
    for x in s:
        ti, tx = _worte(x.get("title", "")), re.sub(r"\s*\[[^\]]*\]", "", re.sub(r"\s+", " ", x.get("extract") or "")).strip()
        if n and ti and (ti[:len(n)] == n or (n[:len(ti)] == ti and len("".join(ti)) >= 4)) and FIRMA.search(tx) and 40 < len(tx) and str(x.get("fullurl", "")).startswith("https://de.wikipedia.org/"):
            if len(tx) > 460: tx = tx[:460].rsplit(" ", 1)[0] + " …"
            return [tx, x["fullurl"]]
    return None


# ================================================================ Texte: warum sie steigen koennte, was dagegen spricht
def eu(v, n=0): return ("{:,.%df}" % n).format(abs(v)).replace(",", "X").replace(".", ",").replace("X", ".")
def pz(v, n=0): return ("+" if v > 0.5 * 10 ** -n else "−" if v < -0.5 * 10 ** -n else "") + eu(v, n) + " %"
def geld(v, cur="$"):
    a = abs(v); s = "−" if v < 0 else ""
    return s + (eu(a / 1e9, 1 if a < 1e11 else 0) + " Mrd. " if a >= 1e9 else eu(a / 1e6, 0 if a >= 1e7 else 1) + " Mio. ") + cur
MON = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
def tagtext(t): d = datetime.fromtimestamp(t, BERLIN); return "%d. %s" % (d.day, MON[d.month - 1])
def ndatum(n): d = date(1970, 1, 1) + timedelta(days=n); return "%d. %s" % (d.day, MON[d.month - 1])
def endetext(s): j, m, _ = s.split("-"); return "Quartal bis Ende %s" % MON[int(m) - 1]
def viertel(p): return max(1, min(99, int(round(100 * p))))


def punkte(f, k, x, jetzt):
    """Gruende dafuer und dagegen, alles aus Zahlen berechnet. Je Punkt: [Text, Art, ab wie vielen Monaten er gilt]. Art 1 = im Test geprueft, 0 = Zusatz-Info."""
    pro, con = [], []; v, g = lambda n: k.get(n), lambda n: 100 * k[n]
    if v("a") is not None:
        p = x["pa"]
        if v("r252") > 0.1 and p >= 0.6: pro.append(["Starker Aufwärtstrend: %s in 12 Monaten. Gemessen am Auf und Ab ist das besser als bei %d von 100 Aktien." % (pz(g("r252")), viertel(p)), 1, 1])
        if v("r126") > 0.08 and x["pb"] >= 0.6: pro.append(["Der Trend lebt noch: %s in den letzten 6 Monaten." % pz(g("r126")), 1, 1])
        if v("r252") <= 0: con.append(["Kein Aufwärtstrend: %s in 12 Monaten." % pz(g("r252")), 1, 1])
        if v("s200") <= 0: con.append(["Der Kurs liegt %s %% unter seinem Schnitt der letzten 200 Tage. Der große Trend zeigt nach unten." % eu(g("s200")), 1, 1])
        elif v("s200") > 0.45: con.append(["Schon weit gelaufen: %s %% über dem Schnitt der letzten 200 Tage. Nach solchen Läufen sind Rückschläge oft heftig." % eu(g("s200")), 0, 1])
        if -0.12 < v("r5") < -0.02 and v("s200") > 0 and v("r252") > 0.1: pro.append(["Kleine Verschnaufpause: %s in 5 Tagen, bei gutem Trend. Das hat im Test für 1 und 2 Monate etwas geholfen." % pz(g("r5")), 1, -2])
        if v("r5") > 0.12: con.append(["Gerade erst stark gesprungen: %s in 5 Tagen. Im Test liefen Aktien ohne frischen Sprung danach etwas besser." % pz(g("r5")), 1, 1])
        if v("r21") < -0.1: con.append(["Der letzte Monat war schwach: %s." % pz(g("r21")), 0, 1])
        elif v("s50") is not None and v("s50") < -0.02 and v("s200") > 0: con.append(["Der Kurs ist unter seinen Schnitt der letzten 50 Tage gefallen. Der Trend wackelt.", 0, 1])
        if v("v250") > 0.035: con.append(["Sehr sprunghaft: Bewegungen von %s %% an einem ganz normalen Tag." % eu(g("v250"), 1), 1, 1])
        elif v("v250") < 0.016: pro.append(["Ruhige Aktie: Sie bewegt sich an einem normalen Tag nur um etwa %s %%." % eu(g("v250"), 1), 0, 1])
        if v("v20") > 1.7 * v("v250"): con.append(["Zuletzt viel unruhiger als sonst.", 0, 1])
    else: con.append(["Die Aktie ist noch kein ganzes Jahr an der Börse. Die Regel kann sie noch nicht beurteilen.", 1, 1])
    if v("klebt"): con.insert(0, ["Der Kurs bewegt sich fast nicht mehr. Meist heißt das: Die Firma wird gerade übernommen, dann ist kaum noch Luft nach oben.", 1, 1])
    z = x.get("zahlen") or {}; u, ge = z.get("u"), z.get("g")
    if u and u[2] and u[1] > 0 and u[2] > 0:
        w = 100 * (u[1] / u[2] - 1)
        if w >= 8: pro.append(["Die Firma wächst: %s Umsatz im %s, %s zum Vorjahr." % (geld(u[1]), endetext(u[0]), pz(min(w, 999))), 0, 1])
        elif w <= -3: con.append(["Der Umsatz schrumpft: %s im %s, %s zum Vorjahr." % (geld(u[1]), endetext(u[0]), pz(w)), 0, 1])
    if ge:
        if ge[1] < 0: con.append(["Die Firma macht Verlust: %s im %s." % (geld(ge[1]), endetext(ge[0])), 0, 1])
        elif ge[2] is not None and ge[2] < 0: pro.append(["Aus Verlust ist Gewinn geworden: %s im %s." % (geld(ge[1]), endetext(ge[0])), 0, 1])
        elif ge[2] and ge[1] / ge[2] >= 1.12: pro.append(["Der Gewinn steigt: %s im %s, %s zum Vorjahr." % (geld(ge[1]), endetext(ge[0]), pz(min(100 * (ge[1] / ge[2] - 1), 999))), 0, 1])
        elif ge[2] and ge[1] / ge[2] <= 0.85: con.append(["Der Gewinn sinkt: %s im %s, %s zum Vorjahr." % (geld(ge[1]), endetext(ge[0]), pz(100 * (ge[1] / ge[2] - 1))), 0, 1])
    R = x.get("reakt") or []
    if R and jetzt / TAG - R[0][0] < 100:
        if R[0][1] >= 4: pro.append(["Die letzten Quartalszahlen kamen gut an: %s am Tag danach (%s)." % (pz(R[0][1]), ndatum(R[0][0])), 0, 1])
        elif R[0][1] <= -4: con.append(["Die letzten Quartalszahlen kamen schlecht an: %s am Tag danach (%s)." % (pz(R[0][1]), ndatum(R[0][0])), 0, 1])
    n = x.get("naechste")
    if n:
        sp = sum(abs(q[1]) for q in R) / len(R) if R else 0
        con.append(["Quartalszahlen kommen etwa am %s (aus dem Vorjahr geschätzt).%s" % (tagtext(n), " An so einem Tag sprang der Kurs zuletzt im Schnitt um %s %% nach oben oder unten." % eu(sp) if sp >= 1 else ""), 0, max(1, math.ceil((n - jetzt) / (30.4 * TAG)))])
    A = [q for q in x.get("ana") or [] if jetzt - q[0] < 100 * TAG]; je = {}
    for q in A: je.setdefault(q[1], q)
    A = list(je.values()); k_, h_, s_ = [q for q in A if q[2] > 0], [q for q in A if q[2] == 0], [q for q in A if q[2] < 0]
    if len(k_) >= 1 and len(k_) > len(h_) + len(s_): pro.append(["Analysten raten zum Kauf: %s." % ", ".join("%s (%s)" % (q[1], tagtext(q[0])) for q in k_[:3]), 0, 1])
    if s_: con.append(["Analysten raten zum Verkauf: %s." % ", ".join("%s (%s)" % (q[1], tagtext(q[0])) for q in s_[:3]), 0, 1])
    b = x.get("branche")
    if b and b[1] >= 5:
        if b[0] > 0.12: pro.append(["Die ganze Branche läuft gut: %s im Schnitt %s in 6 Monaten." % (b[2], pz(100 * b[0])), 0, 1])
        elif b[0] < -0.08: con.append(["Die ganze Branche ist schwach: %s im Schnitt %s in 6 Monaten." % (b[2], pz(100 * b[0])), 0, 1])
    schon = set()
    for m in (x.get("sec") or {}).get("m", []):
        if m[2] and m[1] not in schon and jetzt - m[0] < 45 * TAG: schon.add(m[1]); (pro if m[2] > 0 else con).append(["Meldung an die Börsenaufsicht vom %s: %s." % (tagtext(m[0]), m[1]), 0, 1])
    if x["kap"] and 0 < x["kap"] < 5: con.append(["Kleinere Firma (Börsenwert %s). Solche Kurse springen leichter." % geld(x["kap"] * 1e9, "$"), 0, 1])
    if x["cur"] != "EUR": con.append(["Der Kurs läuft in %s. Wird der Euro stärker, verlierst du beim Umrechnen." % {"USD": "Dollar", "GBP": "Pfund", "CHF": "Franken"}.get(x["cur"], "einer anderen Währung"), 0, 1])
    return pro, con


def spanne(v250, tage):
    """So weit bewegt sich eine Aktie mit dieser Schwankung in der Haltezeit meistens (etwa 2 von 3 Faellen), in Prozent."""
    s = v250 * math.sqrt(tage); return [round(100 * (math.exp(-s) - 1)), round(100 * (math.exp(s) - 1))]


# ================================================================ Bilanz: jeder Vorschlag wird festgehalten
def bilanz_fort(B, namen, listen, K, wert, genug, jetzt):
    """Nach jedem US-Boersenschluss die fuenf besten je Mut-Stufe merken und nach 1, 2 und 3 Monaten abrechnen. wert = Durchschnitt aller Aktien ueber dieselbe Zeit."""
    offen, zu = schluss(0, jetzt); heute = datetime.fromtimestamp(zu, NY).date().isoformat(); neu = 0; frisch = sum(1 for s in genug if K[s]["ts"] > zu) / max(1, len(genug))
    if B.get("tag") != heute and not offen and jetzt - zu < 20 * 3600 and frisch > 0.9 and all(listen.values()):         # erst wenn fast alle Kurse von heute da sind
        laufend = {(z["s"], z["m"]) for z in B["z"] if z["e"][0] is None}
        for m, L in listen.items():
            for s in L[:5]:
                k = K[s]
                if (s, m) in laufend or datetime.fromtimestamp(k["kt"], NY).date().isoformat() < heute: continue
                B["z"].append({"s": s, "n": namen[s], "m": m, "t": k["d"][-1], "p": k["c"][-1], "w": k["cur"], "e": [None, None, None], "a": [None, None, None]}); neu += 1
        if neu or any(z["t"] * TAG > zu - TAG for z in B["z"]): B["tag"] = heute
    for z in B["z"]:
        if z["e"][2] is not None: continue
        k = K.get(z["s"]); i = k["d"].index(z["t"]) if k and z["t"] in k["d"] else None
        if i is None: continue
        z["j"] = round(100 * (k["c"][-1] / k["c"][i] - 1), 1)
        for q, h in enumerate((21, 42, 63)):
            if z["e"][q] is None and len(k["c"]) - 1 - i > h: z["e"][q] = round(100 * (k["c"][i + h] / k["c"][i] - 1), 1); z["a"][q] = wert(k["d"][i], k["d"][i + h])
    B["z"] = B["z"][-900:]; return neu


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
    try: CACHE.parent.mkdir(parents=True, exist_ok=True); CACHE.write_bytes(gzip.compress(json.dumps(S, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 4))
    except Exception as e: print("Aktien: Zwischenspeicher nicht geschrieben (%s)" % e)


def sammle(S, firmen, jetzt, netz, wichtig):
    """Alle Quellen, jede fuer sich. S ist der Zwischenspeicher und wird hier fortgeschrieben."""
    Q = S.setdefault("quellen", {}); K = S["k"]
    def ok(name, text): Q[name] = [int(jetzt), text]
    def pech(name, e): print("Aktien: %s nicht abrufbar (%s: %s)" % (name, type(e).__name__, str(e)[:90]))
    if jetzt - Q.get("Wechselkurse", [0])[0] > 6 * 3600:
        try: S["fx"] = hole_fx(netz); ok("Wechselkurse", "Europäische Zentralbank")
        except Exception as e: pech("Wechselkurse", e)
    if jetzt - Q.get("Trade Republic", [0])[0] > 7 * TAG and S.get("tr_versuch", 0) < jetzt - 6 * 3600:
        S["tr_versuch"] = int(jetzt)
        try: L = hole_tr(netz); S["tr"] = tr_abgleich(firmen, L); ok("Trade Republic", "%s Einträge in der offiziellen Liste" % eu(len(L)))
        except Exception as e: pech("Trade Republic", e)
    isin = {(S.get("tr", {}).get(f.sym) or [f.isin])[0] for f in firmen}; F = S.setdefault("feed", {})
    for name, url in FEEDS:
        if jetzt - F.get(name, 0) < (420 if name == "Meldungen" else 1500): continue
        try: n = ordne_meldungen(S.setdefault("n", {}), S.setdefault("ana", {}), hole_feed(netz, url), name, isin, jetzt); F[name] = int(jetzt); ok(name, "FinanzNachrichten.de"); print("Aktien: %d neue %s" % (n, name))
        except Exception as e: pech(name, e)
    # SEC: Sammelblaetter mit Umsatz und Gewinn, dann einzelne Firmen
    R = S.setdefault("fr", {}); ciks = {f.cik for f in firmen if f.cik}; brauche = rahmen_liste(jetzt); neu = 0
    for i, (tag, wann) in enumerate(brauche):
        s = tag + "|" + wann; alt = R.get(s, {}).get("ts", 0)
        if jetzt - alt < (TAG if i < 2 * len(UMSATZ + GEWINN) else 14 * TAG) or neu >= 5: continue
        try: R[s] = {"ts": int(jetzt), "d": hole_rahmen(netz, tag, wann, ciks)}; neu += 1; ok("Firmenzahlen", "US-Börsenaufsicht SEC"); time.sleep(0.2 * ATEM)
        except urllib.error.HTTPError as e:
            if e.code == 404: R[s] = {"ts": int(jetzt), "d": {}}          # Blatt gibt es (noch) nicht
            else: pech("SEC " + s, e); break
        except Exception as e: pech("SEC " + s, e); break
    for s in [s for s in R if tuple(s.split("|")) not in set(brauche)]: del R[s]
    E = S.setdefault("sec", {}); L = [f for f in firmen if f.cik and jetzt - E.get(f.sym, {}).get("ts", 0) > (TAG if f.sym in wichtig else 12 * TAG)]
    L.sort(key=lambda f: (f.sym not in wichtig, E.get(f.sym, {}).get("ts", 0), -(K.get(f.sym, {}).get("u") or 0))); cik = {f.sym: f.cik for f in firmen}; n2 = 0
    for s, r in viele(netz, "SEC", [f.sym for f in L[:24]], lambda s: hole_sec(netz, cik[s], jetzt), 3, 0.4):
        if r and not r.get("weg"): E[s] = r; n2 += 1
        elif r: E[s] = {"ts": int(jetzt), "z": [], "m": []}
    if n2: ok("Pflichtmeldungen", "US-Börsenaufsicht SEC")
    # Wikipedia: in jedem Lauf ein paar Firmen, die vorderen zuerst
    Wi = S.setdefault("wiki", {}); L = [f for f in firmen if jetzt - Wi.get(f.sym, [0])[0] > 45 * TAG]; L.sort(key=lambda f: (f.sym not in wichtig, -(K.get(f.sym, {}).get("u") or 0))); n3 = 0
    for f in L[:12]:
        try: r = hole_wiki(netz, f.name); Wi[f.sym] = [int(jetzt)] + (r or []); n3 += bool(r); time.sleep(0.15 * ATEM)
        except Exception as e: pech("Wikipedia", e); break
    if n3: ok("Was die Firma macht", "Wikipedia")
    # Kurse: der groesste Posten
    leer = sum(1 for f in firmen if not K.get(f.sym, {}).get("ts")); gut = 0; fx = S["fx"]; hol, alle = faellige(firmen, K, wichtig, jetzt, 420 if leer > 300 else 160)
    for s, r in viele(netz, "Yahoo", hol, lambda s: hole_kurs(netz, s), 5, 0.35):
        if r and r.get("weg"): K.setdefault(s, {})["weg"] = int(jetzt)
        elif r:
            try: K[s] = uebernimm_kurs(K.get(s), r, jetzt, fx); gut += 1
            except Exception as e: pech("Kurs " + s, e)
    if gut: ok("Kurse", "Yahoo Finance")
    print("Aktien: %d von %d faelligen Kursen geholt, %d SEC-Blaetter, %d Firmen bei der SEC. Abrufe %s, Fehler %s, Pausen %s" % (gut, alle, neu, n2, netz.gut, {k: {c: v.count(c) for c in set(v)} for k, v in netz.schlecht.items()}, {k: int(v - jetzt) // 60 for k, v in netz.p.items() if v > jetzt}))


def werte_aus(S, firmen, branchen, sektoren, jetzt):
    """Kennzahlen, Prozentraenge, Branchen. Rueckgabe: Zeilen fuer die Rangliste und je Aktie alle Angaben."""
    K, fx, tr, X, Z = S["k"], S["fx"], S.get("tr", {}), {}, []
    for f in firmen:
        k = K.get(f.sym)
        if not k or not k.get("c"): continue
        z = kennzahlen(k["c"])
        if not z: continue
        usd = k["c"][-1] / fx.get(k["cur"], 1) * fx["USD"]; kap = k.get("kap") if f.reg == 0 else f.kap0; isin, da = tr.get(f.sym, [f.isin, int(f.tr)]); alt = jetzt - k["kt"] > 16 * TAG
        m = (BEI_TR if da else 0) | (KRYPTO if f.krypto else 0) | (KLEBT if z["klebt"] else 0) | (GENUG if usd >= 5 and (kap or 0) and (kap >= 2 or kap < 0) and (k.get("u") or 0) >= 2e7 and len(k["c"]) >= 252 else 0) | (ALT if alt else 0)
        X[f.sym] = dict(f=f, k=k, z=z, m=m, isin=isin, kap=kap, cur=k["cur"], eur=k["c"][-1] / fx.get(k["cur"], 1)); Z.append((f.sym, f.br, f.reg, m) + tuple(r3(z[n]) for n in ("a", "b", "r5", "v250", "s200")))
    feld = [q for q in Z if q[3] & GENUG and q[4] is not None]; oa, ob = sorted(q[4] for q in feld), sorted(q[5] for q in feld)
    for x in X.values():
        if x["z"]["a"] is not None and oa: x["pa"], x["pb"] = bisect.bisect_left(oa, x["z"]["a"]) / len(oa), bisect.bisect_left(ob, x["z"]["b"]) / len(ob)
    def gruppe(feld_, namen):
        g = {}
        for x in X.values():
            if x["m"] & GENUG and not x["m"] & (KRYPTO | ALT): g.setdefault(getattr(x["f"], feld_), []).append(x)
        out = {}
        for i, L in g.items():
            r = lambda n: sum(y["z"][n] for y in L if y["z"][n] is not None) / max(1, sum(1 for y in L if y["z"][n] is not None)); out[i] = {"n": namen[i], "z": len(L), "r21": r("r21"), "r126": r("r126"), "r252": r("r252"), "ueber": sum(1 for y in L if (y["z"]["s200"] or 0) > 0) / len(L)}
        return out
    br, se = gruppe("br", branchen), gruppe("sek", sektoren)
    for x in X.values(): b = br.get(x["f"].br); x["branche"] = (b["r126"], b["z"], b["n"]) if b else None
    return X, Z, br, se


def ergaenze(x, S, jetzt):
    """Meldungen, Analysten, Firmenzahlen und SEC zu einer Aktie."""
    f = x["f"]; x["news"], x["ana"] = S.get("n", {}).get(x["isin"], []), S.get("ana", {}).get(x["isin"], []); x["sec"] = S.get("sec", {}).get(f.sym) or {}
    x["zahlen"] = firmenzahlen(S.get("fr", {}), f.cik, jetzt) if f.cik else {}; z = x["sec"].get("z") or []; x["naechste"] = naechste_zahlen(z, jetzt); x["reakt"] = reaktionen(z, x["k"]["d"], x["k"]["c"])
    x["pro"], x["con"] = punkte(f, x["z"], x, jetzt); x["wiki"] = S.get("wiki", {}).get(f.sym, [0])[1:]; return x


def termine(jetzt):
    """Grosse Wirtschaftstermine der naechsten 95 Tage, mit der Wirkung auf Aktien."""
    T = {"cpi": ("US-Inflation", "Höher als erwartet drückt meistens auf Aktien."), "jobs": ("US-Arbeitsmarkt", "Sehr starke Zahlen sprechen gegen niedrigere Zinsen, das bremst oft."), "fomc": ("Zinsentscheid der Fed", "Der wichtigste Termin für alle Aktien. Niedrigere Zinsen helfen meistens.")}
    return [[t, T[a][0], T[a][1]] for t, a in W.feste_termine() if jetzt - 3600 < t < jetzt + 95 * TAG]


def r3(v): return None if v is None else float("%.4g" % v)


def pausen(S):
    """Merkliste der Pausen. Nach einer Aenderung an den Abrufen (Nummer hochzaehlen) gelten alte Pausen nicht mehr."""
    if S.get("abruf") != 2: S["abruf"] = 2; S["pause"] = {}
    return S.setdefault("pause", {})


def lauf(ordner, jetzt=None, zeit=75, netz=None, neu=False):
    jetzt = jetzt or time.time(); firmen, branchen, sektoren, stand = lade_firmen(); S = {} if neu else lade_stand()
    if not S.get("k"):
        S = {"k": startkurse(firmen)}; print("Aktien: Zwischenspeicher leer, starte mit den Kursen vom %s" % stand)
    S.setdefault("fx", {"EUR": 1.0, "USD": 1.0707, "GBP": 0.83743, "CHF": 0.9277, "SEK": 11.2465, "DKK": 7.4757, "NOK": 10.6535, "PLN": 4.4253}); netz = netz or Netz(pausen(S), jetzt, zeit)
    try: P = json.loads(netz.hole("eigene Seite", SEITE + "aktien_bilanz.json")) if not S.get("bil") else None
    except Exception: P = None
    B = S.setdefault("bil", P if P and isinstance(P.get("z"), list) else {"z": [], "seit": int(jetzt)})
    try: sammle(S, firmen, jetzt, netz, set(S.get("vorn", [])))
    except Exception: print("Aktien: Beim Sammeln ging etwas schief, es geht mit dem letzten Stand weiter\n" + traceback.format_exc()[-900:])
    sichere(S)
    X, Z, br, se = werte_aus(S, firmen, branchen, sektoren, jetzt)
    L = {(m, g, r): reihenfolge(Z, m, g, r) for m in (1, 2, 3) for g in MUT for r in (None, 0, 1)}
    S["vorn"] = list(dict.fromkeys([s for l in L.values() for s in l[:45]] + [x["f"].sym for x in sorted(X.values(), key=lambda x: -(x["k"].get("u") or 0))[:60]])); namen = {f.sym: f.name for f in firmen}
    genug = [q[0] for q in Z if q[3] & GENUG]; neu = bilanz_fort(B, namen, {g: L[1, g, None] for g in MUT}, S["k"], durchschnitt(S["k"], genug), genug, jetzt)
    for x in X.values(): ergaenze(x, S, jetzt)
    import ki_aktien as KA
    D = schreibe(ordner, S, X, L, br, se, branchen, sektoren, B, jetzt); KA.schreibe(D, X, L, ordner, jetzt); sichere(S)
    frisch = sum(1 for x in X.values() if x["k"]["ts"]); print("Aktien: %d Aktien, davon %d mit frischen Kursen, %d Vorschlaege in der Bilanz (%d neu). Vorn (1 Monat, normal): %s" % (len(X), frisch, len(B["z"]), neu, ", ".join(namen[s] for s in L[1, "n", None][:5])))
    return D, X, L, S


def schreibe(ordner, S, X, L, br, se, branchen, sektoren, B, jetzt):
    """Alle Dateien fuer die Seite: aktien.json (Tabelle), aktien/<Kuerzel>.json (eine Aktie), aktien_bilanz.json, aktien.html"""
    import ki as KI
    ordner = Path(ordner); (ordner / "aktien").mkdir(parents=True, exist_ok=True); laender = sorted({x["f"].land for x in X.values()}); waehr = sorted({x["cur"] for x in X.values()}); li, wi = {l: i for i, l in enumerate(laender)}, {w: i for i, w in enumerate(waehr)}; z = []
    for s, x in X.items():
        f, k, q = x["f"], x["k"], x["z"]
        z.append([s, f.name, x["isin"], f.reg, li[f.land], f.br, f.sek, r3(x["kap"]), r3(x["eur"]), r3(k["c"][-1]), wi[x["cur"]], x["m"], r3(q["a"]), r3(q["b"])] + [r3(q[n]) for n in ("r5", "r21", "r63", "r126", "r252", "v20", "v250", "s50", "s200", "hoch")] + [int(k["kt"]), x["naechste"] or 0, len(x["news"])])
        c = k["c"][-252:]; mx = max(c); d = k["d"][-252:]; a = k["c"]; n = len(a); sm = [sum(a[i - 199:i + 1]) / 200 if i >= 199 else None for i in range(max(0, n - 252), n, 5)]        # Schnitt der letzten 200 Tage, jeder fuenfte Punkt genuegt
        eins = {"s": s, "ts": int(jetzt), "kt": k["kt"], "c": [round(y / mx * 9999) for y in c], "mx": r3(mx), "l": [y and round(y / mx * 9999) for y in sm], "d0": d[0], "d": [b - a for a, b in zip(d, d[1:])], "pro": x["pro"], "con": x["con"], "zahlen": x["zahlen"], "reakt": x["reakt"], "naechste": x["naechste"], "sec": x["sec"].get("m", []), "news": x["news"], "ana": x["ana"], "wiki": x["wiki"]}
        if q["v250"]: eins["spanne"] = {str(m): spanne(q["v250"], t) for m, t in TAGE.items()}
        x["eins"] = eins
    nach = {x["isin"]: s for s, x in X.items()}; news = sorted([[n[0], nach[i], n[1], n[2]] for i, l in S.get("n", {}).items() if i in nach for n in l], reverse=True)[:40]; ana = sorted([[a[0], nach[i]] + a[1:] for i, l in S.get("ana", {}).items() if i in nach for a in l], reverse=True)[:40]
    g = lambda G: sorted([[b["n"], b["z"], r3(b["r21"]), r3(b["r126"]), r3(b["r252"]), r3(b["ueber"])] for b in G.values() if b["n"] != "Sonstige"], key=lambda y: -y[3])
    D = {"v": 1, "ts": int(jetzt), "kt": max((x["k"]["kt"] for x in X.values()), default=0), "ki": KI.adresse(), "fx": {w: S["fx"].get(w, 1) for w in waehr}, "laender": laender, "waehrungen": waehr, "branchen": branchen, "sektoren": sektoren, "z": z, "br": g(br), "se": g(se), "news": news, "ana": ana, "termine": termine(jetzt),
         "quellen": [[k] + v for k, v in sorted(S.get("quellen", {}).items())], "pruefung": json.loads((FEST / "pruefung.json").read_text(encoding="utf-8")), "rueckblick": json.loads((FEST / "rueckblick.json").read_text(encoding="utf-8")), "bilanz": B, "bau": bau()}
    js = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    (ordner / "aktien.json").write_text(js(D), encoding="utf-8"); (ordner / "aktien_bilanz.json").write_text(js(B), encoding="utf-8"); (ordner / "aktien.html").write_text(html_seite(D["bau"]), encoding="utf-8"); return D


# ================================================================ Die Seite selbst
DATEIEN = ("aktien.html", "seite.css", "aktien.css", "haus.js", "firma.js", "aktien.js", "ki.js")
def bau():
    h = hashlib.sha1()
    for n in DATEIEN: h.update((WEB / n).read_bytes())
    return h.hexdigest()[:10]


def html_seite(kennung):
    import seite as SE
    lies = lambda n: (WEB / n).read_text(encoding="utf-8")
    css = (lies("seite.css") + "\n" + lies("aktien.css")).replace("__SCHRIFT_TAFEL__", SE._b64("tafel.woff2")).replace("__SCHRIFT_TEXT__", SE._b64("text.woff2"))
    s = lies("aktien.html").replace("__BAU__", kennung).replace("/*CSS*/", css)
    for a, b in (("/*THREE*/", "three.min.js"), ("/*HAUS*/", "haus.js"), ("/*FIRMA*/", "firma.js"), ("/*APP*/", "aktien.js"), ("/*KI*/", "ki.js")): s = s.replace(a, lies(b))
    return s


if __name__ == "__main__":
    t = time.time(); ziel = sys.argv[1] if len(sys.argv) > 1 else "public"
    try: lauf(ziel)
    except Exception:
        print("Aktien: FEHLER, neuer Versuch ohne den Zwischenspeicher\n" + traceback.format_exc()[-1500:])
        try: lauf(ziel, zeit=40, neu=True)
        except Exception: print("Aktien: FEHLER, die Seite kommt diesmal ohne Zahlen\n" + traceback.format_exc()[-1500:]); Path(ziel).mkdir(exist_ok=True); (Path(ziel) / "aktien.html").write_text(html_seite(bau()), encoding="utf-8")
    print("Aktien: fertig nach %.0f Sekunden" % (time.time() - t))
