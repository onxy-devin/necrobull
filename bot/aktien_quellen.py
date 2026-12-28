"""Alle Quellen der Aktien-Zentrale: holt Kurse, Firmenzahlen, Pflichtmeldungen, Meldungen und die Liste von Trade Republic.

Hier wird nur geholt und aufgeraeumt, gerechnet wird in aktien.py und aktien_tiefe.py. Jede Quelle steht fuer sich: Faellt eine aus, geht es ohne sie weiter.
Alle Quellen sind oeffentlich und brauchen keinen Schluessel. Die US-Boersenaufsicht SEC verlangt, dass man sagt, wer fragt. Die Mail-Adresse dafuer kommt
aus dem GitHub-Geheimnis SEC_KONTAKT, geht nur an die SEC und wird nirgends ausgegeben."""
import email.utils, gzip, html, io, json, os, re, threading, time, urllib.error, urllib.parse, urllib.request, zlib
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

NY, BERLIN = ZoneInfo("America/New_York"), ZoneInfo("Europe/Berlin")
UA = {"User-Agent": "Mozilla/5.0 (compatible; necrobull-dashboard)", "Accept": "*/*"}
UA_WIKI = {"User-Agent": "NecroBull/1.0 (https://github.com/onxy-devin/necrobull)", "Accept-Encoding": "gzip"}
TAG, ATEM = 86400, 1.0                                # ATEM: Pausen zwischen den Abrufen (im Test 0)


def ua_sec():
    """So will es die SEC: Name und Mail-Adresse dessen, der fragt, dazu gepackte Antworten. Ohne Geheimnis steht hier nur der GitHub-Name."""
    k = os.environ.get("SEC_KONTAKT", "").strip()
    return {"User-Agent": "NecroBull %s" % (k if re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", k) else "onxy-devin@users.noreply.github.com"), "Accept-Encoding": "gzip, deflate"}


# ================================================================ Holen
class Pause(Exception): pass


class Netz:
    """Holt Adressen, zaehlt mit und macht Pause, sobald eine Seite "zu viel" sagt."""
    @staticmethod
    def grund(wer, e):
        """Was die Seite zur Absage schreibt, kurz ins Protokoll. So sieht man, ob es an der Angabe, am Tempo oder an der Adresse liegt."""
        try: b = e.read(6000); b = gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b; tx = re.sub(r"\s+", " ", re.sub(r"<(script|style).*?</\1>|<[^>]+>", " ", b.decode("utf-8", "replace"), flags=re.S)).strip()
        except Exception: tx = ""
        print("Aktien: %s sagt %s: %s" % (wer, e.code, re.sub(r"\S+@\S+", "…", tx)[:260] or "ohne Begründung"))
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



# ================================================================ Yahoo: Kurse, Firmenzahlen, Suche nach der ISIN, Meldungen
YAHOO = "https://query1.finance.yahoo.com"
def _q(s): return urllib.request.quote(s, safe="")


def hole_kurs(netz, sym):
    """Zwei Jahre Tageskurse, bereinigt um Aktiensplits, dazu die Dividenden."""
    r = json.loads(netz.hole("Yahoo", YAHOO + "/v8/finance/chart/%s?range=2y&interval=1d&events=div%%7Csplit%%7Cearn" % _q(sym)))["chart"]["result"][0]
    m, q = r["meta"], r["indicators"]["quote"][0]; cur = m.get("currency") or "USD"; teil = 1.0
    if cur in ("GBp", "GBX", "ZAc", "ILA"): cur, teil = {"ZAc": "ZAR", "ILA": "ILS"}.get(cur, "GBP"), 100.0       # London, Johannesburg und Tel Aviv nennen Kurse in Hundertsteln
    off = m.get("gmtoffset") or 0; d, c, u = [], [], []
    for t, x, v in zip(r.get("timestamp") or [], q.get("close") or [], q.get("volume") or [0] * len(q.get("close") or [])):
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
    um = sorted(u[-21:-1] or [0]); lang = sorted(u[-61:-1] or [0]); mitte = lang[len(lang) // 2]
    dv = sorted([int((int(e.get("date") or 0) + off) // TAG), float("%.4g" % (e["amount"] / teil))] for e in ((r.get("events") or {}).get("dividends") or {}).values() if e.get("amount"))
    if teil > 1 and dv and 0 < sum(b for a, b in dv if a > d[-1] - 372) / c[-1] < 0.0015: dv = [[a, round(100 * b, 4)] for a, b in dv]          # Dividende in Pfund, Kurs in Pence: Yahoo mischt das
    zt = sorted((int(e["date"]) for e in ((r.get("events") or {}).get("earnings") or {}).values() if isinstance(e, dict) and e.get("date")), reverse=True)          # Tage der Quartalszahlen, falls Yahoo sie mitschickt
    return {"kt": int(t or d[-1] * TAG + 72000), "cur": cur, "zt": zt[:9], "um": um[len(um) // 2], "uv": round(sum(u[-6:-1]) / 5 / mitte, 2) if mitte > 0 and len(u) > 30 else None, "dv": dv[-26:], "d": d, "c": [float("%.6g" % x) for x in c]}


FELDER = {"u": "TotalRevenue", "g": "NetIncome", "f": "FreeCashFlow", "s": "TotalDebt", "e": "StockholdersEquity", "c": "CashCashEquivalentsAndShortTermInvestments", "n": "OrdinarySharesNumber"}
# Seit Dezember 2026 liefert Yahoo TotalRevenue leer. Der Umsatz steht jetzt unter einem Code (3M = Quartal, 12M = Jahr), notfalls unter OperatingRevenue.
# Boersenwert und Bewertung (KGV und so weiter) gibt es dort auch nicht mehr, die rechnen wir selbst (aktien_tiefe.zahlen).
REIHEN = {**{k: ("quarterly" + v,) for k, v in FELDER.items()}, **{"j" + k: ("annual" + FELDER[k],) for k in "ugfn"}, "u": ("quarterlyTotalRevenue", "EQ2CG_3M", "quarterlyOperatingRevenue"), "ju": ("annualTotalRevenue", "EQ2CG_12M", "annualOperatingRevenue")}
FASSUNG = 2                                           # hochzaehlen, wenn sich die Felder aendern, dann werden alle Firmenzahlen neu geholt


def hole_zahlen(netz, sym, jetzt):
    """Umsatz, Gewinn, freies Geld, Schulden, eigenes Geld und Aktienzahl der letzten Quartale und Jahre. Gibt es fuer fast alle Laender."""
    arten = [a for L in REIHEN.values() for a in L]
    r = json.loads(netz.hole("Yahoo Firmenzahlen", YAHOO + "/ws/fundamentals-timeseries/v1/finance/timeseries/%s?symbol=%s&type=%s&period1=%d&period2=%d" % (_q(sym), _q(sym), ",".join(arten), jetzt - 5 * 366 * TAG, jetzt + TAG))); roh = {}
    for x in (r.get("timeseries") or {}).get("result") or []:
        for art, L in x.items():
            if art not in arten or not isinstance(L, list): continue
            w = {}
            for p in L:
                v = ((p or {}).get("reportedValue") or (p or {}).get("restatedValue") or {}).get("raw")          # die neuen Codes heissen restatedValue
                if p and p.get("asOfDate") and isinstance(v, (int, float)): w[p["asOfDate"]] = (v, p.get("currencyCode"))
            if w: roh[art] = sorted((d,) + v for d, v in w.items())
    aus = {"ts": int(jetzt), "v": FASSUNG}
    for k, L in REIHEN.items():
        da = [roh[a] for a in L if a in roh]
        if not da: continue
        neu = max(w[-1][0] for w in da); w = next(w for w in da if w[-1][0] == neu)          # der erste Name, der bis zum neuesten Zeitraum reicht
        aus[k] = [[a, float("%.5g" % b)] for a, b, _ in w[-(4 if k[0] == "j" else 6):]]
        if w[-1][2] and k[-1] != "n": aus["w"] = w[-1][2]
    return aus


ORDNUNG = {"NMS": 0, "NYQ": 0, "NGM": 0, "NCM": 0, "ASE": 0, "GER": 1, "PAR": 1, "AMS": 1, "BRU": 1, "MIL": 1, "MCE": 1, "LIS": 1, "LSE": 1, "EBS": 1, "VIE": 1, "STO": 1, "OSL": 1, "CPH": 1, "HEL": 1, "WSE": 1, "ATH": 1, "JPX": 1, "HKG": 1, "ASX": 1, "TOR": 1, "VAN": 2, "CNQ": 2,
           "TLO": 3, "FRA": 4, "STU": 5, "MUN": 6, "BER": 6, "DUS": 6, "HAM": 6, "HAN": 6, "PNK": 7, "IOB": 7}


def hole_kuerzel(netz, isin):
    """Welches Kuerzel hat diese ISIN bei Yahoo? {sym, name, boerse, sektor, industrie} oder {} (Fonds und Unbekanntes)."""
    r = json.loads(netz.hole("Yahoo Suche", YAHOO + "/v1/finance/search?q=%s&quotesCount=8&newsCount=0&listsCount=0" % _q(isin))); L = [x for x in r.get("quotes") or [] if x.get("symbol") and x.get("quoteType") == "EQUITY"]
    if not L: return {}
    x = min(L, key=lambda q: (ORDNUNG.get(q.get("exchange"), 8), len(q["symbol"])))
    return {"sym": x["symbol"], "name": x.get("longname") or x.get("shortname") or "", "boerse": x.get("exchange") or "", "sektor": x.get("sector") or "", "industrie": x.get("industry") or ""}


ALLERWELT = set("first american national united general global international new core royal bank china japan deutsche western southern northern eastern central pacific atlantic energy capital financial health medical digital advanced applied best great standard universal premier consolidated strategy target block gap visa match unity snap ball crown compass progressive travelers".split())


def passt(titel, name, sym):
    """Geht es in der Ueberschrift um diese Firma? Es reicht ihr Kuerzel oder ihr Name. Yahoo haengt sonst auch Sammelartikel ueber zehn andere Firmen an."""
    k = sym.split(".")[0]; wort = re.escape(k)
    if re.search(r"[(:]\s?%s\)" % wort, titel): return True
    if len(k) >= 2 and not k.isdigit() and k not in ("AI", "IT", "US", "UK", "EU", "CEO", "IPO", "ETF", "EPS", "GDP", "FDA", "SEC", "TV", "EV", "DAX") and re.search(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % wort, titel): return True
    n, w = _worte(name), " ".join(_worte(titel))
    if not n: return False
    if len(n[0]) >= 4 and n[0] not in ALLERWELT or len(n) == 1 and len(n[0]) >= 3: return bool(re.search(r"(^| )%s( |$|s )" % re.escape(n[0]), w + " "))
    return len(n) > 1 and " ".join(n[:2]) in w


NEBENSACHE = re.compile(r"\b(live (bei|auf|im)|MagentaSport|MagentaTV|(?-i:DEL)|DFB|UEFA|FIFA|NBA|NFL|Bundesliga|2\. Liga|Champions League|Europa League|Länderspiel|Spieltag|Eishockey|Handball|Fußball\w*|Basketball|Torschütze\w*|Olympia\w*|Weltcup|Gewinnspiel\w*|Verlosung|Rezept(e|idee)?|Quoten(sieg|rekord)|TV-Tipp|Doku-Serie|Staffelfinale)\b", re.I)


def nebensache(titel):
    """Sport und Fernsehen: Presse-Verteiler haengen das an die Aktie des Senders (zum Beispiel Telekom, ProSieben, RTL). Mit dem Kurs hat es nichts zu tun."""
    return bool(NEBENSACHE.search(titel)) and not re.search(r"\b(Aktie|Umsatz|Gewinn|Prognose|Quartal|Rechte|Milliarden|Millionen|Analyst\w*|Kursziel)\b", titel)


def hole_meldungen(netz, sym, name=""):
    """Ueberschriften zu einer Aktie bei Yahoo Finance: [[Zeit, Titel, Adresse, Quelle]]. Nur Ueberschrift, Quelle und Link, der Text bleibt dort."""
    r = json.loads(netz.hole("Yahoo Meldungen", YAHOO + "/v1/finance/search?q=%s&quotesCount=1&newsCount=10&listsCount=0" % _q(sym))); aus = []
    for x in r.get("news") or []:
        t, ti, li = x.get("providerPublishTime"), re.sub(r"\s+", " ", str(x.get("title") or "")).strip(), str(x.get("link") or ""); zu = x.get("relatedTickers") or []
        if t and ti and li.startswith("https://") and (passt(ti, name, sym) or sym in zu and len(zu) <= 2) and not MUELL.search(ti): aus.append([int(t), ti[:170], li, str(x.get("publisher") or "Yahoo Finance")[:40]])
    return aus


# Branchen von Yahoo in unsere Namen uebersetzt (nur Buchstaben, klein geschrieben)
_YB = """advertisingagencies:Medien|aerospacedefense:Luftfahrt und Rüstung|agriculturalinputs:Chemie|airlines:Fluglinien|airportsairservices:Häfen, Straßen, Flughäfen|aluminum:Bergbau und Metalle|apparelmanufacturing:Mode und Luxus|apparelretail:Fachhandel|assetmanagement:Börsen und Vermögensverwalter|automanufacturers:Autobauer|autoparts:Autozulieferer|autotruckdealerships:Fachhandel|banksdiversified:Banken|banksregional:Banken|beveragesbrewers:Getränke|beveragesnonalcoholic:Getränke|beverageswineriesdistilleries:Getränke|biotechnology:Biotechnik|broadcasting:Medien|buildingmaterials:Baustoffe|buildingproductsequipment:Bauprodukte|businessequipmentsupplies:Dienste für Firmen|capitalmarkets:Börsen und Vermögensverwalter|chemicals:Chemie|cokingcoal:Bergbau und Metalle|communicationequipment:Netzwerktechnik|computerhardware:Computer und Speicher|confectioners:Lebensmittel|conglomerates:Mischkonzerne|consultingservices:Beratung und Personal|consumerelectronics:Haushaltsgeräte und Hausbau|copper:Bergbau und Metalle|creditservices:Kredite und Karten|departmentstores:Kaufhäuser und Onlinehandel|diagnosticsresearch:Labortechnik|discountstores:Supermärkte und Drogerien|drugmanufacturersgeneral:Pharma|drugmanufacturersspecialtygeneric:Pharma|educationtrainingservices:Dienste für Verbraucher|electricalequipmentparts:Elektrotechnik|electroniccomponents:Elektronik-Bauteile|electronicgamingmultimedia:Unterhaltung|electronicscomputerdistribution:Elektronik-Bauteile|engineeringconstruction:Bau und Anlagen|entertainment:Unterhaltung|farmheavyconstructionmachinery:Maschinenbau|farmproducts:Lebensmittel|financialconglomerates:Mischkonzerne|financialdatastockexchanges:Börsen und Vermögensverwalter|fooddistribution:Großhandel|footwearaccessories:Mode und Luxus|furnishingsfixturesappliances:Haushaltsgeräte und Hausbau|gambling:Hotels, Reisen, Restaurants|gold:Bergbau und Metalle|grocerystores:Supermärkte und Drogerien|healthcareplans:Kliniken und Krankenkassen|healthinformationservices:Gesundheits-Software|homeimprovementretail:Fachhandel|householdpersonalproducts:Haushaltswaren|industrialdistribution:Industriehandel und Verleih|informationtechnologyservices:IT-Dienste|infrastructureoperations:Häfen, Straßen, Flughäfen|insurancebrokers:Versicherungen|insurancediversified:Versicherungen|insurancelife:Versicherungen|insurancepropertycasualty:Versicherungen|insurancereinsurance:Versicherungen|insurancespecialty:Versicherungen|integratedfreightlogistics:Logistik|internetcontentinformation:Internet|internetretail:Kaufhäuser und Onlinehandel|leisure:Freizeitartikel|lodging:Hotels, Reisen, Restaurants|lumberwoodproduction:Papier und Holz|luxurygoods:Mode und Luxus|marineshipping:Schifffahrt|medicalcarefacilities:Kliniken und Krankenkassen|medicaldevices:Medizintechnik|medicaldistribution:Kliniken und Krankenkassen|medicalinstrumentssupplies:Medizintechnik|metalfabrication:Maschinenbau|mortgagefinance:Baukredite|oilgasdrilling:Technik für Ölfelder|oilgasep:Öl und Gas|oilgasequipmentservices:Technik für Ölfelder|oilgasintegrated:Öl und Gas|oilgasmidstream:Öl und Gas|oilgasrefiningmarketing:Öl und Gas|otherindustrialmetalsmining:Bergbau und Metalle|otherpreciousmetalsmining:Bergbau und Metalle|packagedfoods:Lebensmittel|packagingcontainers:Verpackungen|paperpaperproducts:Papier und Holz|personalservices:Dienste für Verbraucher|pharmaceuticalretailers:Supermärkte und Drogerien|pollutiontreatmentcontrols:Dienste für Firmen|publishing:Medien|railroads:Bahn und Lastwagen|realestatedevelopment:Immobilienfirmen|realestatediversified:Immobilienfirmen|realestateservices:Immobilienfirmen|recreationalvehicles:Freizeitartikel|reitdiversified:Immobilien (gemischt)|reithealthcarefacilities:Immobilien (Pflege)|reithotelmotel:Immobilien (Hotels)|reitindustrial:Immobilien (Lagerhallen)|reitmortgage:Immobilienkredite|reitoffice:Immobilien (Büros)|reitresidential:Immobilien (Wohnungen)|reitretail:Immobilien (Läden)|reitspecialty:Immobilien (Rechenzentren, Lager)|rentalleasingservices:Industriehandel und Verleih|residentialconstruction:Haushaltsgeräte und Hausbau|resortscasinos:Hotels, Reisen, Restaurants|restaurants:Hotels, Reisen, Restaurants|scientifictechnicalinstruments:Elektronik-Bauteile|securityprotectionservices:Dienste für Firmen|semiconductorequipmentmaterials:Chips|semiconductors:Chips|shellcompanies:Sonstige|silver:Bergbau und Metalle|softwareapplication:Software|softwareinfrastructure:Software|solar:Elektrotechnik|specialtybusinessservices:Dienste für Firmen|specialtychemicals:Chemie|specialtyindustrialmachinery:Maschinenbau|specialtyretail:Fachhandel|staffingemploymentservices:Beratung und Personal|steel:Bergbau und Metalle|telecomservices:Telekom|textilemanufacturing:Mode und Luxus|thermalcoal:Öl und Gas|tobacco:Tabak|toolsaccessories:Maschinenbau|travelservices:Hotels, Reisen, Restaurants|trucking:Bahn und Lastwagen|uranium:Öl und Gas|utilitiesdiversified:Strom, Gas, Wasser|utilitiesindependentpowerproducers:Stromerzeuger|utilitiesregulatedelectric:Stromversorger|utilitiesregulatedgas:Gasversorger|utilitiesregulatedwater:Wasserversorger|utilitiesrenewable:Stromerzeuger|wastemanagement:Dienste für Firmen"""
YBRANCHE = dict(x.split(":") for x in _YB.split("|"))
YSEKTOR = {"Technology": "Technik", "Financial Services": "Finanzen", "Healthcare": "Gesundheit", "Consumer Cyclical": "Konsum", "Consumer Defensive": "Alltagsbedarf", "Industrials": "Industrie", "Communication Services": "Medien und Telekom", "Energy": "Energie", "Basic Materials": "Rohstoffe", "Real Estate": "Immobilien", "Utilities": "Versorger"}
def branche_von(s): return YBRANCHE.get(re.sub(r"[^a-z]", "", s.lower().replace("reit", "reit")), "Sonstige")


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
    weg = set("inc corp corporation co company ltd limited plc sa nv ag se the holdings holding group class cl reit adr ads pbc".split())
    n = lambda s: " ".join(w for w in re.sub(r"[^a-z0-9]+", " ", re.sub(r"\(.*?\)", " ", s.lower())).split() if w not in weg); nach = {}
    for i, x in liste.items(): nach.setdefault(n(x), []).append(i)
    out = {}; pruefen = [f for f in firmen if f.isin or not f.fremd]                                              # Kryptowaehrungen haben keine ISIN, die bleiben wie sie sind
    for f in pruefen:
        isin, da = f.isin, f.isin in liste
        if not da and f.reg == 0 and not f.neben:
            k = [i for i in nach.get(n(f.name), []) if i[:2] == (isin[:2] or "US")]
            if len(k) == 1: isin, da = k[0], True
        if not isin and f.tr and not da: continue                         # ISIN noch unbekannt (frisch an der Boerse), wir wissen aber, dass es sie dort gibt
        if isin != f.isin or da != f.tr: out[f.sym] = [isin, int(da)]
    vorher, weg_ = sum(1 for f in pruefen if f.tr), sum(1 for f in pruefen if f.tr and out.get(f.sym, [0, 1])[1] == 0)
    if weg_ > 0.4 * vorher: raise ValueError("%d von %d Aktien waeren ploetzlich weg, das kann nicht stimmen" % (weg_, vorher))
    return out


FONDS = re.compile(r"\((Acc|Dist|Inc|Cap|Thes)[^)]*\)|\b(ETF|UCITS|ETC|ETN|ETP|MSCI|S&P|STOXX|Bond|Bonds|Treasury|Nasdaq|FTSE|iBoxx|Swap|Leveraged|Bloomberg|Hedged|Short|Ultrashort|Aggregate|Covered|Overnight)\b|\b(USD|EUR|GBP|CHF|JPY)\b", re.I)


def tr_kandidaten(firmen, liste, abgleich):
    """Alles aus der offiziellen Liste, was noch nicht auf der Seite steht und nach Aktie aussieht: {ISIN: Name}. Fonds, Anleihen und Rohstoffe bleiben draussen."""
    da = {f.isin for f in firmen} | {v[0] for v in abgleich.values()}
    return {i: n for i, n in liste.items() if i not in da and i[:2] not in ("XS", "XF") and not FONDS.search(n)}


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
    r = json.loads(netz.hole("SEC", "https://data.sec.gov/submissions/CIK%010d.json" % cik, ua_sec()))["filings"]["recent"]; z, m = [], []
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
    d = json.loads(netz.hole("SEC", "https://data.sec.gov/api/xbrl/frames/us-gaap/%s/USD/%s.json" % (tag, wann), ua_sec(), 30))["data"]
    return {str(x["cik"]): [x["end"], x["val"]] for x in d if x["cik"] in ciks}


def aus_rahmen(R, tag, q, cik):
    """Wert eines Quartals, notfalls Jahr minus die ersten drei Quartale."""
    g = lambda w: ((R.get(tag + "|" + w) or {}).get("d") or {}).get(cik); x = g(qname(q))
    if x or q % 4 != 3: return x
    t = [g("CY%d" % (q // 4))] + [g("CY%dQ%d" % (q // 4, i)) for i in (1, 2, 3)]
    return [t[0][0], t[0][1] - sum(y[1] for y in t[1:])] if all(t) else None


def firmenzahlen(R, cik, jetzt, finanz=False):
    """Umsatz und Gewinn im letzten gemeldeten Quartal und im selben Quartal ein Jahr davor (in Dollar).
    finanz: Bei Banken und Versicherungen meint der erste Posten nur die Gebuehren, dort zaehlen nur die Posten fuer den ganzen Umsatz."""
    c, q0, out = str(cik), quartal(jetzt - 35 * TAG) - 1, {}
    for name, tags in (("u", UMSATZ[1:] if finanz else UMSATZ), ("g", GEWINN)):
        for q in (q0, q0 - 1):
            b = [(x, aus_rahmen(R, t, q - 4, c)) for t in tags for x in [aus_rahmen(R, t, q, c)] if x]
            if b: x, v = max(b, key=lambda y: abs(y[0][1])); out[name] = [x[0], x[1], v[1] if v else None]; break
    if "u" in out and "g" in out and out["g"][1] > 0.9 * out["u"][1]: del out["u"]          # Gewinn fast so gross wie der Umsatz: das war nur ein Teil des Umsatzes
    return out


def pflicht(m):
    """Pflichtmeldungen fuer die Seite. Kam ein verspaeteter Bericht inzwischen, ist das keine schlechte Nachricht mehr."""
    aus = []
    for x in m or []:
        da = "kommt zu spät" in x[1] and next((y for y in m if y[0] > x[0] and y[1] in ("Quartalsbericht", "Jahresbericht")), None)
        aus.append([x[0], x[1].replace("kommt zu spät", "kam zu spät, ist aber inzwischen da"), 0, x[3]] if da else x)
    return aus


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
MUELL = re.compile(r"Net Asset Value|Stimmrecht|Voting Right|Directors'? Dealing|\bNAV\b|Optionsschein|Zertifikat|Hebel|Knock|DGAP-DD|EQS-DD|Total Voting|Holding\(s\) in|^(New )?(Strong|Best) (Buy|Momentum|Value|Growth|Income) Stocks|Transaction in Own|Form 8\.|Gewinnen Sie|Webinar", re.I)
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


KURZWORT = re.compile(r"(\b[A-Za-zÄÖÜäöü]{1,2}|\b(?:Inc|Corp|Ltd|Co|Nr|St|Mio|Mrd|ca|bzw|usw|etc|engl|sog|Dr|Prof|ehem|vgl|dt|franz|jap|chin|urspr|Abk|gegr|Jan|Feb|Aug|Sept|Okt|Nov|Dez)|\d)\.$")


def ganze_saetze(t, hoechstens=460):
    """Der Anfang eines Textes bis zum letzten vollstaendigen Satz. Abkuerzungen wie d. h. oder Inc. beenden keinen Satz."""
    t = re.sub(r"\s*\((?=[^()]*(?:Aussprache|Eigenschreib|lateinisch|englisch für|ehemals))[^()]*(?:\([^()]*\)[^()]*)*\)", "", re.sub(r"\s+", " ", t or "")).strip(); ende = 0          # Klammern mit Aussprache und Schreibweise helfen keinem
    for m in re.finditer(r"[.!?](?=\s+[A-ZÄÖÜ„\"(]|$)", t):
        if m.end() > hoechstens: break
        if not KURZWORT.search(t[:m.end()]): ende = m.end()
    if ende >= 40: return t[:ende]
    return t if len(t) <= hoechstens and t.endswith(".") and not KURZWORT.search(t) else t[:hoechstens].rsplit(" ", 1)[0].rstrip(" ,;:") + " …"


def hole_wiki(netz, name):
    """[Text, Adresse] oder None. Genommen wird nur eine Seite, deren Titel zum Firmennamen passt und die von einer Firma handelt."""
    u = "https://de.wikipedia.org/w/api.php?action=query&format=json&generator=search&gsrlimit=3&prop=extracts%7Cinfo&exintro=1&explaintext=1&exsentences=4&exlimit=3&inprop=url&gsrsearch=" + urllib.request.quote(name + " Unternehmen")
    s = sorted(((json.loads(netz.hole("Wikipedia", u, UA_WIKI)).get("query") or {}).get("pages") or {}).values(), key=lambda x: x.get("index", 9)); n = _worte(name)
    for x in s:
        ti, tx = _worte(x.get("title", "")), re.sub(r"\s*\[[^\]]*\]", "", re.sub(r"\s+", " ", x.get("extract") or "")).strip()
        if n and ti and (ti[:len(n)] == n or (n[:len(ti)] == ti and len("".join(ti)) >= 4)) and FIRMA.search(tx) and 40 < len(tx) and str(x.get("fullurl", "")).startswith("https://de.wikipedia.org/"):
            return [ganze_saetze(tx), x["fullurl"]]
    return None

