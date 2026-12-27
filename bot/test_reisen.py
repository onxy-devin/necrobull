"""Tests fuer reisen.py, reisen_quellen.py und ki_reisen.py: python3 test_reisen.py (kein Internet noetig, schreibt nur in einen Wegwerf-Ordner)."""
import contextlib, gzip, io, json, math, re, tempfile, time, urllib.error, urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import aktien_quellen as AQ
import ki_reisen as KR
import reisen as R
import reisen_quellen as Q

JETZT = int(datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc).timestamp()); AQ.ATEM = 0
O = R.lade_orte(); ORT = {o["id"]: o for o in O["orte"]}


class Netz:
    """Statt des Internets: antwortet mit festen Texten oder einer Funktion, sonst mit einem Fehler."""
    def __init__(s, antworten=None):
        import threading
        s.a, s.gut, s.rufe, s.schloss = antworten or {}, {}, [], threading.Lock()
    def rest(s): return 60
    def hole(s, wer, url, kopf=None, timeout=0):
        with s.schloss: s.rufe.append((wer, url, kopf))
        for k, v in s.a.items():
            if k in url: v = v(url) if callable(v) else v; return v if isinstance(v, bytes) else (v if isinstance(v, str) else json.dumps(v)).encode("utf-8")
        raise urllib.error.URLError("kein Netz")


def test_ziele():
    assert len(O["orte"]) >= 400 and len(ORT) == len(O["orte"]) and len({o["l"] for o in O["orte"]}) >= 170 and len(O["ab"]) >= 20 and sum(1 for o in O["orte"] if o.get("insel")) >= 100 and sum(1 for o in O["orte"] if o.get("auto")) >= 120
    for o in O["orte"]:
        assert o["l"] in O["laender"] and o["f"][0] in O["flughafen"] and all(re.fullmatch(r"g\d{3,9}", k) for k in o["k"]) and 5 <= o["km"] <= 700 and -56 < o["p"][0] < 72 and o["n"] and o["i"].endswith("."), o["id"]
        assert len(o["g"]) >= 2 and len(o["d"]) >= 2 and all(re.fullmatch(r"[^@]+(@[h,\d-]+)?", t) for t in o["g"] + o["d"]) and set(o["art"]) <= set("skfprntwl") and (o["k"] or o.get("bnb") or o.get("berg") or o.get("lk") or o.get("neu")), o["id"]
        assert Q.km(*o["p"], *O["flughafen"][o["f"][0]]["p"]) < 700, "Flughafen zu weit weg: " + o["id"]
    assert sum(1 for o in O["orte"] if not (o["k"] or o.get("berg") or o.get("lk"))) <= 9                    # nur diese warten auf die Listen der Erdteile
    for l in O["laender"].values(): assert l["n"] and l["geld"] and "/" in l["zone"] and l["links"] in (0, 1)
    K = Q.kueste_fest(R.FEST / "kueste.json.gz"); assert len(K) > 200 and all(i in ORT for i in K)
    I = json.loads((R.FEST / "ideen.json").read_text(encoding="utf-8")); assert set(I) == {o["id"] for o in O["orte"] if o.get("neu")} and all(re.fullmatch(r"[A-Z][a-z]*(@[\d,-]+)? [^|\n]+\|[^|\n]+", z) for t in I.values() for z in t.split("\n"))
    assert len(O["start"]) >= 40 and len({s[0] for s in O["start"]}) == len(O["start"]) and all(45 < s[2] < 56 and 5 < s[3] < 17 for s in O["start"]) and set(l["g"] for l in O["laender"].values()) == set(O["gruppen"])


def test_hotel():
    x = {"name": "Voyage  Sorgun &amp; Spa", "key": "g297968-d581323", "accommodation_type": "Resort (All-Inclusive)", "url": "https://www.tripadvisor.com/Hotel_Review-g297968-d581323-Reviews-Voyage_Sorgun-Side.html", "review_summary": {"rating": 4.8, "count": 11146}, "geo": {"latitude": 36.758698, "longitude": 31.419756},
         "image": "https://dynamic-media-cdn.tripadvisor.com/media/photo-o/2a/03/6f/33/discover-pure-paradise.jpg", "merchandising_labels": ["Breakfast included"]}
    h = Q.hotel(x); assert h == [581323, 297968, "Voyage Sorgun & Spa", "g297968-d581323-Reviews-Voyage_Sorgun-Side", 4.8, 11146, 36.7587, 31.41976, "photo-o/2a/03/6f/33/discover-pure-paradise.jpg", Q.AI | Q.FR | Q.SPA, 1], h
    assert Q.hotel({**x, "key": "quatsch"}) is None and Q.hotel({**x, "accommodation_type": "Campground"}) is None and Q.hotel({**x, "geo": None}) is None and Q.hotel({**x, "image": "https://boese.example/x.jpg"})[8] == "" and Q.hotel({**x, "url": "https://boese.example/"})[3] == ""
    f = lambda n: Q.hotel({**x, "name": n, "accommodation_type": "Hotel", "merchandising_labels": []})[9]
    assert f("Sunprime Adults Only") & Q.ERW and f("Labranda 16+") & Q.ERW and not f("Family Club Adults and Kids") & Q.ERW and f("Aqua Fantasy") & Q.FAM and f("Lara Beach") & Q.STR and f("Hotel Meryan") == 0


def test_preise():
    l = [{"name": "Booking.com", "rate": 389, "tax": None}, {"name": "Agoda.com", "rate": 452}, {"name": "Official Site", "rate": 393}, {"name": "Vio.com", "rate": 347}, {"name": "Vio.com", "rate": 340, "tax": 10}, {"name": "X", "rate": 0}, {"rate": 5}, {"name": "Y", "rate": "viel"}]
    r = Q.raten(l); assert r == [[347, "Vio"], [389, "Booking"], [393, "Hotel direkt"], [452, "Agoda"]], r
    assert Q.glaubhaft(r) == 347 and Q.glaubhaft([[100, "a"], [300, "b"], [310, "c"], [330, "d"]]) == 300 and Q.glaubhaft([[80, "a"], [200, "b"]]) == 80 and Q.glaubhaft([]) is None
    assert Q.glaubhaft([[87, "StayForLong"], [89, "Algotels"], [89, "ZenHotels"], [225, "Agoda"], [225, "Booking"]]) == 225                              # so am 26.12.2026 gesehen: drei kleine Anbieter ohne Verpflegung
    assert Q.glaubhaft([[259, "StayForLong"], [269, "ZenHotels"], [277, "Agoda"], [312, "Trip"], [394, "Hotels"], [396, "Booking"]]) == 259 and Q.raten([{"name": "Official website", "rate": 90}]) == [[90, "Hotel direkt"]]
    n = Netz({"rates?": lambda u: {"error": None, "result": {"currency": "EUR", "rates": l}}}); assert Q.hole_raten(n, 297968, 581323, "2027-05-08", "2027-05-15") == r and "hotel_key=g297968-d581323&chk_in=2027-05-08&chk_out=2027-05-15&adults=2&rooms=1&currency=EUR" in n.rufe[0][1]
    for falsch in ({"error": {"message": "x"}, "result": None}, {"error": None, "result": {"currency": "USD", "rates": l}}):
        try: Q.hole_raten(Netz({"rates?": falsch}), 1234, 5678, "a", "b"); raise SystemExit("haette scheitern muessen")
        except ValueError: pass


def test_saison():
    o = ORT["side"]; assert R.saison(None, o) == (R.SAISON["mittelmeer"], 0) and R.saison(None, ORT["dubai"])[0] == R.SAISON["winter"] and R.saison(None, ORT["teneriffa"])[0] == R.SAISON["ruhig"]
    K = {"m": {"%02d" % m: {"1": [50 if m in (1, 2, 12) else 100 if m < 6 or m > 9 else 200, 0], "2": [0 if m in (1, 2, 12) else 80 if m < 6 or m > 9 else 160, 0]} for m in range(1, 13)}}; f, echt = R.saison(K, o)
    assert echt == 1 and f[6] > f[4] > f[0] and 1.8 < f[6] / f[4] < 2.2, f
    zu = {"m": {"%02d" % m: {str(d): [0 if m < 4 else 100, 0] for d in (1, 2, 3)} for m in range(1, 13)}}; assert R.saison(zu, o)[0][:4] == [None, None, None, 1.0]                  # im Winter geschlossen
    v, b = R.woche(5, JETZT); assert v == date(2027, 5, 8) and v.weekday() == 5 and (b - v).days == 7 and R.woche(12, JETZT)[0].year == 2027 and R.woche(1, JETZT)[0] == date(2027, 1, 9)
    m = R.messmonat(R.SAISON["mittelmeer"], JETZT); assert m in (3, 4, 5, 6, 9, 10), m


def test_meer():
    k = Q.Kueste(36.8); k.dazu([(36.80, 31.30), (36.80, 31.50)], ("Strand", 1)); d, i = k.abstand(36.81, 31.40); assert abs(d - 1105.7) < 2 and i == ("Strand", 1) and k.abstand(36.80, 31.40)[0] < 0.01 and k.abstand(38, 31.4)[0] is None and Q.Kueste(1).abstand(1, 1) == (None, None)
    import random; r = random.Random(3); p = [(36.7 + i * .004, 31.2 + math.sin(i / 3) * .02) for i in range(60)]; k = Q.Kueste(36.8); k.dazu(p)
    for _ in range(60):                                                                                 # Vergleich mit der einfachen, langsamen Rechnung
        la, lo = 36.7 + r.random() * .24, 31.15 + r.random() * .1; s = min(math.hypot(((a[1] + (b[1] - a[1]) * t / 40) - lo) * k.k, ((a[0] + (b[0] - a[0]) * t / 40) - la) * 110574) for a, b in zip(p, p[1:]) for t in range(41)); assert abs(k.abstand(la, lo)[0] - s) < 15
    J = {"elements": [{"type": "way", "tags": {"natural": "coastline"}, "geometry": [{"lat": 36.8, "lon": 31.3}, {"lat": 36.8, "lon": 31.5}]}, {"type": "way", "tags": {"natural": "beach", "name": "Doğu Plajı", "name:de": "Oststrand", "surface": "fine_sand"}, "geometry": [{"lat": 36.8, "lon": 31.4}, {"lat": 36.8, "lon": 31.41}]},
         {"type": "relation", "tags": {"natural": "beach", "surface": "pebblestone"}, "members": [{"role": "outer", "geometry": [{"lat": 36.8, "lon": 31.45}]}, {"role": "inner", "geometry": [{"lat": 1, "lon": 1}]}]}, {"type": "node", "lat": 36.8, "lon": 31.42, "tags": {"natural": "beach"}},
         {"type": "way", "center": {"lat": 36.8008, "lon": 31.4001}, "tags": {"tourism": "hotel", "stars": "5S", "name": "Voyage Sorgun Oteli"}}, {"type": "node", "lat": 36.9, "lon": 31.4, "tags": {"tourism": "hotel", "stars": "5"}}, {"type": "node", "lat": 36.8, "lon": 31.4, "tags": {"tourism": "hotel", "stars": "viele"}}]}
    o = Q.osm_lesen(J); assert len(o["kueste"]) == 1 and [x[1] for x in o["strand"]] == [("Oststrand", 1), ("", 2), ("", 0)] and len(o["sterne"]) == 2
    assert Q.sterne_finden(36.8, 31.4, "Voyage Sorgun", o["sterne"]) == 5 and Q.sterne_finden(36.8, 31.4, "Hotel Nerton", o["sterne"]) is None and Q.sterne_finden(37.8, 31.4, "Voyage Sorgun", o["sterne"]) is None
    try: Q.osm_lesen({"elements": [], "remark": "runtime error: Query timed out"}); raise SystemExit("haette scheitern muessen")
    except ValueError: pass


def test_amt():
    h = '<h3>Einreise</h3><h3>Reisedokumente</h3><p>Die Einreise ist möglich:</p><ul><li><strong>Reisepass: </strong>Ja</li><li><strong>Vorläufiger Reisepass: </strong>Ja</li><li><strong>Personalausweis:&nbsp;</strong>Nein, nur mit Reisepass</li></ul><h3>Visum</h3><p>Deutsche Staatsangehörige benötigen kein Visum. Der Aufenthalt darf 90 Tage dauern.</p><h3>Minderjährige</h3><p>Mehr dazu.</p><a href="https://www.auswaertiges-amt.de/de/service/laender/tuerkei-node/xy">x</a>'
    e = Q.einreise(h); assert e == {"pass": "Ja", "perso": "Nein, nur mit Reisepass", "visum": "Deutsche Staatsangehörige benötigen kein Visum. Der Aufenthalt darf 90 Tage dauern.", "seite": "https://www.auswaertiges-amt.de/de/service/laender/tuerkei-node"}, e
    assert Q.einreise("<p>nichts</p>") == {"pass": "", "perso": "", "visum": "", "seite": ""}
    laender = list(O["laender"]); J = {"response": {str(i): {"countryCode": l, "title": l + ": Hinweise", "warning": l == "EG", "partialWarning": l == "TR", "effective": 5} for i, l in enumerate(laender)}}; J["response"]["contentList"] = []
    w = Q.hole_hinweise(Netz({"travelwarning": J}), set(laender)); assert w["EG"][1] == 3 and w["TR"][1] == 2 and w["GR"][1] == 0 and len(w) == len(laender)
    try: Q.hole_hinweise(Netz({"travelwarning": {"response": {}}}), set(laender)); raise SystemExit("haette scheitern muessen")
    except ValueError: pass


def test_ferien_und_wetter():
    c = ["BW", "BY", "BE", "BB", "HB", "HH", "HE", "MV", "NI", "NW", "RP", "SL", "SN", "ST", "SH", "TH"]
    f = Q.hole_ferien(Netz({"SchoolHolidays": [{"startDate": "2027-03-22", "endDate": "2027-04-03", "name": [{"language": "DE", "text": "Osterferien"}], "subdivisions": [{"code": "DE-" + x}]} for x in c]}), "a", "b"); assert len(f) == 16 and f["BY"] == [["2027-03-22", "2027-04-03", "Osterferien"]]
    t = [date(2023, 1, 1) + timedelta(days=i) for i in range(1096)]; D = {"time": [x.isoformat() for x in t], "temperature_2m_max": [10.0 + x.month for x in t], "temperature_2m_min": [float(x.month) for x in t], "sunshine_duration": [3600.0 * x.month if x.day > 1 else None for x in t], "precipitation_sum": [1.0 if x.day <= x.month else 0.2 for x in t]}
    w = Q.hole_wetter(Netz({"archive-api": {"daily": D}}), 36.8, 31.4, [2023, 2025]); assert w[0][6] == 17.0 and w[1][0] == 1.0 and w[2][11] == 12.0 and w[3] == list(range(1, 13)), w
    st = ["%s-%02dT%02d:00" % (m, d, h) for m in ["2025-%02d" % i for i in range(1, 13)] for d in range(1, 29) for h in range(24)]; m = Q.hole_meer(Netz({"marine-api": {"hourly": {"time": st, "sea_surface_temperature": [15.0 + int(x[5:7]) for x in st]}}}), 36.8, 31.4, 2025); assert m == [16.0 + i for i in range(12)]


def test_airbnb():
    z = {"id": "123456789012345678", "name": "Sunny &amp; quiet flat", "room_type": "Entire home/apt", "accommodates": "4", "bedrooms": "2", "beds": "3.0", "price": "$1,234.00", "minimum_nights": "3", "number_of_reviews": "57", "review_scores_rating": "4.87", "latitude": "39.57", "longitude": "2.65", "picture_url": "https://a0.muscache.com/pictures/miso/Hosting-1/original/a.jpeg", "amenities": '["Pool", "Air conditioning", "Kitchen", "Sea view"]', "host_is_superhost": "t"}
    b = Q.bnb_zeile(z, 10); assert b[:10] == [123456789012345678, "Sunny & quiet flat", 0, 4, 2, 3, 123, 3, 4.87, 57] and b[12] == "pictures/miso/Hosting-1/original/a.jpeg" and b[13] == 1 | 2 | 8 | 1024 and b[14] == 1, b
    assert Q.bnb_zeile({**z, "price": ""}, 1)[6] is None and Q.bnb_zeile({**z, "number_of_reviews": "2"}, 1) is None and Q.bnb_zeile({**z, "room_type": "Shared room"}, 1) is None and Q.bnb_zeile({**z, "picture_url": "https://boese.example/a.jpg"}, 1) is None and Q.bnb_zeile({}, 1) is None and not Q.bnb_zeile({**z, "amenities": '["Pool table"]'}, 10)[13] & 1
    s = "".join('<a href="https://data.insideairbnb.com/spain/islas-baleares/ort%d/2026-0%d-24/data/listings.csv.gz">x</a>' % (i, m) for i in range(45) for m in (3, 6)); l = Q.hole_bnb_liste(Netz({"get-the-data": s})); assert len(l) == 45 and l["spain/islas-baleares/ort7"][0] == "2026-06-24"


def test_fluege():
    geheim = "a1" * 16; J = {"success": True, "data": [{"price": 180, "departure_at": "2027-05-10T06:00:00+02:00", "return_at": "2027-05-17T10:00:00+03:00", "transfers": 0, "return_transfers": 1}, {"price": 150, "departure_at": "2027-05-10T06:00:00+02:00", "return_at": "2027-05-13T10:00:00+03:00"}, {"price": 90, "departure_at": "2027-05-10", "return_at": "2027-06-30"}, {"price": "x"}]}
    n = Netz({"prices_for_dates": J}); f = Q.hole_fluege(n, geheim, "FRA", "AYT", "2027-05"); assert f == {"m": [180, "2027-05-10", "2027-05-17", 1], "k": [150, "2027-05-10", "2027-05-13", 0]} and all(geheim not in r[1] and r[2]["X-Access-Token"] == geheim for r in n.rufe)
    class Boese(Netz):
        def hole(s, wer, url, kopf=None, timeout=0): raise ValueError("Fehler mit " + str(kopf))
    aus = io.StringIO()
    with contextlib.redirect_stdout(aus): R.fluege({}, O, Boese(), JETZT, geheim, time.monotonic() + 5)
    assert geheim not in aus.getvalue() and "Flugpreise gingen nicht (ValueError)" in aus.getvalue()                                                   # das Token darf nie ins oeffentliche Protokoll
    S = {}; R.fluege(S, O, Boese(), JETZT, "", time.monotonic() + 5); assert S["fl"] == {}                                                              # ohne Token wird nichts gefragt


def nachgestellt():
    """Kleine Welt: drei Orte mit je 20 Hotels, alle Quellen antworten."""
    def liste(u):
        k = re.search(r"location_key=(g\d+)&limit=100&offset=(\d+)", u); o = next(o for o in O["orte"] if k[1] in o["k"])
        if o["id"] not in ("side", "kreta", "hurghada") or k[2] != "0": return {"error": None, "result": {"total_count": 0, "list": []}}
        n = O["orte"].index(o); return {"error": None, "result": {"total_count": 20, "list": [{"name": "Testhotel %d %d" % (n, i), "key": "%s-d%d" % (k[1], 100000 + n * 1000 + i), "accommodation_type": "Hotel", "review_summary": {"rating": 3.5 + i % 15 / 10, "count": 100 + i * 50}, "geo": {"latitude": o["p"][0] + i * .001, "longitude": o["p"][1]}, "image": "https://dynamic-media-cdn.tripadvisor.com/media/photo-o/1/2/3/4/a.jpg", "url": "", "merchandising_labels": ["All inclusive"] if i % 2 else []} for i in range(20)]}}
    def rate(u): m = int(u.split("chk_in=")[1][5:7]); p = 40 + int(u.split("-d")[1][:6]) % 20 * 4; return {"error": None, "result": {"currency": "EUR", "rates": [{"name": "Booking.com", "rate": p * (1.5 if m in (7, 8) else 1)}, {"name": "Agoda.com", "rate": p * (1.6 if m in (7, 8) else 1.1)}]}}
    return {"api/list?": liste, "api/rates?": rate}


def test_ganzer_lauf():
    alt = R.CACHE
    with tempfile.TemporaryDirectory() as t:
        try:
            R.CACHE = Path(t) / "cache" / "reisen.json.gz"; aus = io.StringIO()
            with contextlib.redirect_stdout(aus):
                E, S = R.lauf(Path(t) / "public", JETZT, zeit=25, netz=Netz(nachgestellt())); E2, S2 = R.lauf(Path(t) / "public", JETZT + 300, zeit=25, netz=Netz(nachgestellt()))
            P = Path(t) / "public"; D = json.loads((P / "reisen.json").read_text(encoding="utf-8")); H = json.loads((P / "reisen" / "hotels.json").read_text(encoding="utf-8")); K = json.loads((P / "ki_reisen.json").read_text(encoding="utf-8")); s = (P / "reisen.html").read_text(encoding="utf-8")
            sp = H["sp"]; assert len(H["w"]) == len(sp) and len(set(map(len, H["w"]))) == 1 and D["stand"]["hotels"] == 60 and D["stand"]["preis"] > 20 and len(D["orte"]) == len(O["orte"]), (D["stand"], aus.getvalue()[-600:])
            q = next(o for o in D["orte"] if o["id"] == "side"); assert q["nh"] == 20 and q["sg"] == 1 and q["s"][6] > 1.2 * q["s"][4], q                                       # Saison gemessen: Juli teurer als Mai
            hz = [dict(zip(sp, z)) for z in zip(*H["w"])]; assert all(h["m"] is not None for h in hz) and any(h["f"] & 1 for h in hz) and all(20 < h["p"] < 160 for h in hz if h["p"])
            assert s.startswith("<!doctype html>") and "/*APP*/" not in s and "/*KERN*/" not in s and "__SCHRIFT" not in s and "__BAU__" not in s and 6e5 < len(s) < 2e6 and D["bau"] in s
            assert set(K) == {"v", "ts", "modelle", "orte", "anweisung", "lage", "woerter"} and K["modelle"][0]["id"].startswith("@cf/") and S2["p"]
            S2["p"][str(hz[0]["d"])] = [0, 5, JETZT, 0, 0, 0]; S2.setdefault("osm", {})["side"] = {"t": JETZT}; X = R.werte_aus(S2, O, R.hotels(S2, O), JETZT); hx = {z[1]: z[sp.index("p")] for z in zip(*X["hotels"]["w"])}
            assert hx[hz[0]["d"]] == 0 and [o.get("kt") for o in X["D"]["orte"] if o["id"] == "side"] == [1] and X["D"]["stand"]["preis"] < 60                                # gefragt, aber kein Angebot = 0 (nie gefragt = leer). kt = Strandkarte ist da
            with contextlib.redirect_stdout(aus):                                                                                                                              # Netz weg: die Seite bleibt mit den alten Daten
                E3, _ = R.lauf(P, JETZT + 600, zeit=8, netz=Netz())
            assert E3["D"]["stand"]["hotels"] == 60 and E3["D"]["stand"]["preis"] >= E2["D"]["stand"]["preis"]
            R.CACHE.write_bytes(b"kaputt")
            with contextlib.redirect_stdout(aus): E4, _ = R.lauf(P, JETZT + 900, zeit=0, merken=False)
            assert E4["D"]["stand"]["hotels"] == 0 and json.loads((P / "reisen.json").read_text(encoding="utf-8"))["orte"] and R.CACHE.read_bytes() == b"kaputt"
        finally: R.CACHE = alt


def test_verlauf():
    tag = lambda n: JETZT + n * 86400; side = ORT["side"]; ho = [[500000 + i, 297968, "Hotel %d" % i, "", 4.5, 900 - i, side["p"][0], side["p"][1], "", 0, 0] for i in range(9)]; H = {o["id"]: ho if o["id"] == "side" else [] for o in O["orte"]}
    S = {"p": {str(h[0]): [90, 5, JETZT, 3, 90, 120] for h in ho[:8]}}; aus = io.StringIO(); preis = {"p": 100}
    def rate(u): return {"error": None, "result": {"currency": "EUR", "rates": [{"name": "Booking.com", "rate": preis["p"]}, {"name": "Agoda.com", "rate": preis["p"] + 9}] if preis["p"] else []}}
    n = Netz({"api/rates?": rate})
    with contextlib.redirect_stdout(aus):
        R.verlauf(S, O, H, n, tag(0), time.monotonic() + 9); assert len(n.rufe) == R.VERLAUF_ORT and len(S["vl"]) == R.VERLAUF_ORT and "500008" not in S["vl"]                                       # sechs Hotels, nur solche mit Preis
        von = S["vl"]["500000"]["v"]; d = date(1970, 1, 1) + timedelta(days=von); assert d.weekday() == 5 and 60 <= (d - date(2026, 12, 26)).days <= 230 and "chk_in=%s&chk_out=%s" % (d, d + timedelta(days=7)) in n.rufe[0][1]
        R.verlauf(S, O, H, n, tag(0) + 600, time.monotonic() + 9); assert len(n.rufe) == R.VERLAUF_ORT                                                                                               # am selben Tag nicht noch einmal
        for t, q in ((1, 100), (2, 100), (3, 90), (4, 90), (5, 0), (6, 95)): preis["p"] = q; R.verlauf(S, O, H, n, tag(t), time.monotonic() + 9)
        e = S["vl"]["500000"]; n0 = R.tagnr(date(2026, 12, 26)); assert e["v"] == von and e["l"] == [[n0, 100], [n0 + 1, 100], [n0 + 2, 100], [n0 + 3, 90], [n0 + 4, 90], [n0 + 5, 0], [n0 + 6, 95]]
        assert R.verlauf_kurz(e) == [von, [n0, 100, 3, 90, 2, 0, 1, 95]] and R.verlauf_kurz({"v": 9, "l": [[5, 7]]}) == [9, [5, 7]] and R.verlauf_kurz({"v": 9, "l": [[5, 7], [6, 7], [9, 7]]}) == [9, [5, 7, 4, 7]]
        R.verlauf(S, O, H, Netz(), tag(7), time.monotonic() + 9); assert len(S["vl"]["500000"]["l"]) == 7 and not R.verlauf_liste(S, O, H, tag(7) + 600) and R.verlauf_liste(S, O, H, tag(7) + 4 * 3600)          # Netz weg: Luecke, nach drei Stunden noch ein Versuch
        H["side"] = ho[1:]; R.verlauf_liste(S, O, H, tag(8)); assert "500000" not in S["vl"] and "500006" in S["vl"]                                                                                 # nicht mehr in der Liste: Reihe weg, das naechste rueckt nach
        spaet = JETZT + (von - n0 - 5) * 86400; R.verlauf_liste(S, O, H, spaet); assert S["vl"]["500001"]["l"] == [] and S["vl"]["500001"]["v"] > von                                                  # Reise steht bevor: neue Woche von vorn
    assert R.reisewoche([None] * 12, JETZT) and R.reisewoche([1.0] * 12, JETZT).weekday() == 5


def test_reihenfolge_und_schluessel():
    aus = io.StringIO(); S = {}
    with contextlib.redirect_stdout(aus): [R.listen(S, O, Netz(nachgestellt()), JETZT + i, time.monotonic() + 20) for i in range(3)]                  # hoechstens 260 Anfragen je Lauf, darum mehrere
    H = R.hotels(S, O); a = R.aufgaben(S, O, H, JETZT); erste = a[:18]                                                                                # zuerst je Ziel die sechs besten Hotels, dann erst die Saison
    assert {q[1] for q in erste} == {"side", "kreta", "hurghada"} and all(q[0][0] == 0 and q[3] == 0 for q in erste) and a[18][0][0] == 1 and a[18][3] == 1 and [q[0][0] for q in a] == sorted(q[0][0] for q in a) and max(q[0][0] for q in a) == 4
    n = Netz(nachgestellt()); R.listen(S, O, n, JETZT + 600, time.monotonic() + 20); assert not n.rufe                                                # frische Listen und leere Ziele werden nicht gleich noch einmal geholt
    S["h"]["side"]["k"] = "g1"; del S["h"]["kreta"]["k"]; S["h"]["sal"] = {"t": JETZT, "l": []}
    with contextlib.redirect_stdout(aus): R.listen(S, O, n, JETZT + 600, time.monotonic() + 20)
    k = {re.search(r"location_key=(g\d+)", r[1])[1] for r in n.rufe}; assert k == set(ORT["side"]["k"] + ORT["sal"]["k"]), k                          # neuer Schluessel: sofort neu holen. Alte Eintraege ohne Schluessel gelten als passend
    assert all(o["k"] for o in O["orte"] if not o.get("neu")) and all(r[2] is Q.KOPF for r in n.rufe) and "github.io" in Q.KOPF["User-Agent"]


def test_wandergegend_ohne_eigene_liste():
    """Schwarzwald, Allgaeu und Harz haben keine eigene Liste: Ihre Hotels kommen aus der Liste des ganzen Landes, auch wenn die schon einmal durch war."""
    sw, sy, me = ORT["schwarzwald"], ORT["sylt"], ORT["meran"]; lk = sy["lk"]; o2 = {**O, "orte": [sw, sy, me]}; h = lambda d, p, art="Hotel": {"name": "Haus %d" % d, "key": "g187275-d%d" % d, "accommodation_type": art, "url": "https://www.tripadvisor.com/Hotel_Review-g187275-d%d-Reviews-Haus_%d-X.html" % (d, d), "review_summary": {"rating": 4.5, "count": 300}, "geo": {"latitude": p[0], "longitude": p[1]}, "image": "", "merchandising_labels": []}
    l = [h(7000 + n, sw["p"]) for n in range(12)] + [h(8000 + n, sy["p"]) for n in range(5)] + [h(9001, [50.1, 8.7])]
    n = Netz({"list?": lambda u: {"error": None, "result": {"total_count": len(l), "list": l if "offset=0" in u else []}}}); aus = io.StringIO()
    S = {"_berge": {"meran": [[n_, 1, "x", "", 4.5, 90, *me["p"], "", 0, 0] for n_ in range(20)]}, "tp": {lk: {"ab": 3000, "t": JETZT - 500, "n": 3000}}}
    with contextlib.redirect_stdout(aus): R.toepfe(S, o2, n, JETZT, time.monotonic() + 20)
    assert len(S["hx"]["schwarzwald"]) == 12 and "meran" not in S["hx"], aus.getvalue()
    H = R.hotels(S, o2); assert len(H["schwarzwald"]) == 12 and len(H["meran"]) == 20 and any(lk in r[1] for r in n.rufe); m = len(n.rufe)
    with contextlib.redirect_stdout(aus): R.toepfe(S, o2, n, JETZT + 600, time.monotonic() + 20)
    assert not any(lk in r[1] for r in n.rufe[m:])                                                                                                   # danach ist der Topf wieder fertig


def test_haeuser_in_suedtirol_zuerst():
    """Haeuser in Suedtirol bekommen vor allen anderen einen Preis, danach geht es weiter wie bisher."""
    b = [o for o in O["orte"] if o.get("r") == R.VORRANG][:2]; andere = ORT["side"]; h = lambda d, art: [d, 1, "Haus %d" % d, "", 4.5, 50, 46.6, 11.1, "", 0, art]
    H = {o["id"]: [] for o in O["orte"]}; H[b[0]["id"]] = [h(n, 6 if n % 2 else 0) for n in range(100, 180)]; H[b[1]["id"]] = [h(n, 3) for n in range(200, 230)]; H["side"] = [h(n, 6) for n in range(300, 330)]
    a = R.aufgaben({}, O, H, JETZT); v = a[:70]; assert all(q[1] != "side" and q[3] == 0 for q in v) and {q[2] for q in v} == {n for n in range(100, 180) if n % 2} | set(range(200, 230)) and all(q[0][0] == 0 for q in v)
    assert a[70][0][0] == 0 and {q[1] for q in a[70:]} >= {"side", b[0]["id"]} and [q[0][0] for q in a] == sorted(q[0][0] for q in a)


def test_wetterpunkt():
    """Das Wetter kommt vom Strand, nicht aus dem Gebirge in der Mitte der Insel. Alte Werte von dort werden einmal neu geholt."""
    k = ORT["kreta"]; h = lambda d, la, lo: [d, 1, "Hotel %d" % d, "", 4.5, 500, la, lo, "", 0, 0]
    H = {o["id"]: [] for o in O["orte"]}; H["kreta"] = [h(n, 35.33 + n * .001, 25.35 + n * .004) for n in range(12)] + [h(50 + n, 35.21, 24.9) for n in range(9)]; S = {"m": {str(q[0]): [200 if q[0] < 50 else 14000, None, 0, "", 0] for q in H["kreta"]}}
    p = R.wetterpunkt(S, k, H); assert 35.33 <= p[0] <= 35.35 and 25.35 <= p[1] <= 25.4 and any(p == (q[6], q[7]) for q in H["kreta"]); assert R.wetterpunkt(S, ORT["side"], H) == tuple(ORT["side"]["p"])
    rufe = []; hw, hm = Q.hole_wetter, Q.hole_meer
    try:
        Q.hole_wetter = lambda netz, la, lo, j: rufe.append(("w", round(la, 2), round(lo, 2))) or [[25] * 12, [18] * 12, [9] * 12, [2] * 12]; Q.hole_meer = lambda netz, la, lo, j: rufe.append(("m", round(la, 2), round(lo, 2))) or [22] * 12
        nur = {"orte": [k]}; S["w"] = {"kreta": {"t": JETZT - 9000, "v": JETZT - 300, "tag": [8] * 12, "meer": [17] * 12}}
        R.wetter(S, nur, None, JETZT, H); assert [r[0] for r in rufe] == ["w", "m"] and rufe[0][1:] == (round(p[0], 2), round(p[1], 2)) and S["w"]["kreta"]["tag"] == [25] * 12 and S["w"]["kreta"]["o"]
        R.wetter(S, nur, None, JETZT + 300, H); assert len(rufe) == 2                                                                                 # danach bleibt es ein Jahr so
        S["w"]["kreta"] = {"t": JETZT - 9000, "v": JETZT - 300, "tag": [8] * 12, "meer": [17] * 12}; Q.hole_wetter = lambda *a: 1 / 0; aus = io.StringIO()
        with contextlib.redirect_stdout(aus): R.wetter(S, nur, None, JETZT, H); R.wetter(S, nur, None, JETZT + 300, H)
        assert aus.getvalue().count("ging nicht") == 1 and S["w"]["kreta"]["tag"] == [8] * 12                                                          # klappt es nicht, bleibt der alte Wert, und erst nach vier Stunden kommt der naechste Versuch
        with contextlib.redirect_stdout(aus): R.wetter(S, nur, None, JETZT + 5 * 3600, H)
        assert aus.getvalue().count("ging nicht") == 2
    finally: Q.hole_wetter, Q.hole_meer = hw, hm


def test_karte():
    aus = io.StringIO(); S = {}
    with contextlib.redirect_stdout(aus): R.listen(S, O, Netz(nachgestellt()), JETZT, time.monotonic() + 20)
    H = R.hotels(S, O); fest = Q.kueste_fest(R.FEST / "kueste.json.gz")
    for i in H: R.entfernungen(S, i, H, fest)
    osm = {"elements": [{"type": "node", "lat": H[i][0][6], "lon": H[i][0][7], "tags": {"tourism": "hotel", "stars": "5", "name": H[i][0][2]}} for i in ("side", "hurghada", "kreta")]}
    n = Netz({"overpass-api.de": osm, "overpass.private.coffee": osm})
    with contextlib.redirect_stdout(aus): R.karte(S, O, n, JETZT, H, fest)
    assert len(n.rufe) == 2 and len({r[0] for r in n.rufe}) == 2 and all(r[2] is Q.KOPF for r in n.rufe) and sum(1 for v in S["osm"].values() if v.get("t")) == 2 and 5 in S["s"].values(), (n.rufe, S["osm"])
    S["osm"], S["s"] = {}, {}; n = Netz({"overpass.private.coffee": osm})                                                                             # ein Server faellt aus: ein Ziel klappt, das andere kommt spaeter dran
    with contextlib.redirect_stdout(aus): R.karte(S, O, n, JETZT, H, fest)
    assert sorted(bool(v.get("t")) for v in S["osm"].values()) == [False, True] and S["osmnr"] == 1 and "ging nicht" in aus.getvalue()
    with contextlib.redirect_stdout(aus): R.karte(S, O, n, JETZT + 300, H, fest)
    assert sum(1 for v in S["osm"].values() if v.get("t")) == 2


def test_ki():
    E = {"D": {"ts": JETZT, "orte": [{"id": "a", "l": "TR", "nb": 3}, {"id": "b", "l": "GR", "nb": 0}], "ab": {"FRA": 1}, "stand": {"hotels": 9604, "bnb": 4080, "sterne": 2954}, "flug": [], "wj": [2022, 2025]}}; k = KR.wissen(E)
    assert "9.604" in k["lage"] and "2 in 2 Ländern" in k["lage"] and "geschätzt" in k["lage"] and "26.12.2026" in k["lage"] and len(k["lage"]) < 7600 and len(k["anweisung"]) < 6200 and "Notfall-Code" in k["lage"] and "eine Sauna" in k["lage"] and "%s" not in k["anweisung"]
    e = {"hotels", "airbnb", "ziele", "wetter", "preise", "merkliste", "berge", "touren", "kasse", "info", "keins"}; l = KR.antworten(KR.fakten(E)) + KR.WOERTER; assert all(len(x) == 3 and x[0] and len(x[1]) > 20 and x[2] in e and "\n" not in x[0] + x[1] for x in l) and set(KR.ORTE) <= e
    assert re.findall(r"Frage: (.+)\nAntwort: (.+)\n\[([a-z]+)\]", k["lage"]) and len(re.findall(r"Frage: (.+)\nAntwort: (.+)\n\[([a-z]+)\]", k["lage"])) == len(KR.antworten(KR.fakten(E))); E["D"]["flug"] = ["FRA"]; assert "Travelpayouts" in KR.wissen(E)["lage"]


if __name__ == "__main__":
    t0 = time.time(); n = 0
    for name, f in list(globals().items()):
        if name.startswith("test_") and callable(f): f(); n += 1; print("ok", name)
    print("%d Tests bestanden (%.1f Sekunden)" % (n, time.time() - t0))
