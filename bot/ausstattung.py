"""NecroBull Ausstattung: Hat das Haus eine Sauna, einen Pool, einen Parkplatz, duerfen Hunde mit?
Dafuer gibt es keine offene Liste. Aber fast jedes Haus schreibt es auf seine eigene Website. Dieses Programm sucht zu jedem Hotel und Haus der Reise-Seite
die Adresse seiner Website und liest sie einmal: Startseite und hoechstens zwei Unterseiten ("Wellness", "Ausstattung", "Ferienwohnungen"). Gemerkt wird nur ja oder nein je Merkmal.
Laeuft bei GitHub gleichzeitig mit reisen.py und berge.py, je Lauf hoechstens anderthalb Minuten, der Rest kommt spaeter. Die beiden lesen das Ergebnis beim naechsten Lauf aus dem Zwischenspeicher.

Woher die Adressen kommen: Open Data Hub Suedtirol (amtliches Verzeichnis, CC0) und OpenStreetMap (ODbL).
Ruecksicht: Jede Website wird hoechstens alle vier Monate gelesen, nie mehrere Seiten gleichzeitig, robots.txt gilt, und im Namen des Programms steht, wer fragt.
Sagt eine Seite nein, bleibt es dabei. Buchungsportale liest das Programm nie."""
import gzip, html, ipaddress, json, os, re, sys, threading, time, traceback, urllib.error, urllib.parse, urllib.request, urllib.robotparser, zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ORT = Path(__file__).resolve().parent
sys.path.insert(0, str(ORT))
import aktien_quellen as AQ
import reisen as RE
import reisen_quellen as Q

CACHE = Path.home() / ".cache" / "necrobull" / "ausstattung.json.gz"
TAG, FASSUNG = 86400, 5                                               # FASSUNG hochzaehlen, wenn alle Websites neu gelesen werden sollen
ALT_SEITE, ALT_ADRESSEN, JE_LAUF, FAEDEN, GROSS = 120 * TAG, 60 * TAG, 150, 12, 700_000
VORRANG = "Südtirol"
NAME = "NecroBull"
KOPF = {"User-Agent": "NecroBull-Reisen/1.0 (+https://onxy-devin.github.io/necrobull/reisen.html)", "Accept": "text/html,application/xhtml+xml;q=0.9", "Accept-Language": "de,en;q=0.7,it;q=0.5", "Accept-Encoding": "gzip, deflate"}

# ================================================================ Merkmale. Die Nummer ist das Bit und dieselbe wie EX in reisen_kern.js
MERKMALE = {
    0: r"\bpools?\b|pool(?:bereich|landschaft|bar|haus)|(?:hallen|innen|außen|aussen|panorama|infinity|dach|outdoor|indoor)[ -]?pool|schwimmbad|hallenbad|schwimmbecken|schwimmteich|badeteich|\bpiscin[ae]\b|swimming[ -]?pool",
    1: r"klimaanlage|klimatisiert|air[ -]?condition|aria condizionata|climatizzat|climatis[ée]|aire acondicionado",
    2: r"\bw-?lan\b|\bwi-?fi\b",
    3: r"küchenzeile|kochnische|kochecke|wohnküche|einbauküche|(?:ausgestattete|komplette|eigene|moderne|voll eingerichtete) küche|kitchenette|(?:equipped|full|fitted|own) kitchen|angolo cottura|cucina (?:attrezzata|completa|abitabile|privata)|geschirrspüler|spülmaschine|lavastoviglie|dishwasher",
    4: r"waschmaschine|washing machine|lavatrice",
    5: r"parkpl[aä]tz|parkier|\bparking\b|parcheggi|tiefgarage|\bgarage|carport|autostellpl",
    7: r"balkon|terrasse|balcon[ey]|terrazz|\bloggi[ae]\b|\bterrace",
    8: r"(?:hunde?|haustiere?|vierbeiner|pets?|dogs?|animali|cani|cane)\b[^.!?]{0,40}(?:willkommen|erlaubt|gestattet|welcome|allowed|accepted|ammess|benvenut|accett)|(?:hunde|haustier|tier)freundlich|(?:pet|dog)[ -]friendly|urlaub mit (?:dem )?hund|hundehotel",
    9: r"whirl[ -]?pool|jacuzzi|hot[ -]?(?:tub|pot)|badefass|idromassaggio|sprudelbad|hydromassage",
    10: r"meerblick|blick aufs meer|sea[ -]?view|ocean view|vista mare|vista al mar|vue (?:sur la )?mer",
    12: r"saun[ae]",
    13: r"kamin(?:zimmer|ofen|feuer|stube)?\b|kachelofen|holzofen|schwedenofen|fireplace|caminetto|stufa a legna|cheminée|chimenea",
    14: r"wallbox|(?:lade(?:station|säule|möglichkeit)|charging)[^.!?]{0,45}(?:auto|fahrzeug|pkw|\bcars?\b|vehicle|tesla)|(?:e-?auto|elektro-?auto|elektro-?fahrzeug|e-?fahrzeug|e-?car|electric car|tesla|auto elettric)[^.!?]{0,45}(?:lad|lade|charg|station|ricaric|colonnin)",
}
MERKMALE = {k: re.compile(v) for k, v in MERKMALE.items()}
KUECHE_NUR = (3, 5, 6)                                               # "Küche" meint beim Hotel das Essen. Gezaehlt wird sie nur bei Ferienwohnung, Hof und Haus
# Saetze, in denen es um etwas anderes geht: das Bad im Dorf, die Therme im Nachbarort, "keine Sauna"
BAD = r"therme meran|terme (?:di )?merano|acquarena|aquarena|acquafun|aquafun|balneum|alpamare|alpinpool|cron ?\d|mar ?dolomit|aqua ?forum|aqua ?prad|sport ?well|aqua ?dome|cascade(?: acqua|[^.|]{0,20}(?:sand in|taufers|tures))|(?:landschaft|bad|sauna) cascade"          # Baeder und Thermen, die oft auf den Seiten der Haeuser stehen
FREMDES = re.compile(BAD + r"|öffentlich|erlebnisbad|freibad|gemeinde|dorfschwimm|im (?:dorf|ort|nachbarort|nachbardorf)\b|nachbar(?:ort|dorf|hotel|haus|betrieb)|partner(?:hotel|betrieb|haus)|comunale|public (?:pool|swimming|sauna)|in der nähe|in der umgebung|nearby|nelle vicinanze"
    r"|eintritt|ermäßigt|ingresso (?:ridotto|scontato|gratuito|libero)|nebenan|benachbart|(?:halben|reduzierten) preis|vergünstigt|sonderkondition|\blido (?:di|von|in|meran|schenna|lana|algund|kaltern|naturns|montiggl|bozen)")
WEIT = re.compile(r"nur wenige (?:minuten|kilometer|meter|schritte)|entfernt|\d ?km\b|(?:gehminuten|autominuten|fahrminuten)|minuten (?:zu fuß|mit dem auto|vom|von|zum|zur)|minutes? (?:away|walk|drive|from)|a pochi (?:minuti|passi|chilometri|km)|distante")
EIGEN = re.compile(r"unser|hauseigen|eigene|im haus|privat|benutzung|nutzung|benützung|wellness|\bspa\b|gäste|ausstattung|verfügt|bietet|our |use of|nostr|uso (?:gratuito|libero)|benessere")
BAD = re.compile(BAD)
THERME = re.compile(r"therme\b|\btherm(?:en|al\w*)\b|\bterme\b")                    # Beschreibt die Seite gerade die Therme im Ort, gehoeren Pool und Whirlpool dorthin
WOHL = re.compile(r"wellness|\bspa\b|benessere|\btherm(?:e|en|al\w*)\b|\bterme\b|dampfbad|hamm?am|infrarot|wohlfühl(?:bereich|oase)|relax(?:bereich|zone|oase|area)|ruheraum")
STARK = re.compile(r"unser|hauseigen|eigene|im haus|privat|our |nostr|in-house")          # Damit ist sicher das eigene Haus gemeint
UMFELD = re.compile(r"in (?:der|unserer|nächster|unmittelbarer|direkter) (?:\w+ )?umgebung|in der nähe|(?:freizeit|ausflugs)(?:angebot|möglichkeit|tipp|aktivität|einrichtung|anlage|ziel)\w*|sportmöglichkeit\w*|sehenswürdig|dintorni|vicinanze|surroundings|nearby|in the area|things to do")          # Ueberschrift, unter der aufgezaehlt wird, was es im Ort gibt
HAUS = re.compile(r"ausstattung|unser|im haus|wohnung|appart|zimmer|residence|inklusiv|wellness|\bspa\b|dotazion|amenit|facilit|servic|serviz|leistung")
FREIZEIT = re.compile(r"tennis|minigolf|kegel|reit(?:en|stall|hof|sport|schule)|eislauf|bowling|\bgolf|museum|museen|biblioth|\bkino\b|squash|rodel|langlauf|skilift|seilbahn|kletter|paragleit|apotheke|supermarkt|bushaltestelle|theater")
UNSICHER = 1 << 15                                                    # Die Seite spricht von Wellness, nennt aber keine Sauna: Dann wissen wir es nicht, statt "nein" zu sagen
KEIN = re.compile(r"(?:\bkeine?n?\b|\bohne\b|\bnicht\b|\bno\b|\bnot\b|\bwithout\b|\bsenza\b|\bnon\b|\bsin\b)[^.!?,;]{0,18}$|(?:wer braucht|chi ha bisogno|who needs)[^.!?;]{0,48}$")          # auch: "Wer braucht schon Whirlpool und Sauna, wenn der Bach vorbeirauscht?"
NICHT_TIER = re.compile(r"(?:keine|nicht|no |not |non |leider)[^.!?]{0,40}(?:hund|haustier|pets?|dogs?|animali|erlaubt|gestattet|allowed|ammess|möglich)|(?:hund|haustier|pets?|animali)[^.!?]{0,30}(?:nicht|not|non|leider)")


def text(h):
    """HTML zu Text in Kleinbuchstaben. Punkte bleiben, damit Saetze Saetze bleiben. Was in Bildern steht (alt), zaehlt mit."""
    h = re.sub(r"(?is)<(script|style|noscript|template|svg|iframe)\b.*?</\1\s*>|<!--.*?-->", " ", h); dazu = re.findall(r"(?is)<meta[^>]+name=[\"']?description[\"']?[^>]*content=\"([^\"]{0,600})\"", h) + re.findall(r"(?is)\salt=\"([^\"]{3,160})\"", h)
    t = re.sub(r"(?i)</?(?:p|div|li|h[1-6]|br|tr|td|section|article|ul|ol|a|button|span|header|footer|nav)\b[^>]*>", " | ", h); t = re.sub(r"(?s)<[^>]*>", " ", t)
    return re.sub(r"\s+", " ", re.sub(r"(?:\|\s*)+", "| ", html.unescape(t + " | " + " | ".join(dazu)))).lower()[:500_000]


MIT = re.compile(r"mit (?:\w+ und )?(?:pool|hallenbad|sauna|whirlpool|eigener|privater|finnischer)")          # "Ferienwohnungen mit Pool und Sauna"
ANLAGE = re.compile(r"(?:bad|bäder|therme|zentrum|welt|anlage|hotel) mit")
DRIN = re.compile(r"ausstattung|inklusiv|unser|im haus|wohnung|appart|zimmer|dotazion|amenit")


def anderswo(t, a, b, satz, art):
    """Ist hier das Bad im Ort gemeint? 0 = nein, das eigene Haus. 1 = ja. 2 = unklar: Dann sagt die Seite spaeter "nicht sicher" statt "nein"."""
    if FREMDES.search(satz): return 1
    if STARK.search(satz): return 0
    if re.search(r"therme\b|\bthermen\b|\bterme\b", satz) or BAD.search(re.split(r"[.!?]\s|\|", t[max(0, a - 260):a])[-1] + re.split(r"[.!?]\s|\|", t[a:b + 260])[0]): return 1          # der ganze Satz, auch wenn er lang ist
    if MIT.search(satz) and not ANLAGE.search(satz): return 0
    def davor(r, n, haus):                                             # Steht kurz davor das Bad im Ort, ohne dass danach wieder vom Haus die Rede ist?
        vor = t[max(0, a - n):a]; m = None
        for m in r.finditer(vor): pass
        return bool(m) and not haus.search(vor[m.end():])
    if davor(BAD, 420, DRIN) or BAD.search(t[b:b + 170]): return 2
    if EIGEN.search(satz): return 0
    if WEIT.search(satz) or art in KUECHE_NUR and len(set(FREIZEIT.findall(satz))) > 1: return 1
    return 2 if davor(THERME, 170, DRIN) or THERME.search(t[b:b + 90]) or len(satz) < 60 and davor(UMFELD, 200, HAUS) else 0


def merkmale(t, art=0, belege=None):
    """Bits aus dem Text einer Website. In belege landet zu jedem Merkmal die Stelle, an der es stand."""
    o = unklar = 0
    for bit, r in MERKMALE.items():
        if bit == 3 and art not in KUECHE_NUR: continue
        for m in r.finditer(t):
            a, b = m.span(); davor = t[max(0, a - 70):a]; satz = re.split(r"[.!?|]", davor)[-1] + t[a:b] + re.split(r"[.!?|]", t[b:b + 70])[0]
            if bit == 8:
                if NICHT_TIER.search(satz): continue
            elif KEIN.search(re.split(r"[.!?|]", davor)[-1]): continue
            weg = bit in (0, 9, 12) and anderswo(t, a, b, satz, art); belege is not None and belege.setdefault(-bit if weg else bit, (davor[-60:] + t[a:b + 60]).strip())
            if weg: unklar |= weg == 2 and bit == 12; continue
            o |= 1 << bit; break
    return o if o & 4096 or not unklar and not WOHL.search(t) else o | UNSICHER


# ================================================================ Eine Website lesen
PORTAL = re.compile(r"(?:^|\.)(?:booking|airbnb|tripadvisor|expedia|agoda|trivago|hrs|holidaycheck|facebook|instagram|google|youtube|twitter|tiktok|wikipedia|fewo-direkt|vrbo|homeaway|traum-ferienwohnungen|hostelworld|kayak)\.[a-z]{2,3}(?:\.[a-z]{2})?$|(?:^|\.)(?:hotels\.com|x\.com|t\.co|bit\.ly|goo\.gl|youtu\.be|linktr\.ee|wa\.me|suedtirol\.info|roterhahn\.it|gallorosso\.it)$")


SAMMEL = re.compile(r"(?:^|\.)(?:huetten\.com|huettenland\.com|huettenzauber\.ch|biohotels\.info|alpinrentals\.com|kaprunrentals\.com|agenziabelaval\.it|kross\.travel|bookingturbo\.com|muse\.holiday|apartment4\.holiday)$")          # Vermittler: Die Adresse stimmt und wird verlinkt, gelesen wird dort nichts, weil im Menue lauter fremde Haeuser stehen


def adresse(u):
    """Saubere Adresse oder ''. Keine Portale, keine Zahlenadressen, keine Zugangsdaten."""
    u = str(u or "").strip().split(";")[0].strip()
    if u and not re.match(r"(?i)https?://", u): u = "http://" + u.lstrip("/") if re.match(r"(?i)[\w-]+(\.[\w-]+)+", u) else ""
    try:
        t = urllib.parse.urlsplit(u); h = (t.hostname or "").lower()
        if t.scheme not in ("http", "https") or "." not in h or t.username or t.password or t.port not in (None, 80, 443) or not re.fullmatch(r"[a-z0-9.-]{4,120}", h.encode("idna").decode()): return ""
        try: ipaddress.ip_address(h); return ""
        except ValueError: pass
        if PORTAL.search(h) or h.endswith((".local", ".internal", ".localhost")): return ""
        return urllib.parse.urlunsplit((t.scheme, h.encode("idna").decode(), urllib.parse.quote(urllib.parse.unquote(t.path or "/"), safe="/%:@!$&'()*+,;=-._~"), t.query[:200], ""))[:300]
    except (ValueError, UnicodeError): return ""


class Umleitung(urllib.request.HTTPRedirectHandler):
    """Folgt Umleitungen nur zu ordentlichen Adressen. Landet ein Haus bei einem Portal, wird dort nichts gelesen."""
    max_redirections = 5
    def redirect_request(s, req, fp, code, msg, headers, neu):
        if not adresse(neu): raise urllib.error.HTTPError(req.full_url, 451, "Umleitung zu einer fremden Seite", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, neu)


OEFFNER = urllib.request.build_opener(Umleitung())


def hole(u, frist, gross=GROSS, nur_html=True):
    """(endgueltige Adresse, Text). Hoert nach GROSS Bytes auf zu lesen."""
    with OEFFNER.open(urllib.request.Request(u, headers=KOPF), timeout=max(2, min(9, frist - time.monotonic()))) as r:
        if nur_html and "html" not in (r.headers.get("Content-Type") or "text/html").lower(): raise ValueError("keine Webseite")
        roh, b = [], 0
        while b < gross:
            x = r.read(65536)
            if not x: break
            roh.append(x); b += len(x)
            if time.monotonic() > frist: raise TimeoutError("zu langsam")
        roh = b"".join(roh); art = (r.headers.get("Content-Encoding") or "").lower()
        if art in ("gzip", "deflate"): roh = zlib.decompressobj(47 if art == "gzip" or roh[:1] == b"x" else -15).decompress(roh, 6 * gross)
        z = re.search(r"charset=[\"']?([\w-]+)", r.headers.get("Content-Type") or "") or re.search(rb"charset=[\"']?([\w-]+)", roh[:3000]); z = z[1] if z else "utf-8"; z = z.decode() if isinstance(z, bytes) else z
        try: t = roh.decode(z, "replace")
        except LookupError: t = roh.decode("utf-8", "replace")
        return r.geturl(), t


def darf(u, frist):
    """robots.txt fragen. Gibt es keine, ist Lesen erlaubt. Antwortet der Server nicht richtig, lieber nicht."""
    t = urllib.parse.urlsplit(u); r = urllib.robotparser.RobotFileParser()
    try: _, x = hole("%s://%s/robots.txt" % (t.scheme, t.netloc), frist, 60_000, False)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403) or e.code >= 500: raise PermissionError("robots.txt %d" % e.code)
        return lambda a: True
    r.parse(x.splitlines() if "<html" not in x[:400].lower() else []); return lambda a: r.can_fetch(NAME, a)


class Fremd(ValueError): """Die Adresse gehoert nicht zu diesem Haus, sondern zum Tourismusverein, zu einer Agentur oder zu jemand anderem."""


AMT = re.compile(r"offizielle?r? (?:web|internet)?(?:site|seite|auftritt)[^|]{0,20}(?:urlaub|ferien|tourismus|region)|tourismus(?:verein|verband|büro|organisation|genossenschaft)|(?:ferien|urlaubs|tourismus)region|tourist(?:en)?[ -]?info|official (?:tourism|tourist|holiday)|sito ufficiale (?:del turismo|della regione|delle vacanze)|associazione turistica|azienda (?:di )?soggiorno|^(?:gemeinde|comune di) ")


def gehoert(name, u, h, t):
    """Der Name des Hauses muss auf der Seite oder in ihrer Adresse stehen, und es darf nicht die Seite der ganzen Ferienregion sein."""
    k = re.search(r"(?is)<title[^>]*>(.{0,300}?)</title>", h); k = re.sub(r"\s+", " ", html.unescape(k[1])).strip().lower() if k else ""
    if AMT.search(k): return False
    w = {x for x in namen(name)[0] if len(x) > 3}; d = re.sub(r"[^a-z0-9]+", "", Q.glatt(urllib.parse.unquote(re.sub(r"^https?://(?:www\.)?", "", u)))); g = Q.glatt(k + " " + t)
    return not w or any(x in d or re.search(r"(?<![a-z0-9])" + re.escape(x), g) for x in w)


WEITER = [re.compile(x) for x in (r"saun|wellness|\bspa\b|benessere", r"ausstatt|inklusiv|leistung|servic|services|serviz|amenit|facilit|annehmlich|dotazion", r"ferienwohnung|appart|apart|residence|chalet|wohnen|unterkunft|haus\b|zimmer|suite|camere|rooms|accommodation|alloggi")]
FREMD = re.compile(r"\.(?:pdf|jpe?g|png|gif|webp|zip|docx?|mp4)(?:$|\?)|/(?:wp-login|login|cart|warenkorb|impressum|privacy|datenschutz|agb|jobs|blog|news)\b|cuisine|mailto:|tel:|javascript:", re.I)


def unterseiten(u, h):
    """Bis zu zwei Seiten desselben Hauses, auf denen am ehesten steht, was dabei ist."""
    host = urllib.parse.urlsplit(u).hostname; kern = re.sub(r"^www\.", "", host or ""); a = []
    for ziel, inhalt in re.findall(r"(?is)<a\b[^>]*?href=[\"']([^\"'#]+)[^>]*>(.{0,300}?)</a>", h):
        try: v = urllib.parse.urljoin(u, html.unescape(ziel).strip()); t = urllib.parse.urlsplit(v)
        except ValueError: continue
        if re.sub(r"^www\.", "", t.hostname or "") != kern or FREMD.search(v) or v.split("?")[0].rstrip("/") == u.split("?")[0].rstrip("/"): continue
        w = (urllib.parse.unquote(t.path) + " " + re.sub(r"<[^>]+>", " ", html.unescape(inhalt))).lower(); g = next((i for i, r in enumerate(WEITER) if r.search(w)), None)
        if g is not None and v not in [x[2] for x in a]: a.append((g, 0 if re.search(r"/de\b|/de/|deutsch", v.lower()) else 1, v))
    a.sort(key=lambda q: q[:2]); o = []
    for g, _, v in a:
        if adresse(v) and all(g != y[0] for y in o): o.append((g, v))
        if len(o) == 2: break
    return [v for _, v in o]


def lies(u, art=0, sekunden=26, name=""):
    """{"b": Bits, "u": endgueltige Adresse, "n": gelesene Seiten, "x": Stelle, an der die Sauna steht} oder ein Fehler."""
    frist = time.monotonic() + sekunden * max(.2, AQ.ATEM or .2); ok = darf(u, frist)
    if not ok(u): raise PermissionError("robots.txt sagt nein")
    time.sleep(.4 * AQ.ATEM); ziel, h = hole(u, frist); t = text(h)
    if urllib.parse.urlsplit(ziel).hostname != urllib.parse.urlsplit(u).hostname: ok = darf(ziel, frist)
    if len(t) < 160 and len(h) < 4000: raise ValueError("leere Seite")                                            # Baustelle oder nur eine Weiterleitung per Programm
    if name and not gehoert(name, ziel, h, t): raise (Fremd if len(t) > 700 else ValueError)("gehoert nicht zu diesem Haus")          # steht fast nichts da, laesst sich das nicht sagen
    x = {}; b, n = merkmale(t, art, x), 1
    for v in unterseiten(ziel, h):
        if time.monotonic() > frist - 3 or not ok(v): continue
        time.sleep(.8 * AQ.ATEM)
        try: _, h2 = hole(v, frist); m = merkmale(text(h2), art, x); b |= m & ~4609 if BAD.search((re.search(r"(?is)<title[^>]*>(.{0,300}?)</title>", h2) or [""])[0].lower() + " " + v.lower()) else m; n += 1          # Unterseite ueber das Bad im Ort: Pool und Sauna dort zaehlen nicht
        except Exception: pass
    if b & 4096: b &= ~UNSICHER
    if n == 1 and len(t) < 700 and not b & ~UNSICHER: raise ValueError("kaum Text")                                        # Seite baut sich erst im Browser auf: Wir wissen nichts, statt "nein" zu sagen
    return {"b": b, "u": ziel, "n": n, "x": x.get(12, "") if b & 4096 else x.get(-12, "")}


# ================================================================ Adressen sammeln
ODH = "https://tourism.api.opendatahub.com/v1/Accommodation?language=de&source=lts&active=true&pagesize=1000&pagenumber=%d&latitude=%.4f&longitude=%.4f&radius=%d&fields=Shortname,Latitude,Longitude,AccoDetail.de.Website"
OSMART = '^(hotel|resort|guest_house|apartment|chalet|motel|hostel|alpine_hut)$'
JA = {"yes", "indoor", "outdoor", "heated", "free", "customers", "private", "wlan", "wifi", "allowed", "leashed"}


def aus_odh(J):
    o = []
    for x in J.get("Items") or []:
        try: u = adresse(x.get("AccoDetail.de.Website")); la, lo = float(x["Latitude"]), float(x["Longitude"]); n = re.sub(r"\s+", " ", str(x.get("Shortname") or "")).strip()[:80]
        except (KeyError, TypeError, ValueError): continue
        if u and n: o.append([round(la, 5), round(lo, 5), n, u, 0])
    return o


def aus_osm(J):
    """Website und was in der Karte selbst steht: sauna=yes und Aehnliches."""
    if not isinstance(J.get("elements"), list) or "rror" in str(J.get("remark") or ""): raise ValueError("Overpass: " + str(J.get("remark"))[:80])
    o = []
    for e in J["elements"]:
        t, c = e.get("tags") or {}, e.get("center") or e; n = str(t.get("name:de") or t.get("name") or t.get("name:en") or "").strip()[:80]; u = adresse(t.get("website") or t.get("contact:website") or t.get("url")); ja = lambda *k: any(str(t.get(x) or "").lower() in JA for x in k)
        if not n or "lat" not in c: continue
        b = 4096 * ja("sauna") | 1 * ja("swimming_pool") | 256 * ja("dog", "pets", "pets_allowed") | 4 * ja("internet_access") | 32 * ja("parking") | 512 * ja("hot_tub", "whirlpool")
        if u or b: o.append([round(c["lat"], 5), round(c["lon"], 5), n, u, b])
    return o


def adressen(S, O, H, netz, jetzt):
    """Je Lauf ein paar Gegenden: Suedtirol aus dem amtlichen Verzeichnis, alles andere aus OpenStreetMap."""
    A = S.setdefault("adr", {}); st = [o for o in O["orte"] if o.get("r") == VORRANG]; n = weg = 0
    for o in st:
        e = A.get(o["id"]) or {}
        if jetzt - e.get("t", 0) < ALT_ADRESSEN and e.get("l") or jetzt - e.get("v", 0) < 2 * 3600 or n >= 4 or weg >= 2: continue          # antwortet das Verzeichnis zweimal nicht, ist es beim naechsten Lauf wieder dran
        e["v"] = jetzt; A[o["id"]] = e; l = []
        try:
            for s in range(1, 5):
                J = json.loads(netz.hole("Open Data Hub Adressen", ODH % (s, *o["p"], round(o["km"] * 1100)), Q.KOPF, timeout=40)); l += aus_odh(J)
                if s >= int(J.get("TotalPages") or 1): break
            e.update(t=jetzt, l=l, q="odh"); n += 1; print("Ausstattung: Verzeichnis %s: %d Websites" % (o["id"], len(l)))
        except AQ.Pause: break
        except Exception as x: weg += 1; print("Ausstattung: Verzeichnis %s ging nicht (%s: %s)" % (o["id"], type(x).__name__, str(x)[:90]))
    a = []
    for i, o in enumerate(O["orte"]):
        e = A.get(o["id"]) or {}
        if o.get("r") == VORRANG or len(H.get(o["id"]) or []) < 1 or jetzt - e.get("t", 0) < ALT_ADRESSEN and e.get("t") or jetzt - e.get("v", 0) < 4 * 3600: continue
        a.append((bool(e.get("t")), e.get("n", 0), not o.get("berg"), not o.get("auto"), i, o))
    a.sort(key=lambda q: q[:5]); nr = S.get("osmnr", 0)
    def eins(q):
        k, (*_, o) = q; p = H[o["id"]]; la, lo = [h[6] for h in p], [h[7] for h in p]; box = "%.3f,%.3f,%.3f,%.3f" % (min(la) - .01, min(lo) - .015, max(la) + .01, max(lo) + .015)
        f = '[out:json][timeout:40][maxsize:60000000];(nwr[tourism~"%s"][~"^(website|contact:website|url)$"~"."](%s);nwr[tourism~"%s"][sauna](%s););out tags center 4000;' % (OSMART, box, OSMART, box)
        try: return o["id"], aus_osm(json.loads(netz.hole("Overpass Adressen %d" % ((nr + k) % 2), Q.OVERPASS[(nr + k) % 2] + "?data=" + urllib.parse.quote(f, safe=""), Q.KOPF, timeout=50)))
        except AQ.Pause: return o["id"], None
        except Exception as x: return o["id"], x
    with ThreadPoolExecutor(2) as ex: r = list(ex.map(eins, enumerate(a[:2])))
    if any(not isinstance(l, list) for _, l in r): S["osmnr"] = (nr + 1) % 2
    for i, l in r:
        e = A.setdefault(i, {}); e["v"] = jetzt
        if isinstance(l, list): A[i] = {"t": jetzt, "v": jetzt, "l": l, "q": "osm"}; print("Ausstattung: Karte %s: %d Adressen" % (i, len(l)))
        else: e["n"] = e.get("n", 0) + 1; l is not None and print("Ausstattung: Karte %s ging nicht (%s)" % (i, str(l)[:90]))


ART_WORT = {"hotel": "h", "berghotel": "h", "sporthotel": "h", "gasthof": "h", "gasthaus": "h", "pension": "p", "garni": "p", "bb": "p", "guesthouse": "p", "residence": "r", "residenz": "r", "residenza": "r", "apartment": "r", "apartments": "r", "appartement": "r", "appartements": "r", "appartamenti": "r", "aparthotel": "r", "ferienwohnung": "r", "ferienwohnungen": "r", "fewo": "r", "app": "r", "suites": "r", "villa": "v", "chalet": "v", "chalets": "v", "ferienhaus": "v", "landhaus": "v", "haus": "v", "hof": "o", "bauernhof": "o", "agriturismo": "o", "maso": "o", "farm": "o"}
FUELL = set("b und und im am in an der die das des dem den zum zur bei auf del della dei al alla lo il i s dolomites dolomiten dolomiti suedtirol sudtirol tirol tyrol south".split())


def namen(n):
    """(Eigenname, Art): "Residence Alpenblick" wird ({alpenblick}, {r})"""
    w = Q.worte(n); art = {ART_WORT[x] for x in re.sub(r"[^a-z0-9]+", " ", Q.glatt(n).replace("b&b", "bb")).split() if x in ART_WORT}; k = {x for x in w if x not in ART_WORT and x not in FUELL}; return k or w, art


def finde(la, lo, name, L):
    """Eintrag mit aehnlichem Namen ganz in der Naehe. Lieber keiner als der vom Nachbarn: Sonst haette ein Haus die Sauna des Hotels daneben."""
    (w, art), best, wert = namen(name), None, 0
    for q in L:
        if abs(q[0] - la) > .009 or abs(q[1] - lo) > .013: continue
        v, a2 = q[5]; g = len(w & v)
        if not g: continue
        d = Q.km(la, lo, q[0], q[1]) * 1000; s = g / min(len(w), len(v)) * (.55 + .45 * g / len(w | v)); anders = art and a2 and not art & a2          # "Villa Rose" und "Hotel Rose" sind nur dann dasselbe Haus, wenn sie am selben Fleck stehen
        if (d <= 120 if anders else d <= 900) and s >= .8 or d <= (60 if anders else 250) and s >= .66:
            if s - d / 9000 > wert: best, wert = q, s - d / 9000
    return best


def schluessel_v(x):
    """Haus aus dem amtlichen Verzeichnis: Name und Lage ergeben seine Nummer."""
    return "v%08x" % (zlib.crc32(("%s|%.3f|%.3f" % (x[0], x[5], x[6])).encode("utf-8")) & 0xffffffff)


def zuordnen(S, O, H, V):
    """Jedem Haus seine Website: S["z"] = {Nummer: [Adresse, Bits aus der Karte, Stand der Adressliste]}"""
    A, Z = S.setdefault("adr", {}), S.setdefault("z", {}); neu = 0
    for o in O["orte"]:
        e = A.get(o["id"]) or {}; t = e.get("t", 0)
        if not e.get("l"): continue
        offen = [(str(h[0]), h[6], h[7], h[2]) for h in H.get(o["id"]) or [] if (Z.get(str(h[0])) or [0, 0, 0])[2] != t] + [(schluessel_v(x), x[5], x[6], x[0]) for x in V.get(o["id"]) or [] if (Z.get(schluessel_v(x)) or [0, 0, 0])[2] != t]
        if not offen: continue
        L = [q + [namen(q[2])] for q in e["l"]]
        for k, la, lo, n in offen:
            q = finde(la, lo, n, L); alt = Z.get(k)
            if q or not alt or not alt[0]: Z[k] = [q[3] if q else "", q[4] if q else 0, t]; neu += bool(q)
            else: Z[k] = [alt[0], alt[1], t]
    return neu


# ================================================================ Lesen, was dran ist
def lesen(S, O, H, V, jetzt, ende):
    """Zuerst Suedtirol: erst Ferienwohnungen, Hoefe und Villen, dann Hotels. Danach die anderen Berge, danach der Rest der Welt nach Beliebtheit. Was mit alten Regeln gelesen wurde, zaehlt dabei wie neu."""
    Z, E = S.setdefault("z", {}), S.setdefault("e", {}); a, je = [], {}
    for k, z in Z.items():
        if z[0]: h = urllib.parse.urlsplit(z[0]).hostname; je[h] = je.get(h, 0) + 1
    for i, o in enumerate(O["orte"]):
        s = o.get("r") == VORRANG; l = [(str(h[0]), h[10], n, h[10] not in KUECHE_NUR, h[2]) for n, h in enumerate(H.get(o["id"]) or [])] + [(schluessel_v(x), 5 if x[1] else 6, n, False, x[0]) for n, x in enumerate(V.get(o["id"]) or [])]
        for k, art, n, hotel, name in l:
            z = Z.get(k); e = E.get(k)
            if not z or not z[0]: continue
            if je.get(urllib.parse.urlsplit(z[0]).hostname, 0) > 4 or SAMMEL.search(urllib.parse.urlsplit(z[0]).hostname): E.pop(k, None); continue                 # dieselbe Website bei vielen Haeusern: eine Agentur, dort stehen auch fremde Haeuser
            if e and e[3] == FASSUNG and e[4] == z[0]:
                if e[0] is not None and jetzt - e[1] < ALT_SEITE or e[0] is None and (e[2] >= 3 or jetzt - e[1] < 9 * TAG * e[2]): continue
            a.append(((bool(e) and e[3] == FASSUNG, not s, not o.get("berg"), hotel if s else 0, n, i), k, z[0], art, name))
    a.sort(); offen = len(a); da, liste = set(), []
    for q in a:
        h = urllib.parse.urlsplit(q[2]).hostname
        if h in da: continue
        da.add(h); liste.append(q)
        if len(liste) >= JE_LAUF: break
    z, schloss, proben = [0, 0, 0], threading.Lock(), []
    def eine(q):
        if time.monotonic() > ende - 4: return
        _, k, u, art, name = q
        try: r = lies(u, art, min(26, ende - time.monotonic()), name); e = [r["b"], jetzt, 0, FASSUNG, u]; r.get("x") and proben.append((not r["b"] & 4096, name, r["x"]))
        except Fremd: e = [None, jetzt, 9, FASSUNG, u, 1]                                                       # falsche Adresse im Verzeichnis: nicht noch einmal versuchen und nicht verlinken
        except Exception: alt = E.get(k); e = [None, jetzt, (alt[2] if alt and alt[4] == u else 0) + 1, FASSUNG, u]
        with schloss:
            E[k] = e; z[0] += 1; z[1] += e[0] is None; z[2] += bool(e[0] and e[0] & 4096)
    with ThreadPoolExecutor(FAEDEN) as ex: list(ex.map(eine, liste))
    for weg, n, x in sorted(proben)[:110]: print("Ausstattung: %s %s: %s" % ("Sauna nicht gezählt bei" if weg else "Sauna bei", n[:44], re.sub(r"[^ -~äöüßàèéìòù€·–|]+", " ", x)[:130]))          # zum Nachpruefen im Protokoll
    print("Ausstattung: %d Websites gelesen (%d mit Sauna, %d gingen nicht), %d warten noch" % (z[0], z[2], z[1], max(0, offen - z[0])))


# ================================================================ Speicher und Ergebnis
def lade():
    try: return json.loads(gzip.decompress(CACHE.read_bytes()))
    except Exception: return {}


def sichere(S):
    try: CACHE.parent.mkdir(parents=True, exist_ok=True); n = CACHE.with_name(CACHE.name + ".neu"); n.write_bytes(gzip.compress(RE.js(S).encode("utf-8"), 5)); os.replace(n, CACHE)
    except Exception as e: print("Ausstattung: Zwischenspeicher nicht geschrieben (%s)" % e)


# Von Hand nachgesehen und falsch gelesen: Name der Website: (was weg muss, was dazu kommt)
KORREKTUR = {"www.heiserhof-ratschings.com": (4096 | 512, 0)}


class Fertig:
    """Was reisen.py und berge.py daraus lesen: hat("123") = (Bits oder None, Website ohne https:// oder "")"""
    def __init__(s, S=None): S = lade() if S is None else S; s.z, s.e = S.get("z") or {}, S.get("e") or {}
    def hat(s, k):
        k = str(k); z, e = s.z.get(k) or ["", 0, 0], s.e.get(k); b = e[0] if e and e[0] is not None else None
        if z[1]: b = (b or 0) | z[1] if b is not None or z[1] & 4096 else z[1]          # was in der Karte steht, zaehlt auch ohne gelesene Website
        kw, kd = KORREKTUR.get(urllib.parse.urlsplit(z[0] or "").hostname or "", (0, 0)); b = b & ~kw | kd if b is not None else b
        u = "" if e and len(e) > 5 and e[5] and e[4] == z[0] else re.sub(r"^https?://", "", z[0] or ""); return b, (u.rstrip("/") if len(u) <= 120 and not re.search(r"[\s\"'<>\\]", u) else "")


def lauf(jetzt=None, zeit=95, netz=None, merken=True):
    t0 = time.monotonic(); ende = t0 + zeit; jetzt = int(jetzt or time.time()); S = lade(); O = RE.lade_orte(); R = RE.lade_stand(); R["_berge"] = RE.bergliste(); H = RE.hotels(R, O); netz = netz or AQ.Netz(S.setdefault("pausen", {}), jetzt, zeit)
    try:
        import berge as BE
        V = {i: (e.get("l") or []) for i, e in (BE.lade().get("v") or {}).items()}
    except Exception as e: print("Ausstattung: Verzeichnis fehlt (%s)" % e); V = {}
    def sicher(f):
        try: f()
        except Exception: print("Ausstattung: FEHLER\n" + traceback.format_exc()[-900:])
    sicher(lambda: zuordnen(S, O, H, V)); f = threading.Thread(target=lambda: sicher(lambda: adressen(S, O, H, netz, jetzt)))      # Adressen fuer spaeter holen, waehrend schon gelesen wird
    if not S.get("z"): f.start(); f.join(); sicher(lambda: zuordnen(S, O, H, V)); sicher(lambda: lesen(S, O, H, V, jetzt, ende))
    else: f.start(); sicher(lambda: lesen(S, O, H, V, jetzt, ende)); f.join(max(1, ende + 8 - time.monotonic()))
    da = {str(h[0]) for l in H.values() for h in l} | {schluessel_v(x) for l in V.values() for x in l}
    if len(da) > 1000:                                                # Haeuser, die es nicht mehr gibt, vergessen. Aber nie, wenn die Listen gerade fehlen
        for T in (S.get("z", {}), S.get("e", {})):
            for k in [k for k in T if k not in da]: del T[k]
    if merken: sichere(S)
    F = Fertig(S); b = [F.hat(k) for k in S.get("z", {})]; print("Ausstattung: %d Häuser mit Website, %d gelesen, davon %d mit Sauna und %d mit Pool" % (sum(1 for x in b if x[1]), sum(1 for x in b if x[0] is not None), sum(1 for x in b if (x[0] or 0) & 4096), sum(1 for x in b if (x[0] or 0) & 1)))
    return S


if __name__ == "__main__":
    t = time.time()
    try: lauf()
    except Exception: print("Ausstattung: FEHLER\n" + traceback.format_exc()[-1500:])
    print("Ausstattung: fertig nach %.0f Sekunden" % (time.time() - t)); sys.stdout.flush(); os._exit(0)          # eine haengende Website soll den Lauf nicht aufhalten
