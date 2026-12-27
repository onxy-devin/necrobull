"""Prueft berge.py ohne Internet: Wege zusammensetzen, Auswahl, Hoehenmeter, Haeuser. Schreibt nur in einen Wegwerf-Ordner."""
import json, math, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import berge as B

O = json.loads(B.FEST.read_text(encoding="utf-8"))
P = (46.6, 11.5)


def kreis(km, n=60, um=P):
    r = km / 2 / math.pi / 111; return [(um[0] + r * math.sin(2 * math.pi * i / n), um[1] + r * math.cos(2 * math.pi * i / n) / math.cos(math.radians(um[0]))) for i in range(n + 1)]


def weg(i, name, linie, stufe=None, stueck=10, **mehr):
    T = [linie[a:a + stueck + 1] for a in range(0, len(linie) - 1, stueck)]; T[1::2] = [t[::-1] for t in T[1::2]]
    return [{"type": "relation", "id": i, "tags": {"name": name, **mehr}, "members": [{"type": "way", "ref": i * 100 + k, "role": "", "geometry": [{"lat": a, "lon": b} for a, b in t]} for k, t in enumerate(T)]}] + ([{"type": "way", "id": i * 100 + k, "tags": {"sac_scale": stufe}} for k in range(len(T))] if stufe else [])


def test_gegenden():
    l = O["orte"]; assert len(l) >= 35 and len({o["id"] for o in l}) == len(l) and sum(o["r"] == "Südtirol" for o in l) >= 12
    for o in l:
        assert o["id"].isalpha() and o["id"].islower() and 45 < o["p"][0] < 53 and 6 < o["p"][1] < 16 and o["o"][3] > o["h"] and 1 <= o["m"][0] <= o["m"][1] <= 12 and len(o["g"]) >= 2 and len(o["d"]) >= 2 and o["l"] in O["laender"] and o["t"], o["id"]
        assert B.Q.km(*o["p"], o["o"][1], o["o"][2]) < 22, o["id"]          # der Berg fuer das Wetter liegt in der Naehe
        for t in o["t"]: B.re.compile(t[0])


def test_kette():
    l = kreis(6); s = [l[20:41][::-1], l[:21], l[40:61]]; k, lang, teil = B.kette(s); assert teil > .99 and abs(lang - 6000) < 60 and B.meter(k[0], k[-1]) < 40
    k, lang, teil = B.kette([l[:20], [(47.5, 11.5), (47.52, 11.5)]]); assert teil < .8                          # Luecke bleibt Luecke


def test_auswahl():
    o = {"p": P, "t": [["Munkel", "Adolf-Munkel-Weg", "x"]]}; E = []
    for q in (weg(1, "Almrunde", kreis(8), "hiking"), weg(2, "Adolf Munkel Weg - Via delle Odle", kreis(12)[:40], "mountain_hiking", **{"name:de": "Adolf Munkel Weg"}), weg(3, "Klettersteig Rot", kreis(5)), weg(4, "7", kreis(5)), weg(5, "Gratweg", kreis(5), "difficult_alpine_hiking"), weg(6, "Fernweg", kreis(60)), weg(7, "Almrunde", kreis(8)), weg(8, "Weg ohne Zahl", kreis(4))): E += q
    l = B.waehle(E, o); n = [x["n"] for x in l]; assert n[0] == "Adolf Munkel Weg" and l[0]["tipp"] == 0 and l[0]["s"] == 2 and not l[0]["ring"] and n.count("Almrunde") == 1 and not {"Klettersteig Rot", "Gratweg", "Fernweg"} & set(n) and n[-1] == "7", n
    assert next(x for x in l if x["n"] == "Almrunde")["ring"] == 1


def test_hoehenmeter():
    l = kreis(8); x = {"i": 1, "n": "Runde", "km": 8.0, "ring": 1, "s": 1, "bek": 1, "tipp": None, "l": l}; h = [1000 + 300 * math.sin(math.pi * i / 59) + (3 if i % 2 else 0) for i in range(60)]
    r = B.rechne(x, h); assert 270 <= r["auf"] <= 310 and r["auf"] == r["ab"] and r["s"] == 1 and r["z"] in (165, 180, 195) and r["k"] == 0 and 1280 <= r["h"] <= 1310, r          # 8 km und 300 m: gut drei Stunden
    assert B.rechne({**x, "km": 3.0}, [1000 + i % 2 * 4 for i in range(60)])["auf"] == 0          # Rauschen zaehlt nicht
    assert B.rechne({**x, "km": 3.0}, [1000] * 60)["k"] == 1 and B.rechne({**x, "s": 3}, h)["s"] == 3
    assert B.rechne({**x, "ring": 0}, [1000 + 20 * i for i in range(60)])["s"] == 3


def test_linie():
    l = kreis(10, 400); s = B.schlank(l); assert len(s) < 80 and max(min(B.meter(a, b) for b in l) for a in s) < 1 and B.packe([(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]) == "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
    p = B.punkte(l, 11); assert len(p) == 11 and abs(B.meter(p[0], p[1]) - 1000) < 30


def test_hoehenkachel():
    """Der eigene PNG-Leser: jede Zeile mit einem anderen Filter gepackt, heraus kommen die gleichen Hoehen."""
    import struct, zlib
    n, k = 256, 3; Z = [bytearray(v for x in range(n) for v in ((32768 + 5 * x + y) // 256, (32768 + 5 * x + y) % 256, 128)) for y in range(n)]; roh = bytearray(); vor = bytearray(n * k)
    for y, l in enumerate(Z):
        f = y % 5; roh.append(f)
        for x, v in enumerate(l):
            a, o, c = l[x - k] if x >= k else 0, vor[x], vor[x - k] if x >= k else 0; q = a + o - c; pa, pb, pc = abs(q - a), abs(q - o), abs(q - c); roh.append((v - [0, a, o, (a + o) // 2, a if pa <= pb and pa <= pc else o if pb <= pc else c][f]) & 255)
        vor = l
    t = lambda art, d: struct.pack(">I", len(d)) + art + d + b"\0\0\0\0"; b = b"\x89PNG\r\n\x1a\n" + t(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0)) + t(b"IDAT", zlib.compress(bytes(roh))) + t(b"IEND", b"")
    w, kk, z = B.png(b); assert (w, kk) == (n, k) and [bytes(l) for l in z] == [bytes(l) for l in Z]
    class N:
        def hole(s, wer, url, *a, **q): return b
    h = B.hoehen(N(), [(46.6, 11.5), (46.6, 11.51)]); assert all(.5 <= v % 1 < .51 and 0 <= v < 1600 for v in h) and h[1] != h[0]


def test_namen():
    for t, soll in (({"name": "Panoramaweg (Villnöß) - Sentiero Panorama (Funes)"}, "Panoramaweg (Villnöß)"), ({"name": "3 - Franzensfeste => Schalders"}, "Weg 3: Franzensfeste bis Schalders"), ({"name": "Algunder Waalweg"}, "Algunder Waalweg"), ({"name": "Giro del lago"}, "Giro del lago")): assert B.name_schoen(t) == soll, (t, B.name_schoen(t))


def test_haeuser():
    f = lambda n, t="BedBreakfast", a=True: B.haus({"Shortname": n, "AccoTypeId": t, "HasApartment": a, "Latitude": 46.6, "Longitude": 11.5, "AccoCategoryId": "3suns", "Altitude": 900, "LocationInfo.MunicipalityInfo.Name.de": "Eppan"})
    assert f("Villa Anna")[:5] == ["Villa Anna", 0, 3, "Eppan", 900] and f("Unterhof", "Farm")[1] == 1 and f("Hotel Villa Rosa") is None and f("Villa Post", "HotelPension") is None and f("Apartment 7") is None and f("Unterhof", "Farm", False) is None and B.haus({}) is None
    x = {"key": "g187856-d123456", "name": "Villa Sole", "accommodation_type": "Condominium", "url": "", "review_summary": {"rating": 4.8, "count": 6}, "geo": {"latitude": 46.6, "longitude": 11.5}, "image": "", "merchandising_labels": []}; assert B.unterkunft(x)[10] == 6 and B.unterkunft({**x, "name": "Residence Sole"})[10] == 3 and B.unterkunft({**x, "name": "Garni Villa Betty"})[10] == 3 and B.unterkunft({**x, "name": "Hotel Garni Sole"})[10] == 0 and B.unterkunft({**x, "accommodation_type": "Unbekannt"}) is None


def test_lauf_ohne_netz():
    """Alles antwortet nicht: Die Dateien entstehen trotzdem, und der gesammelte Stand bleibt."""
    class Tot:
        def __init__(s): s.p, s.schloss = {}, None
        def rest(s): return 9
        def hole(s, *a, **k): raise OSError("aus")
    d = Path(tempfile.mkdtemp()); B.CACHE = d / "b.gz"; B.AQ.ATEM = 0; t = int(time.time()); B.sichere({"t": {"meran": {"t": t, "v": t, "f": B.FASSUNG, "l": [B.rechne({"i": 1, "n": "Alt", "km": 3, "ring": 1, "s": 1, "bek": 1, "tipp": None, "l": kreis(3)}, [900] * 30)]}}})
    D, T, S = B.lauf(d / "public", jetzt=t, zeit=3, netz=Tot()); assert T["meran"]["t"][0]["n"] == "Alt" and json.loads((d / "public" / "berge.json").read_text())["orte"][0]["nt"] == 1 and (d / "public" / "berge" / "groeden.json").exists() and B.lade()["t"]["meran"]["l"]


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"): f(); n += 1; print("ok", k)
    print("%d Tests bestanden" % n)
