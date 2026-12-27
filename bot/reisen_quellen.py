"""Quellen der Reise-Zentrale. Jede Funktion holt eine Sache und gibt sie aufgeraeumt zurueck, gerechnet wird in reisen.py.
Alles sind offene Schnittstellen ohne Schluessel. Nur die Flugpreise (Travelpayouts) brauchen ein kostenloses Konto, das Token steht als Geheimnis bei GitHub.
Xotelo            Hotels je Ort und Preise von vielen Buchungsseiten fuer ein Datum (Grundlage: Tripadvisor)
Overpass          OpenStreetMap: Sterne, Straende, Kuestenlinie (ODbL)
Open-Meteo        Wetter der letzten Jahre und Meerestemperatur
Auswaertiges Amt  Reise- und Sicherheitshinweise
OpenHolidays      Schulferien
FOSSGIS/OSRM      Fahrzeiten mit dem Auto, auf Grundlage von OpenStreetMap (ODbL), hoechstens eine Anfrage je Sekunde
Inside Airbnb     offene Listen echter Airbnbs (CC BY 4.0)"""
import csv, gzip, html, io, json, math, re, urllib.parse, urllib.request
from datetime import datetime, timezone

XO = "https://data.xotelo.com/api/"
KOPF = {"User-Agent": "NecroBull-Reisen/1.0 (+https://onxy-devin.github.io/necrobull/reisen.html)", "Accept": "application/json, text/html;q=0.9, */*;q=0.8", "Accept-Encoding": "gzip"}      # wer fragt, steht dabei. Der Kartendienst Overpass verlangt das
TA_BILD = re.compile(r"^https://[a-z0-9.-]*tripadvisor\.com/media/(photo-[a-z]/[^?\"'<>\s]+)$")
ART = {"Hotel": 0, "Resort": 1, "Resort (All-Inclusive)": 1, "Boutique Hotel": 2, "Small Hotel": 2, "Specialty Hotel": 0, "Aparthotel": 3, "Guest house": 4, "Bed and Breakfast": 4, "Inn": 4, "Lodge": 4, "Condo": 3, "Serviced apartment": 3, "Residence": 3, "Motel": 0, "Special Hotel": 0}
# Haeuser zum Selbstversorgen: 3 Ferienwohnung, 5 Hof, 6 Villa oder Ferienhaus, 7 einfache Unterkunft (berge.py hat dieselbe Liste)
ART_HAUS = {"Condominium": 3, "Villa": 6, "Farmhouse": 5, "Cottage": 6, "Cabin/Campground": 7, "Specialty Lodging": 4, "Ranch": 5, "Specialty B&B": 4, "Specialty Inn": 4, "Limited Service Property": 0, "Apartment Hotel": 3, "Vacation Rental": 3, "Hostel": 7}
RE_HAUS = re.compile(r"\bvill[ae]\b|chalet|ferienhaus|ferienhäus|landhaus|berghaus|holiday home|casa vacanze|cottage|finca|trullo|masseria", re.I)
AI, FR, ERW, FAM, SPA, STR = 1, 2, 4, 8, 16, 32                 # Merkmale eines Hotels als Bits
RE_ERW, RE_KIND = re.compile(r"\badults?\b|adults?[ -]only|\+\s?1[2-8]\b|\b1[2-8]\s?\+", re.I), re.compile(r"child|kids?\b|famil", re.I)
RE_FAM, RE_SPA, RE_STR = re.compile(r"\bfamil|\bkids?\b|aqua|water ?park|splash", re.I), re.compile(r"\bspa\b|thalasso|wellness|therm", re.I), re.compile(r"beach|strand|playa|platja|plage|spiaggia|seaside|sea side", re.I)


def _j(b): return json.loads(b.decode("utf-8") if isinstance(b, bytes) else b)


def km(a, b, c, d):
    """Entfernung zweier Punkte in Kilometern (Luftlinie)."""
    a, b, c, d = map(math.radians, (a, b, c, d)); q = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 12742 * math.asin(min(1, math.sqrt(q)))


# ================================================================ Hotels
def hole_hotels(netz, schluessel, ab=0, sorte="popularity"):
    J = _j(netz.hole("Xotelo", XO + "list?location_key=%s&limit=100&offset=%d&sort=%s" % (schluessel, ab, sorte), KOPF, timeout=20))
    if J.get("error") or not isinstance(J.get("result"), dict): raise ValueError("Xotelo: " + str(J.get("error"))[:80])
    return int(J["result"].get("total_count") or 0), [h for h in map(unterkunft, J["result"].get("list") or []) if h]


def unterkunft(x):
    """Wie hotel(), nur mit Ferienwohnungen, Hoefen und Villen. Ein Hotel, das nur "Villa" heisst, bleibt ein Hotel."""
    art = str(x.get("accommodation_type") or "Hotel") if isinstance(x, dict) else ""; a = ART_HAUS.get(art)
    h = hotel({**x, "accommodation_type": "Hotel"} if a is not None else x)
    if not h or a == 7: return None
    if a is not None: h[10] = a
    if h[10] in (3, 4) and RE_HAUS.search(h[2]) and not re.search(r"hotel|resort|garni|residence|residenz|pension|b&b|suites|rooms|zimmer", h[2], re.I): h[10] = 6
    if h[10] in (3, 4, 5) and re.search(r"\bhotel\b", h[2], re.I): h[10] = 0
    return h


def hotel(x):
    """[Nummer, Ortsnummer, Name, Adresse bei Tripadvisor, Note, Stimmen, Breite, Laenge, Bild, Merkmale, Art] oder None, wenn etwas Wichtiges fehlt."""
    try:
        m = re.fullmatch(r"g(\d{3,9})-d(\d{3,9})", x["key"]); art = str(x.get("accommodation_type") or "Hotel"); r = x.get("review_summary") or {}; g = x["geo"]
        if not m or art not in ART: return None
        n = re.sub(r"\s+", " ", html.unescape(str(x["name"]))).strip()[:80]; note, stimmen = float(r.get("rating") or 0), int(r.get("count") or 0); la, lo = round(float(g["latitude"]), 5), round(float(g["longitude"]), 5)
        if not n or not -85 < la < 85 or not -180 <= lo <= 180 or (la == 0 and lo == 0): return None
        l = " ".join(map(str, x.get("merchandising_labels") or [])).lower(); fl = AI * ("all inclusive" in l or "all-inclusive" in art.lower()) | FR * ("breakfast" in l)
        if RE_ERW.search(n) and not RE_KIND.search(n): fl |= ERW
        fl |= FAM * bool(RE_FAM.search(n)) | SPA * bool(RE_SPA.search(n)) | STR * bool(RE_STR.search(n))
        u = re.search(r"/Hotel_Review-(g\d+-d\d+[^\"'<>\s?#]*)\.html$", str(x.get("url") or "")); b = TA_BILD.match(str(x.get("image") or ""))
        return [int(m[2]), int(m[1]), n, u[1] if u else "", note, stimmen, la, lo, b[1] if b else "", fl, ART[art]]
    except (KeyError, TypeError, ValueError): return None


def hole_raten(netz, g, d, von, bis, erw=2, zimmer=1):
    """Preise je Nacht und Zimmer in Euro, billigster zuerst: [[Preis, Buchungsseite], ...]. Leer heisst: fuer diese Tage gibt es nichts. erw = alle Reisenden zusammen."""
    J = _j(netz.hole("Xotelo", XO + "rates?hotel_key=g%d-d%d&chk_in=%s&chk_out=%s&adults=%d&rooms=%d&currency=EUR" % (g, d, von, bis, erw, zimmer), KOPF, timeout=18))
    if J.get("error") or not isinstance(J.get("result"), dict): raise ValueError("Xotelo: " + str(J.get("error"))[:80])
    if (J["result"].get("currency") or "EUR") != "EUR": raise ValueError("falsche Waehrung")
    return raten(J["result"].get("rates") or [])


def raten(l):
    o = {}
    for r in l:
        try: p = float(r["rate"]) + float(r.get("tax") or 0); n = re.sub(r"^Official.*", "Hotel direkt", re.sub(r"\.com$", "", str(r["name"]).strip()))[:24]
        except (KeyError, TypeError, ValueError): continue
        if 8 <= p <= 9000 and n and (n not in o or p < o[n]): o[n] = p
    return [[round(p), n] for n, p in sorted(o.items(), key=lambda q: q[1])]


GROSSE = {"Booking", "Expedia", "Hotels", "Agoda", "Trip", "Priceline", "Hotel direkt"}


def glaubhaft(l):
    """Der kleinste Preis, dem man trauen kann. Massstab sind die grossen Seiten: Liegt ein kleiner Anbieter weit darunter, fehlt meist etwas (Verpflegung, Steuern), dann zaehlt der naechste."""
    if not l: return None
    p = [x[0] for x in l]; g = sorted(x[0] for x in l if x[1] in GROSSE); m = g if len(g) > 1 else sorted(p); ab = m[len(m) // 2] * (.62 if len(g) > 1 else .75 if len(p) > 2 else 0)
    return next((x for x in p if x >= ab), p[0])


# ================================================================ Fahrzeiten mit dem Auto
OSRM = "https://routing.openstreetmap.de/routed-car/table/v1/driving/"


def hole_fahrten(netz, start, ziel):
    """Von jedem Startort zu jedem Ziel: (Kilometer, Minuten) als Listen [Start][Ziel], None = kein Weg. Zusammen hoechstens 100 Punkte."""
    p = ";".join("%.4f,%.4f" % (lo, la) for la, lo in list(start) + list(ziel)); n = len(start)
    J = _j(netz.hole("Fahrzeiten", OSRM + p + "?annotations=duration,distance&sources=" + ";".join(map(str, range(n))) + "&destinations=" + ";".join(map(str, range(n, n + len(ziel)))), KOPF, timeout=60))
    if J.get("code") != "Ok": raise ValueError("Fahrzeiten: " + str(J.get("code"))[:60])
    um = lambda M, t: [[None if v is None else round(v / t) for v in r] for r in M]
    return um(J["distances"], 1000), um(J["durations"], 60)


# ================================================================ OpenStreetMap
OVERPASS = ("https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter")


def hole_osm(netz, kiste, nr=0):
    """Kueste, Straende und Hotels mit Sterne-Angabe in einem Rechteck (Sued, West, Nord, Ost)."""
    k = "%.3f,%.3f,%.3f,%.3f" % tuple(kiste); f = '[out:json][timeout:50];way[natural=coastline](%s);out geom;nwr[natural=beach](%s);out geom;nwr[tourism~"^(hotel|resort|guest_house|apartment)$"][stars](%s);out tags center;' % (k, k, k)
    return osm_lesen(_j(netz.hole("Overpass %d" % (nr % 2), OVERPASS[nr % 2] + "?data=" + urllib.parse.quote(f, safe=""), KOPF, timeout=60)))


def osm_lesen(J):
    if not isinstance(J.get("elements"), list) or "rror" in str(J.get("remark") or ""): raise ValueError("Overpass: " + str(J.get("remark"))[:80])
    kueste, strand, sterne = [], [], []; pkt = lambda g: [(p["lat"], p["lon"]) for p in g or [] if p and "lat" in p]
    for e in J["elements"]:
        t = e.get("tags") or {}
        if t.get("stars") and t.get("tourism"):
            s = re.match(r"\s*([1-5])", str(t["stars"])); c = e.get("center") or e
            if s and "lat" in c: sterne.append((c["lat"], c["lon"], t.get("name:en") or t.get("name") or "", int(s[1]), t.get("name") or ""))
        elif t.get("natural") == "coastline":
            g = pkt(e.get("geometry")); g and kueste.append(g)
        elif t.get("natural") == "beach":
            info = (str(t.get("name:de") or t.get("name:en") or t.get("name") or "")[:40], sand(t.get("surface")))
            linien = [pkt(e.get("geometry"))] if e.get("geometry") else [pkt(m.get("geometry")) for m in e.get("members") or [] if m.get("role") != "inner"] if e.get("members") else [[(e["lat"], e["lon"])]] if "lat" in e else []
            for g in linien:
                if g: strand.append((g, info))
    return {"kueste": kueste, "strand": strand, "sterne": sterne}


def sand(s):
    """1 Sand, 2 Kies oder Stein, 0 unbekannt"""
    s = str(s or "").lower(); return 1 if "sand" in s else 2 if re.search(r"pebble|gravel|shingle|stone|rock|cobble", s) else 0


class Kueste:
    """Sucht zu einem Punkt die naechste Linie. Linien liegen in einem Gitter aus 600-Meter-Kaesten, darum geht es auch bei grossen Inseln schnell."""
    KASTEN = 600.0
    def __init__(s, breite): s.k, s.g, s.n = 111320 * math.cos(math.radians(breite)), {}, 0
    def dazu(s, linie, info=None):
        p = [(lo * s.k, la * 110574) for la, lo in linie]
        for a, b in zip(p, p[1:] or p):
            for i in range(math.floor(min(a[0], b[0]) / s.KASTEN), math.floor(max(a[0], b[0]) / s.KASTEN) + 1):
                for j in range(math.floor(min(a[1], b[1]) / s.KASTEN), math.floor(max(a[1], b[1]) / s.KASTEN) + 1): s.g.setdefault((i, j), []).append((a, b, info))
        s.n += 1
    def abstand(s, la, lo, weit=30000):
        if not s.g: return None, None
        x, y = lo * s.k, la * 110574; ci, cj = math.floor(x / s.KASTEN), math.floor(y / s.KASTEN); best, wer = None, None
        for r in range(int(weit / s.KASTEN) + 2):
            if best is not None and best <= (r - 1) * s.KASTEN: break
            for i in range(ci - r, ci + r + 1):
                for j in ((cj - r, cj + r) if abs(i - ci) < r else range(cj - r, cj + r + 1)):
                    for a, b, info in s.g.get((i, j), ()):
                        ax, ay, dx, dy = a[0] - x, a[1] - y, b[0] - a[0], b[1] - a[1]; q = dx * dx + dy * dy; t = 0 if q == 0 else max(0, min(1, -(ax * dx + ay * dy) / q)); d = math.hypot(ax + t * dx, ay + t * dy)
                        if best is None or d < best: best, wer = d, info
        return (None, None) if best is None or best > weit else (best, wer)


def kueste_fest(datei):
    """Mitgelieferte grobe Kuestenlinie je Ziel, bis OpenStreetMap die genaue liefert."""
    o = {}
    for k, linien in json.loads(gzip.decompress(datei.read_bytes())).items():
        o[k] = []
        for l in linien:
            x = y = 0; p = []
            for i in range(0, len(l), 2): x += l[i]; y += l[i + 1]; p.append((y / 1e4, x / 1e4))
            o[k].append(p)
    return o


FUELL = set("hotel hotels resort resorts spa the by a an and de la le el & beach suites suite apartments apartment aparthotel club otel boutique palace grand all inclusive adults only wellness".split())
def worte(n):
    w = [x for x in re.sub(r"[^a-z0-9]+", " ", glatt(n)).split() if x]; k = [x for x in w if x not in FUELL]; return set(k or w)
def glatt(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s.lower().replace("ı", "i").replace("ø", "o").replace("ß", "ss")) if not unicodedata.combining(c))


def sterne_finden(la, lo, name, liste):
    """Passender Eintrag aus OpenStreetMap: aehnlicher Name ganz in der Naehe."""
    w, best, wert = worte(name), None, 0
    for q in liste:
        if abs(q[0] - la) > .006 or abs(q[1] - lo) > .009: continue
        d = km(la, lo, q[0], q[1]) * 1000; n = [worte(x) for x in {q[2], q[4]} if x]
        s = max((len(w & v) / max(1, min(len(w), len(v))) * (.6 + .4 * len(w & v) / max(1, len(w | v))) for v in n), default=0)
        if (d <= 500 and s >= .72 or d <= 180 and s >= .45) and s > wert: best, wert = q[3], s
    return best


# ================================================================ Wetter
def hole_wetter(netz, la, lo, jahre):
    """Monatsmittel: [Tag, Nacht, Sonnenstunden am Tag, Regentage im Monat], je 12 Werte."""
    J = _j(netz.hole("Open-Meteo", "https://archive-api.open-meteo.com/v1/archive?latitude=%.3f&longitude=%.3f&start_date=%d-01-01&end_date=%d-12-31&daily=temperature_2m_max,temperature_2m_min,sunshine_duration,precipitation_sum&timezone=auto" % (la, lo, jahre[0], jahre[-1]), KOPF, timeout=40))["daily"]
    m = [[[], [], [], 0, set()] for _ in range(12)]
    for i, t in enumerate(J["time"]):
        q = m[int(t[5:7]) - 1]; a, b, c, d = (J[k][i] for k in ("temperature_2m_max", "temperature_2m_min", "sunshine_duration", "precipitation_sum")); q[4].add(t[:4])
        if a is not None: q[0].append(a)
        if b is not None: q[1].append(b)
        if c is not None: q[2].append(c / 3600)
        if d is not None and d >= 1: q[3] += 1
    mi = lambda v: sum(v) / len(v)
    return [[round(mi(q[0]), 1) for q in m], [round(mi(q[1]), 1) for q in m], [round(mi(q[2]), 1) for q in m], [round(q[3] / max(1, len(q[4]))) for q in m]]


def hole_meer(netz, la, lo, jahr):
    """Meerestemperatur je Monat, 12 Werte."""
    J = _j(netz.hole("Open-Meteo Meer", "https://marine-api.open-meteo.com/v1/marine?latitude=%.3f&longitude=%.3f&start_date=%d-01-01&end_date=%d-12-31&hourly=sea_surface_temperature&cell_selection=sea" % (la, lo, jahr, jahr), KOPF, timeout=40))["hourly"]
    m = [[] for _ in range(12)]
    for t, v in zip(J["time"], J["sea_surface_temperature"]):
        if v is not None: m[int(t[5:7]) - 1].append(v)
    if any(len(q) < 200 for q in m): raise ValueError("Meer unvollstaendig")
    return [round(sum(q) / len(q), 1) for q in m]


# ================================================================ Auswaertiges Amt
AA = "https://www.auswaertiges-amt.de/opendata/travelwarning"
def hole_hinweise(netz, laender):
    """{Land: [Nummer, Art, Titel, Stand]}. Art: 3 Reisewarnung, 2 Teilreisewarnung, 0 nur Hinweise"""
    R = _j(netz.hole("Auswärtiges Amt", AA, KOPF, timeout=30))["response"]; o = {}
    for nr, x in R.items():
        if isinstance(x, dict) and x.get("countryCode") in laender and "title" in x: o[x["countryCode"]] = [str(nr), 3 if x.get("warning") or x.get("situationWarning") else 2 if x.get("partialWarning") or x.get("situationPartWarning") else 0, str(x["title"])[:160], int(x.get("effective") or x.get("lastModified") or 0)]
    if len(o) < len(laender) * .7: raise ValueError("Reisehinweise unvollstaendig (%d)" % len(o))
    return o


def hole_einreise(netz, nr):
    """Ausweise, Visum und die Seite des Landes, wie das Amt sie nennt."""
    R = _j(netz.hole("Auswärtiges Amt", AA + "/" + nr, KOPF, timeout=30))["response"]; return einreise(next(x for k, x in R.items() if isinstance(x, dict) and "content" in x)["content"])


def einreise(h):
    t = re.sub(r"<h[1-6][^>]*>", "\n§", h); t = re.sub(r"[ \t\xa0]+", " ", html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"</(p|li|h\d|div)>|<br ?/?>", "\n", t)))); t = re.sub(r"\n\s*\n+", "\n", t)      # § = Ueberschrift
    def dok(n): m = re.search(r"(?:^|\n)\s*%s:\s*(Ja|Nein)\b([^\n]{0,160})" % n, t); return (m[1] + m[2]).strip(" ,.") if m else ""
    v = re.search(r"§\s*Visum[^\n]{0,40}\n([^§]{10,3000})", t); vi = ""
    if v:
        for satz in re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ])", v[1].replace("\n", " ").strip()):
            if len(vi) + len(satz) > 260: break
            vi = (vi + " " + satz).strip()
    l = re.search(r"https://www\.auswaertiges-amt\.de/de/service/laender/[a-z0-9-]+-node", h)
    return {"pass": dok("Reisepass"), "perso": dok("Personalausweis"), "visum": vi, "seite": l[0] if l else ""}


# ================================================================ Schulferien
def hole_ferien(netz, von, bis):
    """{Bundesland: [[Anfang, Ende, Name], ...]}"""
    o = {}
    for x in _j(netz.hole("Ferien", "https://openholidaysapi.org/SchoolHolidays?countryIsoCode=DE&languageIsoCode=DE&validFrom=%s&validTo=%s" % (von, bis), KOPF, timeout=25)):
        n = next((q["text"] for q in x.get("name") or [] if q.get("language") == "DE"), "Ferien")
        for u in x.get("subdivisions") or []:
            b = str(u.get("code") or "")[:5]
            if re.fullmatch(r"DE-[A-Z]{2}", b): o.setdefault(b[3:], []).append([x["startDate"], x["endDate"], n[:24]])
    if len(o) < 14: raise ValueError("Ferien unvollstaendig (%d Laender)" % len(o))
    return {k: sorted(v) for k, v in sorted(o.items())}


# ================================================================ Airbnbs
def hole_bnb_liste(netz):
    """Neueste Datei je Gebiet: {"spain/islas-baleares/mallorca": (Datum, Adresse)}"""
    o = {}
    for u, k, d in re.findall(r"(https?://data\.insideairbnb\.com/([^\"'<>\s]+?)/(\d{4}-\d\d-\d\d)/data/listings\.csv\.gz)", html.unescape(netz.hole("Inside Airbnb", "https://insideairbnb.com/get-the-data/", KOPF, timeout=30).decode("utf-8", "replace"))):
        k = urllib.parse.unquote(k).lower()
        if k not in o or d > o[k][0]: o[k] = (d, u)
    if len(o) < 40: raise ValueError("Liste von Inside Airbnb unvollstaendig (%d)" % len(o))
    return o


EXTRA = (("pool", r"\bpool\b(?! table)"), ("klima", r"air conditioning|\bac\b|central air"), ("wlan", r"wifi|wi-fi"), ("kueche", r"\bkitchen\b|kitchenette"), ("wasch", r"\bwasher\b|washing machine"), ("park", r"free parking|free driveway|free street|parking on premises|free residential"), ("strand", r"beachfront|beach access|waterfront"), ("balkon", r"balcony|patio|terrace"), ("tiere", r"pets allowed"), ("whirl", r"hot tub"), ("blick", r"(sea|ocean|beach|bay) view"), ("arbeit", r"workspace"), ("sauna", r"\bsauna"), ("kamin", r"fireplace"), ("lade", r"\bev charger|electric vehicle"))          # Stelle = Bit, dieselbe Reihenfolge wie EX in reisen_kern.js. Neue Merkmale hinten anfuegen und BNB_FASSUNG in reisen.py aendern
RAUM = {"Entire home/apt": 0, "Private room": 1, "Hotel room": 1}


def bnb_zeile(z, kurs):
    """[Nummer, Name, Raum, Personen, Schlafzimmer, Betten, Preis je Nacht, Naechte mindestens, Note, Bewertungen, Breite, Laenge, Bild, Extras, Superhost] oder None"""
    try:
        if z["room_type"] not in RAUM: return None
        n, note = int(z["number_of_reviews"] or 0), float(z["review_scores_rating"] or 0); mn = int(float(z["minimum_nights"] or 1))
        if n < 8 or note < 4.2 or mn > 20: return None
        b = re.match(r"https://a\d\.muscache\.com/([^?\"'<>\s]+)", z["picture_url"] or ""); name = re.sub(r"\s+", " ", html.unescape(z["name"] or "")).strip()[:70]
        if not b or not name: return None
        p = re.sub(r"[^\d.]", "", z.get("price") or ""); p = round(float(p) / kurs) if p else None
        if p is not None and not 12 <= p <= 1500: return None
        a = (z.get("amenities") or "").lower(); ex = sum(1 << i for i, (_, r) in enumerate(EXTRA) if re.search(r, a))
        return [int(z["id"]), name, RAUM[z["room_type"]], int(float(z["accommodates"] or 2)), int(float(z.get("bedrooms") or 0)), int(float(z.get("beds") or 0)), p, mn, round(note, 2), n, round(float(z["latitude"]), 5), round(float(z["longitude"]), 5), b[1], ex, int(z.get("host_is_superhost") == "t")]
    except (KeyError, TypeError, ValueError): return None


def hole_bnbs(netz, url, orte, kurs, hoechstens=170, sekunden=70):
    """Liest eine grosse Liste Zeile fuer Zeile und behaelt je Ziel die besten. orte: [(id, Breite, Laenge, Radius)]"""
    import heapq, time
    teile = urllib.parse.urlsplit(url); url = urllib.parse.urlunsplit((teile.scheme, teile.netloc, urllib.parse.quote(urllib.parse.unquote(teile.path)), "", ""))
    if netz.rest() < 5: raise TimeoutError("keine Zeit")
    ende, haufen, n, mit = time.monotonic() + min(sekunden, netz.rest()), {o[0]: {} for o in orte}, 0, 0; csv.field_size_limit(10 ** 7)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": KOPF["User-Agent"]}), timeout=30) as r, gzip.GzipFile(fileobj=r) as g:
        for z in csv.DictReader(io.TextIOWrapper(g, encoding="utf-8", errors="replace", newline="")):
            n += 1
            if n % 500 == 0 and time.monotonic() > ende: raise TimeoutError("zu gross")
            q = bnb_zeile(z, kurs)
            if not q: continue
            o = min(((km(q[10], q[11], la, lo) / rad, i) for i, la, lo, rad in orte), default=(9, None))
            if o[0] > 1: continue
            mit += q[6] is not None; wert = (q[8] - 4) * 3 + math.log10(q[9]) + (.4 if q[14] else 0) + (.5 if q[13] & 1 else 0) + (.6 if q[13] & 64 else 0)
            # je Ziel nach Preisgruppe und Zimmerart getrennt sammeln, sonst blieben nur teure Villen uebrig
            je = q[6] / max(1, min(q[3], 4)) if q[6] else None; gross = q[3] >= 8 and not q[2]          # grosse Haeuser fuer Gruppen bekommen ihren eigenen Platz
            f = haufen[o[1]].setdefault((q[2], 9 if je is None else 0 if je < 25 else 1 if je < 45 else 2 if je < 80 else 3, gross), []); platz = hoechstens // (9 if gross else 6)
            heapq.heappush(f, (wert, q[0], q)) if len(f) < platz else heapq.heappushpop(f, (wert, q[0], q))
    with netz.schloss: netz.gut["Inside Airbnb"] = netz.gut.get("Inside Airbnb", 0) + 1
    beste = lambda g, gross, k: [q for _, _, q in sorted((x for s, f in g.items() if s[2] == gross for x in f), reverse=True)][:k]
    return n, mit, {o: beste(g, False, hoechstens) + beste(g, True, hoechstens // 2) for o, g in haufen.items()}


# ================================================================ Fluege (nur mit eigenem Token)
def hole_fluege(netz, token, von, nach, monat):
    """Guenstigste Fluege hin und zurueck in einem Monat, je Reiselaenge der billigste: {"k"|"m"|"l": [Preis, Hinflug, Rueckflug, Umstiege]}. Quelle: Suchen anderer Nutzer bei Aviasales, wenige Tage alt."""
    j, m = map(int, monat.split("-")); folge = "%d-%02d" % (j + (m == 12), m % 12 + 1); o = {}
    for rueck in (monat, folge):
        u = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates?origin=%s&destination=%s&departure_at=%s&return_at=%s&one_way=false&direct=false&sorting=price&currency=eur&market=de&limit=100" % (von, nach, monat, rueck)
        J = _j(netz.hole("Flugpreise", u, {"X-Access-Token": token, "Accept-Encoding": "gzip"}, timeout=15))
        if not J.get("success"): raise ValueError("Flugpreise: " + str(J.get("error"))[:80])
        for x in J.get("data") or []:
            try: p, a, b = round(float(x["price"])), x["departure_at"][:10], x["return_at"][:10]; t = (datetime.fromisoformat(b) - datetime.fromisoformat(a)).days
            except (KeyError, TypeError, ValueError): continue
            k = "k" if 1 <= t <= 5 else "m" if t <= 10 else "l" if t <= 21 else ""
            if t < 1 or not k or not 15 <= p <= 5000: continue
            if k not in o or p < o[k][0]: o[k] = [p, a, b, max(int(x.get("transfers") or 0), int(x.get("return_transfers") or 0))]
    return o


def jetzt_utc(t): return datetime.fromtimestamp(t, timezone.utc)
