"""NecroBull Berge: Wandergegenden mit Touren, Hoehen, Unterkuenften und Preisen fuer den Schalter "Berge" der Reise-Seite.
Laeuft bei GitHub gleichzeitig mit reisen.py und hat einen eigenen Zwischenspeicher. Je Lauf kommt nur ein Stueck dazu, was da ist, bleibt.
Overpass / OpenStreetMap   Wanderwege mit Verlauf und Schwierigkeit (ODbL)
Tilezen (bei AWS)          Hoehe entlang der Wege. Das Bergwetter holt die Seite selbst von Open-Meteo, ganz frisch
Xotelo                     Hotels, Ferienwohnungen, Hoefe und Villen mit Preisen (Grundlage: Tripadvisor)
Open Data Hub Suedtirol    amtliches Verzeichnis der Haeuser, Hoefe und Ferienwohnungen (CC0, Quelle LTS)
Inside Airbnb              Airbnbs im Trentino (CC BY 4.0)"""
import gzip, json, math, os, re, sys, time, traceback, urllib.parse, zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ORT = Path(__file__).resolve().parent
sys.path.insert(0, str(ORT))
import aktien_quellen as AQ
import reisen as RE
import reisen_quellen as Q

FEST = ORT / "reisen" / "berge.json"
CACHE = Path.home() / ".cache" / "necrobull" / "berge.json.gz"
TAG, FASSUNG = 86400, 3                                              # FASSUNG hochzaehlen, wenn Touren neu gerechnet werden sollen
JE_ORT, JE_HAUS, TOUREN = 90, 90, 24
ART = {"Condominium": 3, "Villa": 6, "Farmhouse": 5, "Cottage": 6, "Cabin/Campground": 7, "Lodge": 4, "Specialty Lodging": 4, "Ranch": 5, "Specialty B&B": 4, "Specialty Inn": 4, "Limited Service Property": 0, "Apartment Hotel": 3, "Vacation Rental": 3, "Hostel": 7}
WOHNEN = (3, 5, 6)                                                   # Ferienwohnung, Hof, Villa oder Haus. Alles andere zeigt die Seite bei den Hotels
HAUS = re.compile(r"\bvill[ae]\b|chalet|ferienhaus|ferienhäus|landhaus|berghaus|holiday home|casa vacanze|cottage|almhütte|berghütte", re.I)
KEIN = re.compile(r"ferrata|klettersteig|kletter|\bski|schnee|winter|loipe|rodel|via alpina|jakobsweg|fernwander|weitwander|\be ?\d\d?\b|etappe|stage|traversata|sentiero italia|trail run|mtb", re.I)


def lade():
    try: return json.loads(gzip.decompress(CACHE.read_bytes()))
    except Exception: return {}


def sichere(S):
    try: CACHE.parent.mkdir(parents=True, exist_ok=True); n = CACHE.with_name(CACHE.name + ".neu"); n.write_bytes(gzip.compress(RE.js(S).encode("utf-8"), 5)); os.replace(n, CACHE)
    except Exception as e: print("Berge: Zwischenspeicher nicht geschrieben (%s)" % e)


def fehler(was, e): print("Berge: %s ging nicht (%s: %s)" % (was, type(e).__name__, str(e)[:110]))


# ================================================================ Wege aus OpenStreetMap
STUFE = {"strolling": 1, "hiking": 1, "mountain_hiking": 2, "demanding_mountain_hiking": 3, "alpine_hiking": 4, "demanding_alpine_hiking": 5, "difficult_alpine_hiking": 5}


def overpass(netz, f, nr):
    """Die Server sind oft ausgelastet. Darum kleine Anfragen mit knapper Zeit, kurz warten und dann beim anderen Server fragen."""
    kopf, letzter = "[out:json][timeout:25][maxsize:100000000];", None
    for v in range(2):
        wer = "Overpass Berge %d" % ((nr + v) % 2); netz.p.pop(wer, None)
        try:
            J = json.loads(netz.hole(wer, Q.OVERPASS[(nr + v) % 2] + "?data=" + urllib.parse.quote(kopf + f, safe=""), Q.KOPF, timeout=40).decode("utf-8"))
            if isinstance(J.get("elements"), list) and "rror" not in str(J.get("remark") or ""): return J["elements"]
            letzter = ValueError("Overpass: " + str(J.get("remark"))[:80])
        except AQ.Pause: raise
        except Exception as e: letzter = e
        time.sleep((3 + 4 * v) * AQ.ATEM)
    raise letzter


def hole_wege(netz, o, nr=0):
    """Erst nur Namen und Lage, dann den Verlauf der Wege, die in Frage kommen."""
    la, lo = o["p"]; a, b = o["kt"] / 111, o["kt"] / 111 / math.cos(math.radians(la)); k = "(%.3f,%.3f,%.3f,%.3f)" % (la - a, lo - b, la + a, lo + b)
    l = vorwahl(overpass(netz, 'relation[route~"^(hiking|foot)$"][name]%s;out tags bb;' % k, nr), o)
    if not l: return []
    return overpass(netz, "relation(id:%s)->.r;.r out geom;way(r.r)[~\"^(sac_scale|via_ferrata_scale)$\"~\".\"];out tags;" % ",".join(map(str, l)), nr)


def tippnr(t, o): return next((i for i, x in enumerate(o["t"]) if re.search(x[0], t.get("name", "") + " " + t.get("name:de", ""), re.I)), None)


def vorwahl(E, o, n=46):
    l = []
    for e in E:
        t, g = e.get("tags") or {}, e.get("bounds")
        if e.get("type") != "relation" or not t.get("name") or t.get("network") in ("iwn", "nwn"): continue
        tipp = tippnr(t, o)
        if KEIN.search(t["name"] + " " + t.get("name:de", "")) and tipp is None: continue
        d = Q.km(g["minlat"], g["minlon"], g["maxlat"], g["maxlon"]) if g else 3
        if not .35 <= d <= (22 if tipp is not None else 15): continue
        schoen = name_schoen(t); nah = Q.km((g["minlat"] + g["maxlat"]) / 2, (g["minlon"] + g["maxlon"]) / 2, *o["p"]) if g else 5
        l.append(((12 if tipp is not None else 0) + 2.5 * (t.get("roundtrip") == "yes") - 2.5 * bool(re.match(r"Weg \d", schoen) or not re.search(r"[a-zäöü]{4}", schoen)) + (1.5 if 1 <= d <= 7 else 0) + (.8 if t.get("network") == "lwn" else 0) - .15 * nah, e["id"]))
    return [i for _, i in sorted(l, reverse=True)[:n]]


def meter(a, b): return Q.km(a[0], a[1], b[0], b[1]) * 1000


def name_schoen(t):
    """Deutscher Name ohne Verdopplung: "Panoramaweg (Villnöß) - Sentiero Panorama (Funes)" wird "Panoramaweg (Villnöß)", "3 - A => B" wird "Weg 3: A bis B"."""
    n = re.sub(r"\s+", " ", (t.get("name:de") or t.get("name") or "")).strip()
    n = re.sub(r"\s*(=>|->|→|➔|<=>|↔)\s*", " bis ", n); m = re.match(r"^(?:AVS |CAI |Weg |Nr\.? ?)?(\d{1,3}[A-Za-z]?)\s*[-–:]\s*(.+)$", n)
    if m: n = "Weg %s: %s" % (m[1], m[2])
    elif not t.get("name:de") and re.search(r" [-–/] ", n) and re.search(r"sentiero|via |giro|percorso|lago|passeggiata|strada|troi|anello|alta via", n, re.I):
        T = [x for x in re.split(r" [-–/] ", n) if not re.search(r"\b(sentiero|via|giro|percorso|lago|passeggiata|strada|anello|alta via|del|delle|della)\b", x, re.I)]; n = T[0] if T else n
    return n[:70].strip(" -–")


def kette(seg):
    """Haengt die Teilstuecke eines Weges aneinander. Rueckgabe: laengste durchgehende Linie und ihr Anteil am Ganzen."""
    def lang(s): return sum(meter(a, b) for a, b in zip(s, s[1:]))
    alle = sum(lang(s) for s in seg); best = []
    if not seg or not alle: return [], 0, 0
    starts = [0] + ([i for i in range(1, len(seg))][:3] if len(seg) > 1 else [])
    for st in starts:
        rest = [list(s) for i, s in enumerate(seg) if i != st]; l = list(seg[st])
        while rest:
            k = min(((min(meter(l[-1], s[0]), meter(l[-1], s[-1])), 0, i) if min(meter(l[-1], s[0]), meter(l[-1], s[-1])) <= min(meter(l[0], s[0]), meter(l[0], s[-1])) else (min(meter(l[0], s[0]), meter(l[0], s[-1])), 1, i)) for i, s in enumerate(rest))
            if k[0] > 35: break
            s = rest.pop(k[2])
            if k[1]: l = l[::-1]
            if meter(l[-1], s[0]) > meter(l[-1], s[-1]): s = s[::-1]
            l += s[1:] if meter(l[-1], s[0]) < 1 else s
            if k[1]: l = l[::-1]
        if lang(l) > (lang(best) if best else 0): best = l
        if lang(best) >= .97 * alle: break
    return best, lang(best), lang(best) / alle


def schlank(l, tol=14):
    """Linie mit weniger Punkten (Douglas-Peucker), hoechstens tol Meter daneben."""
    if len(l) < 3: return l
    k = math.cos(math.radians(l[0][0])) * 111320; P = [(b * k, a * 110574) for a, b in l]; drin = {0, len(l) - 1}; st = [(0, len(l) - 1)]
    while st:
        a, b = st.pop(); ax, ay = P[a]; dx, dy = P[b][0] - ax, P[b][1] - ay; q = dx * dx + dy * dy; w, wo = 0, None
        for i in range(a + 1, b):
            t = 0 if q == 0 else max(0, min(1, ((P[i][0] - ax) * dx + (P[i][1] - ay) * dy) / q)); d = math.hypot(P[i][0] - ax - t * dx, P[i][1] - ay - t * dy)
            if d > w: w, wo = d, i
        if w > tol: drin.add(wo); st += [(a, wo), (wo, b)]
    return [l[i] for i in sorted(drin)]


def packe(l):
    """Linie als kurzer Text (Polyline, fuenf Stellen)."""
    o, x, y = [], 0, 0
    for a, b in l:
        for v, alt in ((round(a * 1e5), x), (round(b * 1e5), y)):
            d = v - alt; d = ~(d << 1) if d < 0 else d << 1
            while d >= 32: o.append(chr((32 | d & 31) + 63)); d >>= 5
            o.append(chr(d + 63))
        x, y = round(a * 1e5), round(b * 1e5)
    return "".join(o)


def punkte(l, n):
    """n gleich weit entfernte Punkte auf der Linie."""
    s = [0]
    for a, b in zip(l, l[1:]): s.append(s[-1] + meter(a, b))
    o, i = [], 0
    for k in range(n):
        z = s[-1] * k / (n - 1)
        while i < len(s) - 2 and s[i + 1] < z: i += 1
        t = 0 if s[i + 1] == s[i] else (z - s[i]) / (s[i + 1] - s[i]); o.append((l[i][0] + t * (l[i + 1][0] - l[i][0]), l[i][1] + t * (l[i + 1][1] - l[i][1])))
    return o


def waehle(E, o):
    """Aus allen Wegen einer Gegend die, die als Tagestour taugen. Bekannte zuerst, dann Runden mit Namen."""
    sac = {e["id"]: e.get("tags") or {} for e in E if e.get("type") == "way"}; l, da = [], set()
    for e in E:
        t = e.get("tags") or {}
        if e.get("type") != "relation" or not t.get("name"): continue
        tipp = tippnr(t, o); voll = " ".join(t.get(k, "") for k in ("name", "name:de", "description"))
        if KEIN.search(voll) and tipp is None: continue
        M = [m for m in e.get("members") or [] if m.get("type") == "way" and m.get("geometry") and not re.search(r"altern|excurs|approach|connect|link|shortcut|variant|platform", m.get("role") or "")]
        seg = [[(p["lat"], p["lon"]) for p in m["geometry"] if p] for m in M]; seg = [s for s in seg if len(s) > 1]
        linie, lang, anteil = kette(seg)
        if anteil < .8 or not .9 <= lang / 1000 <= (26 if tipp is not None else 21): continue
        S = [STUFE.get((sac.get(m["ref"]) or {}).get("sac_scale", ""), 0) for m in M]; steig = any((sac.get(m["ref"]) or {}).get("via_ferrata_scale", "0") not in ("0", "") for m in M); stufe = max(S or [0])
        if t.get("sac_scale") in STUFE: stufe = max(stufe, STUFE[t["sac_scale"]])
        if steig or stufe > 4: continue
        n = name_schoen(t); schl = re.sub(r"\W+", "", n.lower())
        if not n or schl in da: continue
        da.add(schl); ring = meter(linie[0], linie[-1]) < 180; km = lang / 1000; nummer = bool(re.match(r"Weg \d", n)) or not re.search(r"[a-zäöü]{4}", n)
        if ring is False and t.get("roundtrip") == "yes" and meter(linie[0], linie[-1]) < 600: ring = True
        # Ferne Wege, die nur den Rand der Gegend streifen, zaehlen weniger
        nah = min(meter(tuple(o["p"]), linie[0]), meter(tuple(o["p"]), linie[len(linie) // 2])) / 1000
        wert = (12 - .5 * (tipp or 0) if tipp is not None else 0) + 2.2 * ring - 2 * nummer + (1.5 if 3 <= km <= 14 else 0) + (.8 if stufe in (1, 2) else 0) - .12 * nah + (.8 if re.search(r"see|alm|wasser|klamm|panorama|höhen|schlucht|natur|erlebnis|runde|rundweg", n, re.I) else 0)
        l.append((wert, {"i": e["id"], "n": n, "km": km, "ring": int(ring), "s": stufe, "bek": round(sum(1 for x in S if x) / max(1, len(S)), 2), "tipp": tipp, "l": linie}))
    l.sort(key=lambda q: -q[0]); o_, tz = [], {}
    for _, x in l:
        if x["tipp"] is not None:
            if tz.get(x["tipp"], 0) >= 2: x["tipp"] = None
            else: tz[x["tipp"]] = tz.get(x["tipp"], 0) + 1
        o_.append(x)
    return o_[:TOUREN]


KACHEL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/12/%d/%d.png"          # offene Hoehenkacheln (Tilezen, bei AWS), etwa 25 Meter je Bildpunkt


def png(b):
    """Kleiner PNG-Leser fuer die Hoehenkacheln: 8 Bit, RGB oder RGBA, ohne Zeilensprung. Rueckgabe: Breite, Bytes je Punkt, Zeilen."""
    if b[:8] != b"\x89PNG\r\n\x1a\n": raise ValueError("kein PNG")
    p, d, w = 8, [], None
    while p < len(b):
        n = int.from_bytes(b[p:p + 4], "big"); art, t = b[p + 4:p + 8], b[p + 8:p + 8 + n]; p += 12 + n
        if art == b"IHDR": w, h, k = int.from_bytes(t[:4], "big"), int.from_bytes(t[4:8], "big"), {2: 3, 6: 4}[t[9]]
        elif art == b"IDAT": d.append(t)
    r, z, vor = zlib.decompress(b"".join(d)), [], bytearray(w * k)
    for y in range(h):
        f, l = r[y * (w * k + 1)], bytearray(r[y * (w * k + 1) + 1:(y + 1) * (w * k + 1)])
        for x in range(w * k if f else 0):
            a, c = l[x - k] if x >= k else 0, vor[x - k] if x >= k else 0; o = vor[x]
            if f == 4: q = a + o - c; pa, pb, pc = abs(q - a), abs(q - o), abs(q - c); v = a if pa <= pb and pa <= pc else o if pb <= pc else c
            else: v = a if f == 1 else o if f == 2 else (a + o) // 2
            l[x] = (l[x] + v) & 255
        z.append(l); vor = l
    return w, k, z


def hoehen(netz, P):
    """Hoehe je Punkt aus den Kacheln, in denen die Wege liegen."""
    T, o = {}, []
    for la, lo in P:
        q = math.sin(math.radians(la)); x, y = (lo + 180) / 360 * 4096, (.5 - math.log((1 + q) / (1 - q)) / (4 * math.pi)) * 4096; k = (int(x), int(y))
        if k not in T: T[k] = png(netz.hole("Hoehenkacheln", KACHEL % k, Q.KOPF, timeout=20))
        w, b, z = T[k]; l, i = z[int((y - k[1]) * 256)], int((x - k[0]) * 256) * b; o.append(l[i] * 256 + l[i + 1] + l[i + 2] / 256 - 32768)
    return o


def rechne(x, h):
    """Hoehenmeter, Gehzeit (wie auf Wegweisern: 4 km, 300 m hinauf oder 500 m hinunter je Stunde) und Schwierigkeit."""
    g = [sum(h[max(0, i - 1):i + 2]) / len(h[max(0, i - 1):i + 2]) for i in range(len(h))]; auf = ab = 0; anker = g[0]
    for v in g[1:]:                                                 # erst ab 8 Metern zaehlt es, sonst macht das grobe Gelaendemodell aus einem flachen Weg ein Auf und Ab
        if abs(v - anker) >= 8: auf += max(0, v - anker); ab += max(0, anker - v); anker = v
    if x["ring"]: auf = ab = (auf + ab) / 2
    w, s = x["km"] / 4, auf / 300 + ab / 500; zeit = max(w, s) + min(w, s) / 2; hm = max(auf, 0 if x["ring"] else auf)
    zahl = 3 if hm > 850 or x["km"] > 16 else 2 if hm > 380 or x["km"] > 10 else 1; stufe = max(zahl, x["s"]) if x["s"] else zahl
    r = lambda v, q: int(round(v / q) * q)
    return {"i": x["i"], "n": x["n"], "km": round(x["km"], 1), "auf": r(auf, 10), "ab": r(ab, 10), "h": r(max(h), 10), "t": r(min(h), 10), "z": max(15, r(zeit * 60, 15)), "s": stufe, "u": int(x["bek"] < .3), "ring": x["ring"], "k": int(stufe == 1 and x["km"] <= 7 and hm <= 220),
            "tipp": x["tipp"], "l": packe(schlank(x["l"])), "p": [int(round(v)) for v in g[::max(1, len(g) // 40)]]}


def touren(S, O, netz, jetzt, bis, je=1):          # was hier fehlt, holt die Seite im Browser des Besuchers
    if jetzt < S.get("tpause", 0): return
    T = S.setdefault("t", {}); a = []
    for n, o in enumerate(O["orte"]):
        e = T.get(o["id"], {})
        if jetzt - e.get("v", 0) < (1200 if e.get("n", 0) < 6 else 6 * 3600) or e.get("f") == FASSUNG and e.get("l") and jetzt - e.get("t", 0) < 100 * TAG: continue
        a.append((bool(e.get("l")), e.get("n", 0), n, o))
    nr = S.get("nr", 0)
    def eins(q):
        k, (_, _, _, o) = q
        try:
            W = waehle(hole_wege(netz, o, nr + k), o); P, wo = [], []
            for x in W: m = max(12, min(80, int(x["km"] * 1000 / 140))); wo.append((len(P), m)); P += punkte(x["l"], m)
            h = hoehen(netz, P); return o["id"], [rechne(x, h[a:a + m]) for x, (a, m) in zip(W, wo)]
        except AQ.Pause: return o["id"], None
        except Exception as e: return o["id"], e
    a.sort(key=lambda q: q[:3])
    with ThreadPoolExecutor(2) as ex: r = list(ex.map(eins, enumerate(a[:je])))
    if any(not isinstance(l, list) for _, l in r): S["nr"] = (nr + 1) % 2; S["tpause"] = jetzt + 3 * 3600          # Server ausgelastet: drei Stunden Ruhe
    for i, l in r:
        e = T.setdefault(i, {}); e["v"] = jetzt
        if l is None: e["n"] = e.get("n", 0) + 1; continue
        if not isinstance(l, list): e["n"] = e.get("n", 0) + 1; fehler("Touren %s" % i, l); continue
        T[i] = {"t": jetzt, "v": jetzt, "f": FASSUNG, "l": l}; print("Berge: %s %d Touren" % (i, len(l)))


# ================================================================ Unterkuenfte
def unterkunft(x):
    """Wie reisen_quellen.hotel, nur kennt es auch Villen, Hoefe und Huetten. Hier reichen drei Bewertungen, kleine Haeuser haben selten mehr."""
    art = str(x.get("accommodation_type") or "Hotel"); a = ART.get(art); y = dict(x)
    if a is not None: y["accommodation_type"] = "Hotel"
    h = Q.hotel(y)
    if not h: return None
    if a is not None: h[10] = a
    if HAUS.search(h[2]) and h[10] in (3, 4, 0) and not re.search(r"hotel|resort|garni|residence|residenz|pension|b&b|suites", h[2], re.I): h[10] = 6
    if re.search(r"\bhotel\b", h[2], re.I) and h[10] in (3, 4): h[10] = 0
    if h[10] in (0, 4) and re.search(r"residence|residenz|apart|appart|ferienwohnung|\bfewo\b", h[2], re.I) and not re.search(r"hotel|garni", h[2], re.I): h[10] = 3
    return h


def seite(netz, k, ab, sorte="popularity"):
    J = json.loads(netz.hole("Xotelo Berge", Q.XO + "list?location_key=g%s&limit=100&offset=%d&sort=%s" % (k, ab, sorte), Q.KOPF, timeout=20))
    if J.get("error") or not isinstance(J.get("result"), dict): raise ValueError("Xotelo: " + str(J.get("error"))[:80])
    return int(J["result"].get("total_count") or 0), [h for h in map(unterkunft, J["result"].get("list") or []) if h]


def unterkuenfte(S, O, netz, jetzt, bis):
    """Listen je Ort und je grosser Gegend. Behalten wird, was im Umkreis einer Wandergegend liegt."""
    L, H = S.setdefault("hl", {}), S.setdefault("h", {}); a = []
    for o in O["orte"]:
        for k in o["k"]: a += [(k, ab) for ab in (0, 100)]
    for k in dict.fromkeys(o["kg"] for o in O["orte"] if o.get("kg")): a += [(k, ab) for ab in range(0, 3000, 100)]
    a = [q for q in dict.fromkeys(a) if jetzt - L.get("%s+%d" % q, 0) > 20 * TAG and q[1] <= L.get(q[0] + "max", 9999)][:14]
    def eine(q):
        if time.monotonic() > bis: return q, None
        try: return q, seite(netz, *q)
        except AQ.Pause: return q, None
        except Exception as e: fehler("Liste %s ab %d" % q, e); return q, None
    with ThreadPoolExecutor(4) as ex: r = list(ex.map(eine, a))
    for q, e in r:
        if e is None: continue
        L["%s+%d" % q] = jetzt; L[q[0] + "max"] = max(0, e[0] - 1)
        for h in e[1]:
            i = min(((Q.km(h[6], h[7], *o["p"]) / o["ku"], o["id"]) for o in O["orte"]), default=(9, None))
            if i[0] <= 1 and h[4] >= 3: H.setdefault(i[1], {})[str(h[0])] = h + [jetzt]
    for i in H: H[i] = {d: h for d, h in H[i].items() if jetzt - h[-1] < 70 * TAG}


def beste(l):
    """Hotels und Haeuser getrennt, sonst verdraengen die Hotels mit vielen Bewertungen alle Ferienwohnungen."""
    ho = sorted((h for h in l if h[10] not in WOHNEN and h[5] >= 15), key=lambda h: -RE.beliebt(h))[:JE_ORT]; ha = sorted((h for h in l if h[10] in WOHNEN and h[5] >= 3), key=lambda h: -(RE.beliebt(h) + (.8 if h[10] == 6 else .3 if h[10] == 5 else 0)))[:JE_HAUS]; return ho + ha


def woche(jetzt):
    v = RE.zweiter_samstag(RE.heute(jetzt).year, 7)
    if v < RE.heute(jetzt) + timedelta(days=20): v = RE.zweiter_samstag(v.year + 1, 7)
    return v, v + timedelta(days=7)


def preise(S, O, netz, jetzt, bis, je=110):
    """Preis je Nacht fuer zwei in der zweiten Juliwoche, damit man vergleichen kann. Den echten Preis fuer die eigenen Tage holt die Seite live."""
    P = S.setdefault("p", {}); v, b = woche(jetzt); a = []
    for n, o in enumerate(O["orte"]):
        for r, h in enumerate(beste(list((S.get("h", {}).get(o["id"]) or {}).values()))):
            e = P.get(str(h[0]))
            if not e or jetzt - e[1] > (45 if e[0] else 60) * TAG: a.append((bool(e), r // 12, o["r"] != "Südtirol", n, h))
    a.sort(key=lambda q: q[:4])
    def eins(q):
        h = q[4]
        if time.monotonic() > bis: return
        try: l = Q.hole_raten(netz, h[1], h[0], v.isoformat(), b.isoformat())
        except AQ.Pause: return
        except Exception: return
        P[str(h[0])] = [Q.glaubhaft(l) or 0, jetzt]; time.sleep(.2 * AQ.ATEM)
    with ThreadPoolExecutor(5) as ex: list(ex.map(eins, a[:je]))


ODH = "https://tourism.api.opendatahub.com/v1/Accommodation?language=de&source=lts&active=true&pagesize=1000&latitude=%.4f&longitude=%.4f&radius=%d&fields=Id,Shortname,AccoTypeId,AccoCategoryId,Latitude,Longitude,Altitude,HasApartment,LocationInfo.MunicipalityInfo.Name.de"


def haeuser(S, O, netz, jetzt):
    """Amtliches Verzeichnis: Villen, Chalets, Ferienhaeuser und Hoefe in Suedtirol, ohne Preis und ohne Telefonnummern."""
    V = S.setdefault("v", {}); n = 0
    for o in O["orte"]:
        e = V.get(o["id"], {})
        if o["r"] != "Südtirol" or jetzt - e.get("t", 0) < 40 * TAG or jetzt - e.get("v", 0) < 3 * 3600: continue
        e = V.setdefault(o["id"], {}); e["v"] = jetzt
        try: J = json.loads(netz.hole("Open Data Hub", ODH % (*o["p"], o["ku"] * 1000), Q.KOPF, timeout=40))
        except AQ.Pause: return
        except Exception as x: fehler("Verzeichnis %s" % o["id"], x); continue
        l = [y for y in map(haus, J.get("Items") or []) if y]; l.sort(key=lambda y: (y[1], -y[2], y[0].lower())); e.update(t=jetzt, l=[y for y in l if y[1] == 0][:80] + [y for y in l if y[1] == 1][:40], n=int(J.get("TotalResults") or 0)); n += 1
        print("Berge: Verzeichnis %s: %d Unterkuenfte, davon %d Villen und Haeuser" % (o["id"], e["n"], sum(1 for y in l if y[1] == 0)))
        if n == 3: return


def haus(x):
    """[Name, 0 Haus oder 1 Hof, Sonnen oder Sterne, Gemeinde, Hoehe, Breite, Laenge] oder None"""
    try:
        n = re.sub(r"\s+", " ", str(x.get("Shortname") or "")).strip()[:70]; t = x.get("AccoTypeId"); la, lo = float(x["Latitude"]), float(x["Longitude"]); a = 0 if HAUS.search(n) and not re.search(r"hotel|pension|garni|b&b|residence", n, re.I) and t != "HotelPension" else 1 if t == "Farm" and x.get("HasApartment") else None
        if a is None or not n or not 45 < la < 48: return None
        k = re.match(r"([1-5])", str(x.get("AccoCategoryId") or "")); return [n, a, int(k[1]) if k else 0, str(x.get("LocationInfo.MunicipalityInfo.Name.de") or "")[:40], int(x.get("Altitude") or 0), round(la, 5), round(lo, 5)]
    except (KeyError, TypeError, ValueError): return None


BNB = {"italy/trentino-alto-adige-südtirol/trentino": ("fassa", "campiglio", "gardasee")}


def airbnbs(S, O, netz, jetzt, sekunden):
    B = S.setdefault("b", {})
    if jetzt - B.get("t", 0) < TAG: return
    try: l = Q.hole_bnb_liste(netz); B["t"] = jetzt
    except AQ.Pause: return
    except Exception as e: B["t"] = jetzt - TAG + 3 * 3600; return fehler("Inside Airbnb", e)
    for g, orte in BNB.items():
        if g not in l or B.get("d", {}).get(g) == l[g][0]: continue
        try: n, mit, r = Q.hole_bnbs(netz, l[g][1], [(o["id"], *o["p"], o["ku"]) for o in O["orte"] if o["id"] in orte], 1, 150, sekunden)
        except Exception as e: B["t"] = jetzt - TAG + 3 * 3600; fehler("Airbnbs %s" % g, e); continue
        B.setdefault("d", {})[g] = l[g][0]; B.setdefault("l", {}).update({i: t for i, t in r.items() if t}); print("Berge: Airbnbs %s vom %s: %d gelesen, %s" % (g, l[g][0], n, {i: len(t) for i, t in r.items()}))


# ================================================================ Ergebnis
def mitte(l): l = sorted(l); return l[len(l) // 2] if l else None
def billig(l): l = sorted(l); return l[len(l) // 4] if len(l) > 3 else None          # ein Viertel ist billiger


def werte_aus(S, O, jetzt):
    P, orte, teile = S.get("p") or {}, [], {}
    try:
        import ausstattung as AU
        hat = AU.Fertig().hat                                        # (Bits oder None, Website): was das Haus laut eigener Website hat
    except Exception as x: fehler("Ausstattung", x); hat = lambda k: (None, ""); AU = None
    for o in O["orte"]:
        i = o["id"]; T = (S.get("t", {}).get(i) or {}).get("l") or []; H = beste(list((S.get("h", {}).get(i) or {}).values())); V = S.get("v", {}).get(i) or {}; B = (S.get("b", {}).get("l") or {}).get(i) or []
        U = [[h[0], h[1], h[2], h[3], h[4], h[5], h[6], h[7], h[8], h[9], h[10], (P.get(str(h[0])) or [None])[0], *hat(h[0])] for h in H]; W = [[*x[:7], *(hat(AU.schluessel_v(x)) if AU else (None, ""))] for x in V.get("l") or []]; ho, ha = [u[11] for u in U if u[10] not in WOHNEN and u[11]], [u[11] for u in U if u[10] in WOHNEN and u[11]]
        q = {k: o[k] for k in ("id", "n", "l", "r", "p", "h", "o", "m", "i", "g", "d", "t")}; q["kt_"] = o["kt"]; q.update(nt=len(T), nu=len(U), nh=sum(1 for u in U if u[10] in WOHNEN), nv=len(V.get("l") or []), nb=len(B), ph=mitte(ho) if len(ho) > 3 else None, pw=mitte(ha) if len(ha) > 3 else None, hq=billig(ho), wq=billig(ha), nk=sum(1 for t in T if t["k"]), sa=sum(1 for u in U + [[None] * 5 + x for x in W] if (u[12] or 0) & 4096))
        orte.append(q); teile[i] = {"ts": jetzt, "t": T, "u": U, "v": W, "vn": V.get("n") or 0, "b": B, "bs": (S.get("b", {}).get("d") or {}).get("italy/trentino-alto-adige-südtirol/trentino") if B else None}
    v, b = woche(jetzt); return {"ts": jetzt, "laender": O["laender"], "woche": [v.isoformat(), b.isoformat()], "orte": orte, "vz": kurzliste(teile)}, teile


def kurzliste(teile):
    """Haeuser aus dem amtlichen Verzeichnis, bei denen wir wissen, was dabei ist: [Name, Gemeinde, Gegend, Website, Bits, 0 Haus oder 1 Hof]. Damit kann die KI sagen, welche eine Sauna haben"""
    da, l = set(), []
    for i, t in teile.items():
        for x in t["v"]:
            k = {x[8] or x[0].lower(), (x[0].lower(), x[3])}
            if not (x[7] or 0) & 32767 or k & da: continue
            da |= k; l.append([x[0], x[3], i, x[8], x[7] & 32767, x[1]])
    l.sort(key=lambda x: (not x[4] & 4096, x[5], -bin(x[4]).count("1"), x[0])); return l[:260]


def schreibe(ordner, D, teile):
    p = Path(ordner) / "berge"; p.mkdir(parents=True, exist_ok=True); (Path(ordner) / "berge.json").write_text(RE.js(D), encoding="utf-8")
    for i, t in teile.items(): (p / (i + ".json")).write_text(RE.js(t), encoding="utf-8")


def lauf(ordner, jetzt=None, zeit=85, netz=None, merken=True):
    jetzt = int(jetzt or time.time()); O, S = json.loads(FEST.read_text(encoding="utf-8")), lade(); netz = netz or AQ.Netz(S.setdefault("pausen", {}), jetzt, zeit); t0 = time.monotonic(); ende = t0 + zeit
    def sicher(f):
        try: f()
        except Exception: print("Berge: FEHLER beim Sammeln\n" + traceback.format_exc()[-900:])
    if zeit:
        sicher(lambda: unterkuenfte(S, O, netz, jetzt, t0 + zeit * .4))
        with ThreadPoolExecutor(4) as ex: list(ex.map(sicher, [lambda: touren(S, O, netz, jetzt, ende - 5), lambda: preise(S, O, netz, jetzt, ende - 8), lambda: haeuser(S, O, netz, jetzt), lambda: airbnbs(S, O, netz, jetzt, max(8, ende - time.monotonic() - 5))]))
    D, teile = werte_aus(S, O, jetzt); schreibe(ordner, D, teile)
    if merken: sichere(S)
    print("Berge: %d Gegenden, Touren in %d (%d), Unterkuenfte %d, davon mit Preis %d, Verzeichnis %d, Airbnbs %d" % (len(O["orte"]), sum(1 for q in D["orte"] if q["nt"]), sum(q["nt"] for q in D["orte"]), sum(q["nu"] for q in D["orte"]), sum(1 for t in teile.values() for u in t["u"] if u[11]), sum(q["nv"] for q in D["orte"]), sum(q["nb"] for q in D["orte"])))
    return D, teile, S


if __name__ == "__main__":
    t = time.time(); ziel = sys.argv[1] if len(sys.argv) > 1 else "public"
    try: lauf(ziel)
    except Exception:
        print("Berge: FEHLER\n" + traceback.format_exc()[-1500:])
        try: lauf(ziel, zeit=0, merken=False)
        except Exception: print("Berge: die Daten fehlen diesmal")
    print("Berge: fertig nach %.0f Sekunden" % (time.time() - t))
