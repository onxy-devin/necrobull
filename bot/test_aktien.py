"""Tests fuer aktien.py und ki_aktien.py: python3 test_aktien.py (kein Internet noetig)."""
import contextlib, gzip, io, json, math, random, re, tempfile, urllib.error, zlib
from datetime import datetime, timezone
from pathlib import Path
import aktien as A
import ki_aktien as KA

JETZT = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc).timestamp()
FIRMEN, BRANCHEN, SEKTOREN, STAND = A.lade_firmen(); A.ATEM = 0


class Netz:
    """Statt des Internets: antwortet mit festen Texten, sonst mit einem Fehler."""
    def __init__(s, antworten=None): s.a, s.p, s.gut, s.schlecht, s.rufe = antworten or {}, {}, {}, {}, []
    def rest(s): return 60
    def hole(s, wer, url, kopf=None, timeout=0):
        s.rufe.append(url)
        for k, v in s.a.items():
            if k in url: return v if isinstance(v, bytes) else v.encode("utf-8")
        raise urllib.error.URLError("kein Netz")


def test_firmenliste():
    assert len(FIRMEN) > 2500 and len({f.sym for f in FIRMEN}) == len(FIRMEN) and all(f.name and f.br < len(BRANCHEN) and f.sek < len(SEKTOREN) for f in FIRMEN)
    assert sum(f.tr for f in FIRMEN) > 2000 and all(re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", f.isin) for f in FIRMEN if f.tr) and all(re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,11}", f.sym) for f in FIRMEN)
    K = A.startkurse(FIRMEN); assert len(K) > 2200 and all(k["c"][-1] > 0 and len(k["c"]) == len(k["d"]) for k in K.values())


def test_kennzahlen():
    c = [100 * 1.001 ** i * (1 + (0.01 if i % 2 else 0)) for i in range(300)]; k = A.kennzahlen(c); r = [c[i] / c[i - 1] - 1 for i in range(50, 300)]; m = sum(r) / 250; v = math.sqrt(sum((x - m) ** 2 for x in r) / 250)
    assert abs(k["v250"] - v) < 1e-12 and abs(k["a"] - (c[-22] / c[-251] - 1) / v) < 1e-9 and abs(k["b"] - (c[-22] / c[-127] - 1) / v) < 1e-9 and abs(k["r5"] - (c[-1] / c[-6] - 1)) < 1e-12 and abs(k["s200"] - (c[-1] / (sum(c[-200:]) / 200) - 1)) < 1e-12 and not k["klebt"]
    assert A.kennzahlen(c[:10]) is None and A.kennzahlen(c[:100])["a"] is None and A.kennzahlen(c[:200] + [150.0 + i * 0.001 for i in range(60)])["klebt"]


def test_rangliste():
    z = lambda s, br, a, r5=0.0, m=9, v=.02, l=.1, reg=0: (s, br, reg, m, a, a, r5, v, l)
    Z = [z("S%02d" % i, i % 4, float(i)) for i in range(40)]; o = A.reihenfolge(Z, 3, "n"); assert o[:8] == ["S39", "S38", "S37", "S36", "S35", "S34", "S33", "S32"] and len(o) == 40
    o = A.reihenfolge([z("A%d" % i, 7, 90.0 + i) for i in range(6)] + Z, 3, "n"); assert [x for x in o[:10] if x[0] == "A"] == ["A5", "A4"], o[:10]                       # hoechstens zwei je Branche vorn
    schlecht = [z("KRYPTO", 9, 99, m=11), z("KLEBT", 9, 99, m=13), z("OHNETR", 9, 99, m=8), z("KLEIN", 9, 99, m=1), z("ALT", 9, 99, m=41), z("ABWAERTS", 9, 99, l=-.1), z("WILD", 9, 99, v=.03), z("NEU", 9, None)]
    assert not set(A.reihenfolge(Z + schlecht, 1, "n")) & {x[0] for x in schlecht} and "WILD" in A.reihenfolge(Z + schlecht, 1, "m") and A.reihenfolge(Z[:5], 1, "n") == [] and A.reihenfolge(Z, 1, "n", 1) == []
    a = A.reihenfolge(Z[:-1] + [z("S39", 3, 39.0, r5=.2)], 1, "n"); assert a[0] != "S39" and A.reihenfolge(Z[:-1] + [z("S39", 3, 39.0, r5=.2)], 3, "n")[0] == "S39"          # frischer Sprung kostet Plaetze, aber nur bei 1 und 2 Monaten


def test_kurse_und_split():
    t = 1766413800; ts = [t + i * 86400 for i in range(40)]; d = {"chart": {"result": [{"meta": {"currency": "GBp", "gmtoffset": 0, "regularMarketPrice": 1234.0, "regularMarketTime": ts[-1] + 9000}, "timestamp": ts, "indicators": {"quote": [{"close": [1000.0 + i if i != 5 else None for i in range(40)], "volume": [100] * 40}]}}]}}
    k = A.hole_kurs(Netz({"chart/VOD.L": json.dumps(d)}), "VOD.L"); assert k["cur"] == "GBP" and k["c"][-1] == 12.34 and len(k["c"]) == 39 and k["d"] == sorted(k["d"]) and k["um"] > 0
    alt = {"kap": 100.0, "d": [10, 11, 12], "c": [200.0, 210.0, 220.0]}; neu = {"kt": 5, "cur": "USD", "um": 1e8, "d": [10, 11, 12, 13], "c": [100.0, 105.0, 110.0, 121.0]}          # Split 2:1 dazwischen
    assert abs(A.uebernimm_kurs(alt, neu, 9, {"USD": 1.1, "EUR": 1.0})["kap"] - 110.0) < 1e-9


def test_boersenzeiten():
    z = lambda *a: datetime(*a, tzinfo=timezone.utc).timestamp()
    assert A.schluss(0, z(2026, 12, 23, 16, 0)) == (True, z(2026, 12, 22, 21, 0)) and A.schluss(0, z(2026, 12, 26, 12, 0)) == (False, z(2026, 12, 25, 21, 0)) and A.schluss(1, z(2026, 12, 21, 7, 0)) == (False, z(2026, 12, 18, 16, 35)) and A.schluss(0, z(2026, 7, 1, 20, 30))[1] == z(2026, 7, 1, 20, 0)
    f = FIRMEN[0]; j = z(2026, 12, 23, 16, 0); assert A.faellige([f], {f.sym: {"ts": j - 3000}}, {f.sym}, j, 9)[0] == [f.sym] and A.faellige([f], {f.sym: {"ts": j - 3000}}, set(), j, 9)[0] == [] and A.faellige([f], {}, set(), j, 9)[0] == [f.sym] and A.faellige([f], {f.sym: {"weg": j - 100}}, set(), j, 9)[0] == []


def test_meldungen():
    rss = """<?xml version="1.0"?><rss xmlns:fn="http://x"><channel><item><title><![CDATA[JEFFERIES stuft Alpha AG auf 'Buy']]></title><link>https://www.finanznachrichten.de/a.htm</link><pubDate>Thu, 24 Dec 2026 12:54:00 GMT</pubDate><fn:isin>US67066G1040</fn:isin></item>
      <item><title>Alpha &amp; Beta: Neuer Auftrag</title><link>https://www.finanznachrichten.de/b.htm</link><pubDate>2026-12-25T08:00:00Z</pubDate><fn:isin>US67066G1040, DE0007164600</fn:isin></item><item><title>Fonds: Net Asset Value(s)</title><link>https://x.de/c</link><pubDate>2026-12-25T08:00:00Z</pubDate><fn:isin>US67066G1040</fn:isin></item><item><title>ohne Datum</title><link>https://x.de/d</link></item></channel></rss>"""
    L = A.hole_feed(Netz({"rss": rss}), "https://x/rss"); assert len(L) == 3 and L[1][1] == ["US67066G1040", "DE0007164600"] and L[1][2] == "Alpha & Beta: Neuer Auftrag"
    N, R, b = {}, {}, {"US67066G1040"}; assert A.ordne_meldungen(N, R, L, "Meldungen", b, JETZT) == 2 and A.ordne_meldungen(N, R, L, "Meldungen", b, JETZT) == 0 and A.ordne_meldungen(N, R, L, "Analysten", b, JETZT) == 1 and R["US67066G1040"][0][1:3] == ["Jefferies", 1] and set(N) == b
    assert [A.bankname(x) for x in ("DZ BANK", "BERNSTEIN RESEARCH", "RBC", "JPMORGAN")] == ["DZ Bank", "Bernstein Research", "RBC", "JPMorgan"] and not A.VERK.search("Hold") and A.KAUF.search("Outperform") and A.VERK.search("Underweight") and not A.KAUF.search("Underweight")
    A.ordne_meldungen(N, R, [], "Meldungen", b, JETZT + 200 * 86400); assert N == {} and R == {}


def test_sec():
    f = dict(form=["8-K", "4", "SCHEDULE 13D", "8-K", "8-K", "8-K", "8-K", "8-K"], filingDate=["2026-12-20"] * 8, acceptanceDateTime=["2026-12-20T21:10:00.000Z", "2026-12-19T21:10:00.000Z", "2026-12-18T21:10:00.000Z", "2026-10-28T20:10:00.000Z", "2026-07-29T20:10:00.000Z", "2026-04-29T20:10:00.000Z", "2026-01-28T21:10:00.000Z", "2025-10-29T20:10:00.000Z"],
             items=["4.02,9.01", "", "", "2.02,9.01", "2.02,9.01", "2.02", "2.02", "2.02"], accessionNumber=["0001-26-%06d" % i for i in range(8)], primaryDocument=["a.htm"] * 8)
    s = A.hole_sec(Netz({"CIK0000000042": json.dumps({"filings": {"recent": f}})}), 42, JETZT); assert len(s["z"]) == 5 and [m[2] for m in s["m"]] == [-1, 1, 0] and s["m"][0][3].endswith("/42/000126000000/a.htm")
    n = A.naechste_zahlen(s["z"], JETZT); assert datetime.fromtimestamp(n, timezone.utc).date().isoformat() == "2027-01-27", n
    d = [A._zeit("2026-10-%02dT00:00:00Z" % x) // 86400 for x in (26, 27, 28, 29, 30)]; assert A.reaktionen([A._zeit("2026-10-28T20:10:00Z")], d, [10, 10, 10, 11, 12]) == [[d[3], 10.0]] and A.reaktionen([A._zeit("2026-10-28T11:00:00Z")], d, [10, 10, 12, 11, 12]) == [[d[2], 20.0]]


def test_firmenzahlen():
    R = {}; e = lambda tag, w, v, c="42": R.setdefault(tag + "|" + w, {"d": {}})["d"].__setitem__(c, ["2026-09-30", v]); u, g = A.UMSATZ[0], A.GEWINN[0]
    e(u, "CY2026Q3", 1200); e(u, "CY2025Q3", 1000); e("Revenues", "CY2026Q3", 900); e(g, "CY2026Q3", -5); e(g, "CY2025Q3", 7); z = A.firmenzahlen(R, 42, JETZT); assert z["u"] == ["2026-09-30", 1200, 1000] and z["g"] == ["2026-09-30", -5, 7]
    for j, w in ((2026, 4000), (2025, 3000)): e(u, "CY%d" % j, w); [e(u, "CY%dQ%d" % (j, q), w / 5) for q in (1, 2, 3)]                       # viertes Quartal = Jahr minus drei Quartale
    maerz = datetime(2027, 3, 20, tzinfo=timezone.utc).timestamp(); z = A.firmenzahlen(R, 42, maerz); assert z["u"][1] == 1600 and z["u"][2] == 1200, z
    assert (u, "CY2026") in A.rahmen_liste(maerz) and len(A.rahmen_liste(JETZT)) == 16 and (u, "CY2026Q3") in A.rahmen_liste(JETZT)


def test_bilanz():
    zu = datetime(2026, 12, 23, 21, 30, tzinfo=timezone.utc).timestamp(); n = int(zu // 86400); K = {"S%d" % i: {"ts": zu, "kt": zu - 1800, "cur": "USD", "d": list(range(n - 70, n + 1)), "c": [100.0 + k for k in range(71)]} for i in range(60)}; L = {g: ["S%d" % i for i in range(9)] for g in "rnm"}; N = {s: s for s in K}; B = {"z": []}
    wert = A.durchschnitt(K, list(K)); assert A.bilanz_fort(B, N, L, K, wert, list(K), zu) == 15 and A.bilanz_fort(B, N, L, K, wert, list(K), zu) == 0 and B["z"][0]["p"] == 170.0
    for k in K.values(): k["d"] += list(range(n + 1, n + 45)); k["c"] += [187.0] * 44
    A.bilanz_fort(B, N, {g: [] for g in "rnm"}, K, wert, list(K), zu + 44 * 86400); assert B["z"][0]["e"] == [10.0, 10.0, None] and B["z"][0]["a"] == [10.0, 10.0, None] and B["z"][0]["j"] == 10.0
    alt = dict(K); [k.__setitem__("ts", 0) for k in K.values()]; assert A.bilanz_fort({"z": []}, N, L, alt, wert, list(K), zu) == 0                      # erst abrechnen, wenn die Kurse von heute da sind


VERBOTEN = re.compile(r"\bnan\b|None|undefined|\binf\b|jetzt kaufen|unbedingt kaufen|garantiert|—", re.I)


def test_ganzer_lauf_ohne_internet():
    with tempfile.TemporaryDirectory() as o:
        alt = A.CACHE; A.CACHE = Path(o) / "cache" / "a.json.gz"
        try:
            D, X, L, S = A.lauf(Path(o) / "p", jetzt=JETZT, netz=Netz()); D, X, L, S = A.lauf(Path(o) / "p", jetzt=JETZT + 300, netz=Netz())                 # zweiter Lauf aus dem Zwischenspeicher
        finally: A.CACHE = alt
        p = Path(o) / "p"; J = json.loads((p / "aktien.json").read_text(encoding="utf-8")); assert len(J["z"]) > 2200 and len({len(z) for z in J["z"]}) == 1 and len(J["se"]) == 11 and len(J["pruefung"]) == 9 and J["rueckblick"]["z"] and not re.search(r"NaN|Infinity", json.dumps(J))
        for m in (1, 2, 3):
            for g in "rnm": assert len(L[m, g, None]) > 60 and len(set(L[m, g, None])) == len(L[m, g, None])
        for s in random.Random(4).sample(sorted(X), 300) + L[1, "n", None][:20]:
            d = json.loads((p / "aktien" / (s + ".json")).read_text(encoding="utf-8")); assert len(d["c"]) <= 252 and len(d["d"]) == len(d["c"]) - 1 and max(d["c"]) == 9999 and all(len(q) == 3 and q[0].endswith((".", "!", ")")) for q in d["pro"] + d["con"]), s
            assert not VERBOTEN.search(d["wissen"]) and len(d["wissen"]) < 7000 and "# Fertige Antworten" in d["wissen"] and X[s]["f"].name in d["wissen"], (s, VERBOTEN.search(d["wissen"]))
        k = json.loads((p / "ki_aktien.json").read_text(encoding="utf-8")); assert not VERBOTEN.search(k["lage"]) and 4000 < len(k["lage"]) < 14000 and k["auftraege"]["fazit"]["anweisung"] and all(m["id"].startswith("@cf/") for m in k["modelle"]) and k["auftraege"]["fazit"]["modelle"][0]["opt"]["max_completion_tokens"] == 420
        h = (p / "aktien.html").read_text(encoding="utf-8"); assert not re.search(r"/\*(CSS|THREE|HAUS|FIRMA|APP|KI)\*/|__(BAU|SCHRIFT_TAFEL|SCHRIFT_TEXT)__", h) and h.count("<script>") == 5 and 'data-bau="' + J["bau"] in h


def test_wikipedia():
    seiten = lambda *l: Netz({"wikipedia": json.dumps({"query": {"pages": {str(i): {"index": i, "title": a, "extract": b, "fullurl": "https://de.wikipedia.org/wiki/X%d" % i} for i, (a, b) in enumerate(l)}}})})
    r = A.hole_wiki(seiten(("Lam Dong", "Lam Dong ist eine Provinz und hat ein Unternehmen dort in der Nähe."), ("Lam Research", "Lam Research ist ein US-amerikanisches Unternehmen, das Maschinen für die Chipindustrie baut.")), "Lam Research"); assert r and r[1].endswith("X1") and r[0].startswith("Lam Research ist")
    assert A.hole_wiki(seiten(("Box (Sport)", "Boxen ist eine Kampfsportart, bei der sich zwei Personen gegenüberstehen.")), "Box") is None and A.hole_wiki(Netz({"wikipedia": '{"batchcomplete":""}'}), "Box") is None and A.hole_wiki(seiten(("Alpha (Unternehmen)", "Alpha ist ein Konzern. " + "Wort " * 200)), "Alpha Inc")[0].endswith("…")


def test_trade_republic_abgleich():
    alle = {f.isin: f.name for f in FIRMEN if f.tr}; f = next(f for f in FIRMEN if f.tr and f.reg == 0 and f.isin.startswith("US")); w = dict(alle); del w[f.isin]; assert A.tr_abgleich(FIRMEN, alle).get(f.sym) is None and A.tr_abgleich(FIRMEN, w)[f.sym] == [f.isin, 0]
    w["US0000000019"] = f.name; assert A.tr_abgleich(FIRMEN, w)[f.sym] == ["US0000000019", 1]                   # neue ISIN, gleicher Name
    try: A.tr_abgleich(FIRMEN, dict(list(alle.items())[:500])); assert False
    except ValueError: pass


def test_abruf():
    """Gepackte Antworten, Pause nach einer Absage, Grund im Protokoll, alte Pausen verfallen nach einer Aenderung."""
    alt, roh = A.urllib.request.urlopen, b'{"a": 1}'; pack = zlib.compressobj(9, zlib.DEFLATED, -15)
    antworten = [("gzip", gzip.compress(roh)), ("deflate", zlib.compress(roh)), ("deflate", pack.compress(roh) + pack.flush()), ("", roh)]
    class R(io.BytesIO): headers = {}
    def gut(req, timeout=0): art, b = antworten.pop(0); r = R(b); r.headers = {"Content-Encoding": art} if art else {}; return r
    def absage(req, timeout=0): raise urllib.error.HTTPError("x", 403, "Forbidden", {}, io.BytesIO(b"<html><style>a{}</style><h1>Request Rate Threshold Exceeded</h1></html>"))
    try:
        n = A.Netz({}, 1000, 60); A.urllib.request.urlopen = gut; assert [n.hole("SEC", "https://x.invalid/") for _ in range(4)] == [roh] * 4
        A.urllib.request.urlopen = absage; aus = io.StringIO()
        for lauf in range(3):                                                                               # jede weitere Absage verlaengert die Pause: 20, 40, 60 Minuten
            n = A.Netz(n.p, n.p.get("SEC", 1000) + 1, 60)
            with contextlib.redirect_stdout(aus):
                try: n.hole("SEC", "https://x.invalid/"); assert False
                except urllib.error.HTTPError: pass
            assert n.p["SEC"] - n.jetzt == 1200 * (lauf + 1), n.p
            try: n.hole("SEC", "https://x.invalid/"); assert False
            except A.Pause: pass
        assert aus.getvalue().count("SEC sagt 403: Request Rate Threshold Exceeded") == 3, aus.getvalue()
        antworten.append(("", roh)); A.urllib.request.urlopen = gut; n = A.Netz(n.p, n.p["SEC"] + 1, 60); n.hole("SEC", "https://x.invalid/"); assert "SEC Absagen" not in n.p
    finally: A.urllib.request.urlopen = alt
    S = {"pause": {"SEC": 9e9}}; assert A.pausen(S) == {} and S["abruf"] and A.pausen({"pause": {"SEC": 5}, "abruf": S["abruf"]}) == {"SEC": 5}


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"): f(); print("ok ", n)
