"""Tests fuer aktien.py, aktien_quellen.py, aktien_tiefe.py und ki_aktien.py: python3 test_aktien.py (kein Internet noetig)."""
import contextlib, gzip, io, json, math, os, random, re, tempfile, urllib.error, zlib
from datetime import datetime, timezone
from pathlib import Path
import aktien as A
import aktien_quellen as Q
import aktien_tiefe as T
import ki_aktien as KA

JETZT = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc).timestamp()
FIRMEN, BRANCHEN, SEKTOREN, STAND, ANZAHL = A.lade_firmen(); Q.ATEM = 0


class Netz:
    """Statt des Internets: antwortet mit festen Texten, sonst mit einem Fehler."""
    def __init__(s, antworten=None): s.a, s.p, s.gut, s.schlecht, s.rufe = antworten or {}, {}, {}, {}, []
    def rest(s): return 60
    def hole(s, wer, url, kopf=None, timeout=0):
        s.rufe.append((wer, url))
        for k, v in s.a.items():
            if k in url: return v if isinstance(v, bytes) else (v if isinstance(v, str) else json.dumps(v)).encode("utf-8")
        raise urllib.error.URLError("kein Netz")


def test_firmenliste():
    assert len(FIRMEN) > 9000 and len({f.sym for f in FIRMEN}) == len(FIRMEN) and all(f.name and f.br < len(BRANCHEN) and f.sek < len(SEKTOREN) and f.reg in (0, 1, 2) for f in FIRMEN)
    assert sum(f.tr for f in FIRMEN) > 8500 and all(re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", f.isin) for f in FIRMEN if f.isin) and all(re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,17}", f.sym) for f in FIRMEN) and all(f.isin or f.fremd or f.sym == "ANT" for f in FIRMEN if f.tr)
    K = A.startkurse(FIRMEN, ANZAHL); assert len(K) > 3100 and all(k["c"][-1] > 0 and len(k["c"]) == len(k["d"]) for k in K.values()) and 100 < K["NVDA"]["c"][-1] < 400 and K["NVDA"]["u"] > 1e10
    da = {f.sym: f for f in FIRMEN}                                                                    # alles, was auf Devins Merkzettel stehen kann, muss es geben
    for s in "ANT IREN NBIS W1TB.DE AMD SOL-EUR NVDA VST TTMI XRP-EUR AAPL MSTR MSFT ORCL INTC GLW GOOGL EUNL.DE OD7F.DE 1810.HK RHM.DE AAOI".split(): assert s in da and da[s].tr, s
    assert da["EUNL.DE"].fremd and BRANCHEN[da["SOL-EUR"].br] == "Kryptowährung" and BRANCHEN[da["OD7F.DE"].br] == "Rohstoff" and not da["1810.HK"].fremd


def test_kennzahlen():
    c = [100 * 1.001 ** i * (1 + (0.01 if i % 2 else 0)) for i in range(300)]; k = T.kennzahlen(c); r = [c[i] / c[i - 1] - 1 for i in range(50, 300)]; m = sum(r) / 250; v = math.sqrt(sum((x - m) ** 2 for x in r) / 250)
    assert abs(k["v250"] - v) < 1e-12 and abs(k["a"] - (c[-22] / c[-251] - 1) / v) < 1e-9 and abs(k["b"] - (c[-22] / c[-127] - 1) / v) < 1e-9 and abs(k["r5"] - (c[-1] / c[-6] - 1)) < 1e-12 and abs(k["s200"] - (c[-1] / (sum(c[-200:]) / 200) - 1)) < 1e-12 and not k["klebt"]
    assert T.kennzahlen(c[:10]) is None and T.kennzahlen(c[:100])["a"] is None and T.kennzahlen(c[:200] + [150.0 + i * 0.001 for i in range(60)])["klebt"]
    c = [100.0] * 200 + [120.0] + [90.0] * 20 + [96.0] * 40; k = T.kennzahlen(c); assert abs(k["rueck"] + 0.25) < 1e-12 and abs(k["tief"] + 0.25) < 1e-12 and k["tiefi"] == 59 and abs(k["hoch"] + 0.2) < 1e-12 and k["wo"] == 2, k
    assert [T.groesse(x) for x in (300, 10, 5, 2, 0.5, 0.3, 0.1, 0, None, -3, -2, -1, -4, -5, -6)] == list("ggmmkkwwwggmkww")


def test_rangliste():
    z = lambda s, br, a, r5=0.0, m=9, v=.02, l=.1, reg=0, g="g": (s, br, reg, m, a, a, r5, v, l, g)
    Z = [z("S%02d" % i, i % 4, float(i)) for i in range(40)]; o = A.reihenfolge(Z, 63, "n"); assert o[:8] == ["S39", "S38", "S37", "S36", "S35", "S34", "S33", "S32"] and len(o) == 40
    o = A.reihenfolge([z("A%d" % i, 7, 90.0 + i) for i in range(6)] + Z, 126, "n"); assert [x for x in o[:10] if x[0] == "A"] == ["A5", "A4"], o[:10]                       # hoechstens zwei je Branche vorn
    schlecht = [z("KRYPTO", 9, 99, m=11), z("KLEBT", 9, 99, m=13), z("OHNETR", 9, 99, m=8), z("KLEIN", 9, 99, m=1), z("ALT", 9, 99, m=41), z("NEBEN", 9, 99, m=73), z("FONDS", 9, 99, m=137), z("ABWAERTS", 9, 99, l=-.1), z("WILD", 9, 99, v=.03), z("NEU", 9, None)]
    assert not set(A.reihenfolge(Z + schlecht, 21, "n")) & {x[0] for x in schlecht} and "WILD" in A.reihenfolge(Z + schlecht, 21, "m") and A.reihenfolge(Z[:5], 21, "n") == [] and A.reihenfolge(Z, 21, "n", 1) == []
    a = A.reihenfolge(Z[:-1] + [z("S39", 3, 39.0, r5=.2)], 42, "n"); assert a[0] != "S39" and A.reihenfolge(Z[:-1] + [z("S39", 3, 39.0, r5=.2)], 63, "n")[0] == "S39"          # frischer Sprung kostet Plaetze, aber nur bis zu 2 Monaten Haltedauer
    K = [z("K%02d" % i, i % 5, 50.0 + i, g="k") for i in range(12)]; assert A.reihenfolge(Z + K, 21, "n", None, "k")[0] == "K11" and len(A.reihenfolge(Z + K, 21, "n", None, "k")) == 12 and A.reihenfolge(Z + K, 21, "n", None, "m") == []


def test_kurse_und_split():
    t = 1766413800; ts = [t + i * 86400 for i in range(40)]; d = {"chart": {"result": [{"meta": {"currency": "GBp", "gmtoffset": 0, "regularMarketPrice": 1234.0, "regularMarketTime": ts[-1] + 9000}, "timestamp": ts, "events": {"dividends": {"1": {"amount": 50.0, "date": ts[10]}}}, "indicators": {"quote": [{"close": [1000.0 + i if i != 5 else None for i in range(40)], "volume": [100000] * 40}]}}]}}
    k = Q.hole_kurs(Netz({"chart/VOD.L": d}), "VOD.L"); assert k["cur"] == "GBP" and k["c"][-1] == 12.34 and len(k["c"]) == 39 and k["d"] == sorted(k["d"]) and k["um"] > 0 and k["dv"] == [[ts[10] // 86400, 0.5]]
    alt = {"kap": 100.0, "d": [10, 11, 12], "c": [200.0, 210.0, 220.0]}; neu = {"kt": 5, "cur": "USD", "um": 1e8, "d": [10, 11, 12, 13], "c": [100.0, 105.0, 110.0, 121.0]}          # Split 2:1 dazwischen
    assert abs(A.uebernimm_kurs(alt, neu, 9, {"USD": 1.1, "EUR": 1.0})["kap"] - 110.0) < 1e-9 and A.uebernimm_kurs(None, neu, 9, {"USD": 1.1, "EUR": 1.0}, -4)["kap"] == -4
    leer = {"chart": {"result": [{"meta": {"currency": "USD"}, "indicators": {"quote": [{}]}}]}}
    try: Q.hole_kurs(Netz({"chart/X": leer}), "X"); assert False
    except ValueError: pass


def test_boersenzeiten():
    z = lambda *a: datetime(*a, tzinfo=timezone.utc).timestamp()
    assert A.schluss("NY", z(2026, 12, 23, 16, 0)) == (True, z(2026, 12, 22, 21, 0)) and A.schluss("NY", z(2026, 12, 26, 12, 0)) == (False, z(2026, 12, 25, 21, 0)) and A.schluss("EU", z(2026, 12, 21, 7, 0)) == (False, z(2026, 12, 18, 16, 35)) and A.schluss("NY", z(2026, 7, 1, 20, 30))[1] == z(2026, 7, 1, 20, 0)
    assert A.schluss("TYO", z(2026, 12, 23, 7, 0))[1] == z(2026, 12, 23, 6, 30) and A.schluss("KRY", z(2026, 12, 27, 7, 0)) == (True, z(2026, 12, 27, 0, 0)) and {A.markt(s) for s in ("AAPL", "BF-B")} == {"NY"} and A.markt("SAP.DE") == "EU" and A.markt("X5R.F") == "DE" and A.markt("1810.HK") == "HK" and A.markt("BTC-EUR") == "KRY" and A.markt("SHOP.TO") == "NY"
    f = next(f for f in FIRMEN if f.sym == "NVDA"); j = z(2026, 12, 23, 16, 0); F = lambda k, w=(), t=j: A.faellige([f], {f.sym: {"dv": [], **k}} if k else {}, set(w), t, 9)[0]; assert F({"ts": j - 3000}, {f.sym}) == [f.sym] and F({"ts": j - 3000}) == [] and F(None) == [f.sym] and F({"weg": j - 100}) == []
    n = z(2026, 12, 23, 22, 0); assert F({"ts": n - 9000, "u": 5e7}, t=n) == [f.sym] and F({"ts": n - 9000, "u": 1e5}, t=n) == [] and F({"ts": n - 6 * 86400, "u": 1e5}, t=n) == [f.sym]                # kaum gehandelte Aktien nur alle paar Tage


def test_meldungen():
    rss = """<?xml version="1.0"?><rss xmlns:fn="http://x"><channel><item><title><![CDATA[JEFFERIES stuft Alpha AG auf 'Buy']]></title><link>https://www.finanznachrichten.de/a.htm</link><pubDate>Thu, 24 Dec 2026 12:54:00 GMT</pubDate><fn:isin>US67066G1040</fn:isin></item>
      <item><title>Alpha &amp; Beta: Neuer Auftrag</title><link>https://www.finanznachrichten.de/b.htm</link><pubDate>2026-12-25T08:00:00Z</pubDate><fn:isin>US67066G1040, DE0007164600</fn:isin></item><item><title>Fonds: Net Asset Value(s)</title><link>https://x.de/c</link><pubDate>2026-12-25T08:00:00Z</pubDate><fn:isin>US67066G1040</fn:isin></item></channel></rss>"""
    L = Q.hole_feed(Netz({"rss": rss}), "https://x/rss"); assert len(L) == 3 and L[1][1] == ["US67066G1040", "DE0007164600"] and L[1][2] == "Alpha & Beta: Neuer Auftrag"
    N, R, b = {}, {}, {"US67066G1040"}; assert Q.ordne_meldungen(N, R, L, "Meldungen", b, JETZT) == 2 and Q.ordne_meldungen(N, R, L, "Meldungen", b, JETZT) == 0 and Q.ordne_meldungen(N, R, L, "Analysten", b, JETZT) == 1 and R["US67066G1040"][0][1:4] == ["Jefferies", 1, "Buy"] and "DE0007164600" not in N
    assert [Q.bankname(x) for x in ("DZ BANK", "BERNSTEIN RESEARCH", "RBC", "JPMORGAN")] == ["DZ Bank", "Bernstein Research", "RBC", "JPMorgan"] and not Q.VERK.search("Hold") and Q.KAUF.search("Outperform")
    Q.ordne_meldungen(N, R, [], "Meldungen", b, JETZT + 200 * 86400); assert N == {} and R == {}
    y = {"news": [{"title": "Alpha  wins order", "publisher": "Reuters", "link": "https://finance.yahoo.com/a", "providerPublishTime": int(JETZT) - 50, "relatedTickers": ["ALP"]}, {"title": "Andere Firma", "link": "https://x.de", "providerPublishTime": 5, "relatedTickers": ["XYZ"]}, {"title": "ohne Link", "providerPublishTime": 5}]}
    assert Q.hole_meldungen(Netz({"search?q=ALP&": y}), "ALP") == [[int(JETZT) - 50, "Alpha wins order", "https://finance.yahoo.com/a", "Reuters"]]


def test_sec():
    f = dict(form=["8-K", "4", "SCHEDULE 13D", "8-K", "8-K", "8-K", "8-K", "8-K"], filingDate=["2026-12-20"] * 8, acceptanceDateTime=["2026-12-20T21:10:00.000Z", "2026-12-19T21:10:00.000Z", "2026-12-18T21:10:00.000Z", "2026-10-28T20:10:00.000Z", "2026-07-29T20:10:00.000Z", "2026-04-29T20:10:00.000Z", "2026-01-28T21:10:00.000Z", "2025-10-29T20:10:00.000Z"],
             items=["4.02,9.01", "", "", "2.02,9.01", "2.02,9.01", "2.02", "2.02", "2.02"], accessionNumber=["0001-26-%06d" % i for i in range(8)], primaryDocument=["a.htm"] * 8)
    s = Q.hole_sec(Netz({"CIK0000000042": {"filings": {"recent": f}}}), 42, JETZT); assert len(s["z"]) == 5 and [m[2] for m in s["m"]] == [-1, 1, 0] and s["m"][0][3].endswith("/42/000126000000/a.htm")
    n = Q.naechste_zahlen(s["z"], JETZT); assert datetime.fromtimestamp(n, timezone.utc).date().isoformat() == "2027-01-27", n
    d = [Q._zeit("2026-10-%02dT00:00:00Z" % x) // 86400 for x in (26, 27, 28, 29, 30)]; assert Q.reaktionen([Q._zeit("2026-10-28T20:10:00Z")], d, [10, 10, 10, 11, 12]) == [[d[3], 10.0]] and Q.reaktionen([Q._zeit("2026-10-28T11:10:00Z")], d, [10, 10, 11, 11, 12]) == [[d[2], 10.0]]
    alt = os.environ.pop("SEC_KONTAKT", None)                                                          # die Mail-Adresse kommt nur aus dem Geheimnis und nur in den Kopf fuer die SEC
    try:
        assert "noreply" in Q.ua_sec()["User-Agent"]; os.environ["SEC_KONTAKT"] = " test@beispiel.de "; assert Q.ua_sec()["User-Agent"] == "NecroBull test@beispiel.de"; os.environ["SEC_KONTAKT"] = "kaputt\nX: y"; assert "kaputt" not in Q.ua_sec()["User-Agent"]
        assert "@" not in Q.UA["User-Agent"] + Q.UA_WIKI["User-Agent"]
    finally:
        os.environ.pop("SEC_KONTAKT", None)
        if alt is not None: os.environ["SEC_KONTAKT"] = alt


def test_firmenzahlen_sec():
    R = {}; e = lambda tag, w, v, c="42": R.setdefault(tag + "|" + w, {"d": {}})["d"].__setitem__(c, ["2026-09-30", v]); u, g = Q.UMSATZ[0], Q.GEWINN[0]
    e(u, "CY2026Q3", 1200); e(u, "CY2025Q3", 1000); e("Revenues", "CY2026Q3", 900); e(g, "CY2026Q3", -5); e(g, "CY2025Q3", 7); z = Q.firmenzahlen(R, 42, JETZT); assert z["u"] == ["2026-09-30", 1200, 1000] and z["g"] == ["2026-09-30", -5, 7], z
    x = T.zahlen(None, {"EUR": 1.0, "USD": 1.25}, z); assert x["u"] == [960.0, 800.0] and x["uw"] == 20.0 and x["g"][0] == -4.0 and x["q"].endswith("SEC") and x["art"] == "q"
    for j, w in ((2026, 4000), (2025, 3000)): e(u, "CY%d" % j, w); [e(u, "CY%dQ%d" % (j, q), w / 5) for q in (1, 2, 3)]                       # viertes Quartal = Jahr minus drei Quartale
    maerz = datetime(2027, 3, 20, tzinfo=timezone.utc).timestamp(); z = Q.firmenzahlen(R, 42, maerz); assert z["u"][1] == 1600 and z["u"][2] == 1200, z
    R = {}; e(u, "CY2026Q3", 9); e(g, "CY2026Q3", 120); assert "u" not in Q.firmenzahlen(R, 42, JETZT)                                  # Bank: 9 Umsatz und 120 Gewinn kann nicht der ganze Umsatz sein
    e("Revenues", "CY2026Q3", 400); assert Q.firmenzahlen(R, 42, JETZT)["u"][1] == 400 and Q.firmenzahlen(R, 42, JETZT, True)["u"][1] == 400; e(u, "CY2026Q3", 500); assert Q.firmenzahlen(R, 42, JETZT, True)["u"][1] == 400
    assert (u, "CY2026") in Q.rahmen_liste(maerz) and len(Q.rahmen_liste(JETZT)) == 16 and (u, "CY2026Q3") in Q.rahmen_liste(JETZT)


def test_firmenzahlen_yahoo():
    p = lambda art, L, w="GBP", feld="reportedValue": {"meta": {"type": [art]}, "timestamp": [1], art: [None if b is None else {"asOfDate": a, "currencyCode": w, feld: {"raw": b}} for a, b in L]}
    q = ["2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"]; W = [80, 100, 105, 110, 120, 150]; netz = lambda *E: Netz({"timeseries/ABC.L": {"timeseries": {"result": list(E)}}})
    E = [p("quarterlyNetIncome", zip(q, [8, 10, 9, 11, 12, 18])), p("quarterlyFreeCashFlow", zip(q, [1, 1, 5, 5, 5, 5])), p("quarterlyTotalDebt", [(q[-1], 40)]), p("quarterlyStockholdersEquity", [(q[-1], 100)]), p("quarterlyOrdinarySharesNumber", [(q[1], 100), (q[-1], 110)]), {"meta": {"type": ["annualNetIncome"]}}]
    leer = {"meta": {"type": ["quarterlyTotalRevenue"]}}; code = p("EQ2CG_3M", zip(q, W), "GBP", "restatedValue"); op = p("quarterlyOperatingRevenue", zip(q, [x - 1 for x in W]))
    z = Q.hole_zahlen(netz(leer, code, op, *E), "ABC.L", JETZT); assert z["v"] == Q.FASSUNG and z["w"] == "GBP" and z["u"][-1] == ["2026-09-30", 150.0] and "jg" not in z and "ju" not in z, z                   # Umsatz unter dem neuen Namen
    assert Q.hole_zahlen(netz(leer, op, *E), "ABC.L", JETZT)["u"][-1][1] == 149.0 and Q.hole_zahlen(netz(p("quarterlyTotalRevenue", zip(q, W)), op, *E), "ABC.L", JETZT)["u"][-1][1] == 150.0                 # notfalls der alte oder OperatingRevenue
    assert Q.hole_zahlen(netz(p("quarterlyTotalRevenue", list(zip(q, W))[:4]), code, *E), "ABC.L", JETZT)["u"][-1][0] == "2026-09-30" and "u" not in Q.hole_zahlen(netz(leer, *E), "ABC.L", JETZT)
    x = T.zahlen(z, {"EUR": 1.0, "USD": 1.2, "GBP": 0.8}, None, ([[20700, 0.2], [20000, 9.0]], 20813, 10.0), 1250.0); assert x["u"] == [187.5, 125.0] and x["uw"] == 50.0 and x["uw0"] == 50.0 and x["marge"] == 12.0 and x["f"] == 25.0 and x["schuld"] == 50.0 and x["mehr"] == 10.0 and x["div"] == 2.0 and x["bis"] == "2026-09-30", x
    assert x["kgv"] == 20.0 and x["kuv"] == round(1250 / (485 / .8), 2) and x["kbv"] == 10.0                                             # Bewertung: 1.250 durch 50 Gewinn, 485 Umsatz und 100 eigenes Geld (in Pfund)
    n = T.zahlen(z, {"EUR": 1.0, "USD": 1.25, "GBP": 0.8}, {"u": ["2026-12-31", 250, 200], "g": ["2026-12-31", 25, 20]}, None, None); assert n["bis"] == "2026-12-31" and n["u"] == [200.0, 160.0] and "SEC und Yahoo" in n["q"] and n["schuld"] == 50.0 and "div" not in n and "kgv" not in n, n          # die Boersenaufsicht ist ein Quartal weiter
    assert T.zahlen(z, {"EUR": 1.0, "USD": 1.25, "GBP": 0.8}, {"u": ["2026-09-30", 1, 1], "g": ["2026-09-30", 1, 1]})["q"] == "Yahoo Finance" and T.zahlen({}, {"EUR": 1.0, "USD": 1.2}, None, ([], 20813, 10.0)) == {"div": 0.0}
    h = T.zahlen({"w": "EUR", "u": [["2025-06-30", 100], ["2025-12-31", 90], ["2026-06-30", 80]]}, {"EUR": 1.0, "USD": 1.2}); assert h["art"] == "h" and h["uw"] == -20.0 and T.wannz(h) == "im Halbjahr bis Ende Juni"
    j = T.zahlen({"w": "XXX", "ju": [["2024-12-31", 100], ["2025-12-31", 130]]}, {"EUR": 1.0, "USD": 1.2}); assert "u" not in j and j["uw"] == 30.0 and j["art"] == "j"            # Waehrung unbekannt: nur Prozente
    assert T.zahlen({}, {"EUR": 1.0, "USD": 1.2}) == {}


def test_neue_aktien():
    alle = {f.isin: f.name for f in FIRMEN if f.tr and f.isin}; alle.update({"DE000A426PD9": "FIT GROUP", "IE00ZZZZZZZ1": "MSCI World USD (Acc)", "US0000000027": "Nagelneu Inc"}); ab = Q.tr_abgleich(FIRMEN, alle); assert len(ab) < 30 and all(not f.fremd or f.sym not in ab for f in FIRMEN)
    k = Q.tr_kandidaten(FIRMEN, alle, ab); assert set(k) == {"DE000A426PD9", "US0000000027"}, k
    n = Netz({"q=US0000000027": {"quotes": [{"symbol": "NEUX.F", "quoteType": "EQUITY", "exchange": "FRA"}, {"symbol": "NEUX", "quoteType": "EQUITY", "exchange": "NMS", "sector": "Technology", "industry": "Software—Infrastructure"}, {"symbol": "ABC", "quoteType": "ETF", "exchange": "NMS"}]}, "q=DE000A426PD9": {"quotes": []}})
    r = Q.hole_kuerzel(n, "US0000000027"); assert r["sym"] == "NEUX"; z = A.neue_firma("US0000000027", "Nagelneu Inc", r, BRANCHEN, SEKTOREN); f = A.Firma(z); assert BRANCHEN[f.br] == "Software" and SEKTOREN[f.sek] == "Technik" and f.tr and f.reg == 0 and f.land == "USA" and Q.hole_kuerzel(n, "DE000A426PD9") == {}
    f = next(f for f in FIRMEN if f.tr and f.reg == 0 and f.isin.startswith("US") and not f.neben); w = dict(alle); del w[f.isin]; assert Q.tr_abgleich(FIRMEN, w)[f.sym] == [f.isin, 0]
    w["US0000000019"] = f.name; assert Q.tr_abgleich(FIRMEN, w)[f.sym] == ["US0000000019", 1]                   # neue ISIN, gleicher Name
    try: Q.tr_abgleich(FIRMEN, dict(list(alle.items())[:500])); assert False
    except ValueError: pass


def test_boersenwert():
    f = lambda **k: type("F", (), {**dict(sym="ABC", markt="NY", isin="US0000000001", land="USA", kap0=None), **k})(); fx = {"EUR": 1.0, "USD": 1.25}; k = {"c": [50.0], "cur": "USD", "kap": 10.0}; r = {"n": [["2026-06-30", 2e8], ["2026-09-30", 2.2e8]]}
    assert A.boersenwert(f(), k, r, fx) == 11.0 and A.boersenwert(f(), {**k, "kap": 1.0}, r, fx) is None and A.boersenwert(f(land="China"), k, r, fx) is None and A.boersenwert(f(), k, {}, fx) is None          # passt nicht, ADR, keine Aktienzahl
    g = f(sym="ABC.DE", markt="EU", isin="DE0000000001", land="Deutschland"); e = {"c": [40.0], "cur": "EUR"}; assert A.boersenwert(g, {**e, "kap": -2}, r, fx) == 11.0 and A.boersenwert(g, {**e, "kap": -4}, r, fx) is None and A.boersenwert(g, {**e, "kap": None}, r, fx) == 11.0


def test_alte_kurse_nicht_in_der_rangliste():
    F = [f for f in FIRMEN if f.reg == 0 and f.tr and f.markt == "NY" and not (f.neben or f.fremd or f.krypto) and f.kap0 and f.kap0 > 5][:30]; n = int(JETZT // 86400) - 1; K = {}
    for i, f in enumerate(F): K[f.sym] = {"ts": JETZT, "kt": n * 86400 + 75600, "cur": "USD", "kap": f.kap0, "u": 5e7, "dv": [], "d": list(range(n - 299, n + 1)), "c": [100 * 1.0005 ** (j * (1 + i / 9)) * (1.02 if j % 2 else 1) for j in range(300)]}
    alt = F[-1].sym; K[alt]["kt"] -= 8 * 86400; X, Z, _, _ = A.werte_aus({"k": K, "fx": {"EUR": 1.0, "USD": 1.25}}, F, BRANCHEN, SEKTOREN, JETZT); assert X[alt]["m"] & A.ALT and not X[F[0].sym]["m"] & A.ALT
    L = A.reihenfolge(Z, 21, "m"); assert len(L) == 29 and alt not in L
    k = {f.sym: {"ts": JETZT - 3600, "u": 1e6, "dv": []} for f in F}; del k[F[3].sym]["dv"]; k[F[4].sym] = {}; assert A.faellige(F, k, set(), JETZT, 9)[0] == [F[4].sym, F[3].sym]          # erst ohne Kurs, dann ohne Dividenden


def test_meldungen_passen():
    for ti, na, sy, ja in (("Travelers (TRV) Stock Could Be 48% Undervalued", "Travelers Companies", "TRV", 1), ("Inflation Added $3,700 To A $100,000 Budget", "Marathon Petroleum", "MPC", 0), ("Can RGA's Portfolio Sustain Earnings?", "Reinsurance Group of America", "RGA", 1), ("Rheinmetall erhält Großauftrag", "Rheinmetall", "RHM.DE", 1), ("American Airlines hebt Prognose an", "American Express", "AXP", 0), ("AI stocks to watch", "C3.ai", "AI", 0), ("C3.ai (NYSE: AI) rises", "C3.ai", "AI", 1), ("Apples neues iPhone", "Apple", "AAPL", 1)): assert Q.passt(ti, na, sy) == bool(ja), ti
    n = lambda ti, zu: {"title": ti, "link": "https://finance.yahoo.com/x", "providerPublishTime": 5, "publisher": "Zacks", "relatedTickers": zu}; netz = Netz({"search?q=MPC": {"news": [n("Marathon Petroleum raises outlook", ["MPC", "A", "B", "C"]), n("Ten stocks to watch", ["A", "B", "C", "MPC"]), n("Refiner beats estimates", ["MPC"]), n("Best Momentum Stocks to Buy for December 14th", ["MPC"])]}})
    assert [q[1] for q in Q.hole_meldungen(netz, "MPC", "Marathon Petroleum")] == ["Marathon Petroleum raises outlook", "Refiner beats estimates"]
    m = [[900, "Quartalsbericht", 0, "a"], [500, "Quartalsbericht kommt zu spät", -1, "b"], [400, "Hackerangriff gemeldet", -1, "c"]]; assert [q[2] for q in Q.pflicht(m)] == [0, 0, -1] and "inzwischen da" in Q.pflicht(m)[1][1] and Q.pflicht(m[1:])[0][2] == -1 and Q.pflicht(None) == []


def test_ganze_saetze():
    a = "Die Nvidia Corporation ist ein Hersteller von Grafikprozessoren (GPUs) für Computer."; assert Q.ganze_saetze(a + " Der Hauptsitz liegt in Santa Clara, d.") == a and Q.ganze_saetze(a + " Der Sitz liegt in Santa Clara, d. h. in Kalifornien.") == a + " Der Sitz liegt in Santa Clara, d. h. in Kalifornien."
    b = "Apple Inc. ist ein Entwickler von Computern und Telefonen. Gegründet wurde die Firma am 1. April 1976 in Los Altos."; assert Q.ganze_saetze(b) == b and Q.ganze_saetze("Wort " * 200).endswith(" …") and len(Q.ganze_saetze("Ein Satz mit Text. " * 60)) <= 460


def test_erfahrung():
    E = T.lade_erfahrung(A.FEST); assert E["tage"] == list(T.TAGE) and len(E["t"]) == 4 and all(len(E["t"][g][v]) == 7 and len(E["t"][g][v][t]) == 15 for g in range(4) for v in range(3) for t in range(7))
    a, b = T.erfahrung(E, .95, .95, .02, "g"), T.erfahrung(E, .95, .95, .04, "g"); assert all(x[0] < x[1] < x[2] < x[3] < x[4] and 25 < x[5] < 80 and x[6] > 0 for x in a + b) and b[3][0] < a[3][0] and a[14][0] < a[0][0] and T.erfahrung(E, None, None, .02, "g") is None and T.erfahrung(E, 0, 0, .02, "w") and T.erfahrung(E, 1, 1, .02, "k")
    s = T.schwankband(.03); assert s[3][0] < 0 < s[3][4] and s[3][5] is None
    P = json.loads((A.FEST / "pruefung.json").read_text(encoding="utf-8")); assert P["tage"] == list(T.TAGE) and all(len(P["t"][g][m]) == 15 for g in "agmk" for m in "rnm") and all(len(P["raenge"][m]) == 15 and len(P["jahre"][m]) == 15 for m in "rnm")


def test_bilanz():
    zu = datetime(2026, 12, 23, 21, 30, tzinfo=timezone.utc).timestamp(); n = int(zu // 86400); K = {"S%d" % i: {"ts": zu, "kt": zu - 1800, "cur": "USD", "d": list(range(n - 70, n + 1)), "c": [100.0 + j for j in range(71)]} for i in range(60)}; N = {s: s for s in K}; B = {"z": []}; L = {(r, g): list(K)[i * 5:i * 5 + 9] for i, (r, g) in enumerate((r, g) for r in "kl" for g in "rnm")}
    wert = A.durchschnitt(K, list(K)); assert A.bilanz_fort(B, N, L, K, wert, list(K), zu) == 30 and A.bilanz_fort(B, N, L, K, wert, list(K), zu) == 0 and B["z"][0]["p"] == 170.0 and B["z"][0]["r"] == "k"
    for k in K.values(): k["d"] += list(range(n + 1, n + 70)); k["c"] += [187.0] * 69
    leer = {k: [] for k in L}; A.bilanz_fort(B, N, leer, K, wert, list(K), zu + 44 * 86400); x, y = B["z"][0], next(z for z in B["z"] if z["r"] == "l"); assert set(x["e"]) == {"5", "10", "15", "21", "42"} and x["e"]["21"] == [10.0, 10.0] and x["j"] == 10.0 and set(y["e"]) == {"63"}, (x, y)
    alt = dict(K); [k.__setitem__("ts", 0) for k in K.values()]; assert A.bilanz_fort({"z": []}, N, L, alt, wert, list(K), zu) == 0                      # erst abrechnen, wenn die Kurse von heute da sind
    A_ = A.bilanz_alt({"z": [{"s": "X", "e": [1.5, None, None], "a": [0.5, None, None]}]}); assert A_["z"][0]["e"] == {"21": [1.5, 0.5]} and A_["z"][0]["r"] == "k"


VERBOTEN = re.compile(r"(?<![A-Za-z.])nan(?![A-Za-z])|\bNone\b|undefined|jetzt kaufen|unbedingt kaufen|garantiert|—")


def test_ganzer_lauf_ohne_internet():
    with tempfile.TemporaryDirectory() as o:
        alt = A.CACHE; A.CACHE = Path(o) / "cache" / "a.json.gz"
        try:
            with contextlib.redirect_stdout(io.StringIO()): D, X, L, S = A.lauf(Path(o) / "p", jetzt=JETZT, netz=Netz()); D, X, L, S = A.lauf(Path(o) / "p", jetzt=JETZT + 300, netz=Netz())                 # zweiter Lauf aus dem Zwischenspeicher
        finally: A.CACHE = alt
        p = Path(o) / "p"; J = json.loads((p / "aktien.json").read_text(encoding="utf-8")); H = json.loads((p / "aktien_mehr.json").read_text(encoding="utf-8")); t = json.loads((p / "aktien_test.json").read_text(encoding="utf-8"))
        assert len(J["w"]) == len(J["sp"]) == len(H["w"]) and len({len(w) for w in J["w"]}) == 1 and len({len(w) for w in H["w"]}) == 1 and len(J["w"][0]) > 1800 and J["anz"]["alle"] == len(J["w"][0]) + len(H["w"][0]) == len(FIRMEN) and len(J["se"]) == 11 and set(t) == {"pruefung", "rueckblick"} and (p / "aktien.json").stat().st_size < 900000
        assert not set(J["w"][0]) & set(H["w"][0]) and "1810.HK" in H["w"][0]                                                                       # ohne Kurs stehen sie trotzdem auf der Liste
        for r in "kl":
            for g in "rnm": assert len(L[r, g]) > 60 and len(set(L[r, g])) == len(L[r, g])
        for s in random.Random(4).sample(sorted(X), 300) + L["k", "n"][:20]:
            d = json.loads((p / "aktien" / (s + ".json")).read_text(encoding="utf-8")); assert len(d["c"]) <= 252 and len(d["d"]) == len(d["c"]) - 1 and max(d["c"]) == 9999 and all(len(q) == 3 and q[0] for q in d["pro"] + d["con"]) and len(d["pro"]) == d["zahl"]["gut"] and len(d["con"]) == d["zahl"]["schlecht"] and d["zahl"]["n"] >= 20 and len(d["noten"]) == 6 and (d["erf"] is None or len(d["erf"]) == 15), s
            assert not VERBOTEN.search(d["wissen"]) and 700 < len(d["wissen"]) < 9000 and X[s]["f"].name in d["wissen"], (s, VERBOTEN.search(d["wissen"]))
        k = json.loads((p / "ki_aktien.json").read_text(encoding="utf-8")); assert not VERBOTEN.search(k["lage"]) and 4000 < len(k["lage"]) < 16000 and k["auftraege"]["fazit"]["anweisung"] and all(m["id"].startswith("@cf/") for m in k["modelle"]) and k["modelle"][0]["opt"]["chat_template_kwargs"]["enable_thinking"] == [] and k["modelle"][1]["opt"]["chat_template_kwargs"]["enable_thinking"] is False
        assert J["kiab"] == int(JETZT) and k["tief"]["gilt"] == 1200                                                                                # neue Anweisungen: aeltere Pruefungen gelten nicht mehr
        for s in random.Random(8).sample(sorted(X), 400) + L["k", "n"][:10]:                                                                      # Die KI bekommt zu jeder Aktie ein klares Urteil und Antworten, die nicht ausweichen
            w = json.loads((p / "aktien" / (s + ".json")).read_text(encoding="utf-8"))["wissen"]; e = w[w.index("# Einschätzung der Seite zu "):].split("# Weiteres zu")[0]; f = dict(re.findall(r"Frage: (.*)\nAntwort: (.*)", e)); vorn = any(s in l[:int(.12 * len(l))] for l in (L["k", "n"], L["l", "n"]))
            assert "Urteil: " in e and len(f) >= 3 and "nicht für dich entscheiden" not in w and max(map(len, f.values())) < 900 and all(v[0].isalnum() for v in f.values()), (s, f); kauf = next(v for q, v in f.items() if q.startswith("Soll ich ")); assert "entscheidest du selbst" in kauf and not re.search(r"None|  |\.\.", kauf), (s, kauf)
            if not X[s]["fremd"]: assert ("Warum schlägt die Seite" in e) or not vorn, (s, e[:900]); assert sum(q.startswith(("Warum", "Was ist deine Meinung")) for q in f) == 2, (s, list(f))
        ids = [s["id"] for g in k["tief"]["schritte"] for s in g]; assert ids == ["zahlen", "meldungen", "chancen", "risiken", "leitung"] and set(k["tief"]["klassen"]) == {"kurz", "mittel", "lang"} and "{ZAHLEN}" in k["tief"]["nochmal"]
        q = json.loads((p / "ki_plan.json").read_text(encoding="utf-8"))["l"]; assert 20 <= len(q) <= 60 and all((p / "aktien" / (s + ".json")).exists() and w in k["tief"]["klassen"] for s, w in q) and q[0] == [L["k", "n"][0], "mittel"]
        h = (p / "aktien.html").read_text(encoding="utf-8"); assert not re.search(r"/\*(CSS|HANDY|THREE|HAUS|FIRMA|APP|KI)\*/|__(BAU|SCHRIFT_TAFEL|SCHRIFT_TEXT)__", h) and h.count("<script>") == 6 and 'data-bau="%s"' % D["bau"] in h


def test_kaputte_aktie_stoert_die_anderen_nicht():
    """Eine einzige Aktie mit irren Kursen hat am 26.12.2026 den ganzen Lauf umgeworfen und den gesammelten Stand geloescht."""
    assert T.erfahrung(T.lade_erfahrung(A.FEST), .9, .9, 5.0, "k") is None and T.schwankband(9.0) is None and max(z[4] for z in T.schwankband(0.29)) <= 1100
    with tempfile.TemporaryDirectory() as o:
        alt = A.CACHE; A.CACHE = Path(o) / "cache" / "a.json.gz"; p = Path(o) / "p"
        try:
            with contextlib.redirect_stdout(io.StringIO()): D, X, L, S = A.lauf(p, jetzt=JETZT, netz=Netz())
            s = [q for q in L["k", "n"][:80]]; wild, nan, null, zahl = s[3], s[9], s[14], s[20]; n = len(S["k"][wild]["c"])
            S["k"][wild]["c"] = [0.0001 if i % 2 else 900.0 for i in range(n)]; S["k"][nan]["c"][-3] = float("nan"); S["k"][null]["c"][-1] = 0.0; S["fz"] = {zahl: {"ts": 1, "v": 1, "u": "kaputt"}}; A.sichere(S)
            aus = io.StringIO()
            with contextlib.redirect_stdout(aus): D, X, L2, S = A.lauf(p, jetzt=JETZT + 300, netz=Netz())
            t = aus.getvalue(); assert "FEHLER bei einzelnen Aktien" in t and nan in S["krank"] and null in S["krank"] and zahl in S["krank"] and wild not in S["krank"], t[:900]
            assert len(X) > 3000 and nan not in X and wild in X and wild not in L2["k", "n"][:100] and s[0] in X
            for q in ("aktien.json", "aktien_mehr.json", "aktien/%s.json" % wild, "aktien/%s.json" % s[0], "ki_aktien.json"): json.loads((p / q).read_text(encoding="utf-8"), parse_constant=lambda c: 1 / 0)          # kein NaN, daran scheitert der Browser
            with contextlib.redirect_stdout(io.StringIO()): D, X, L3, S = A.lauf(p, jetzt=JETZT + 4 * A.TAG, netz=Netz())
            assert nan in S["krank"] and S["krank"][nan] > JETZT + 3 * A.TAG                                          # nach 3 Tagen ein neuer Versuch
            # Notfall: Rechnen geht gar nicht. Der gesammelte Stand bleibt, wie er war
            v = A.CACHE.read_bytes(); w, NT = A.werte_aus, A.Netz; A.werte_aus = lambda *a: 1 / 0; A.Netz = lambda *a: Netz(); aus = io.StringIO()
            try:
                with contextlib.redirect_stdout(aus): A.start(Path(o) / "q")
            finally: A.werte_aus, A.Netz = w, NT
            assert A.CACHE.read_bytes() == v and (Path(o) / "q" / "aktien.html").exists() and aus.getvalue().count("FEHLER") == 3 and not list(A.CACHE.parent.glob("*.neu")), aus.getvalue()[:400]
            mal = [0]; A.Netz = lambda *a: Netz()
            def einmal(*a): mal[0] += 1; return w(*a) if mal[0] > 1 else 1 / 0
            A.werte_aus = einmal
            try:
                with contextlib.redirect_stdout(io.StringIO()): r = A.start(Path(o) / "r")
            finally: A.werte_aus, A.Netz = w, NT
            assert len(r[1]) > 3000 and A.CACHE.read_bytes() == v and (Path(o) / "r" / "aktien.json").exists()                          # zweiter Versuch: der letzte gute Stand
        finally: A.CACHE = alt


def test_ganze_saetze_aus_stichworten():
    for q, soll in (("Kein Aufwärtstrend: \u221244 % in 12 Monaten.", "In 12 Monaten hat sie 44 % verloren."), ("Die Firma wächst: 20,6 Mrd. € Umsatz im Quartal bis Ende November, +38 % zum Vorjahr.", "Der Umsatz ist im Quartal bis Ende November um 38 % auf 20,6 Mrd. € gewachsen."),
                    ("Der Gewinn sinkt: 85 Mio. € im Quartal bis Ende September, \u221220 % zum Vorjahr.", "Der Gewinn ist im Quartal bis Ende September um 20 % auf 85 Mio. € gesunken."), ("Teurer als die Branche: Du zahlst das 60-Fache des Jahresgewinns, üblich ist das 30-Fache.", "Sie ist teurer als ihre Branche: Du zahlst das 60-Fache des Jahresgewinns, üblich ist das 30-Fache."),
                    ("Der Kurs liegt 19 % unter seinem Schnitt der letzten 200 Tage. Der große Trend zeigt nach unten.", "Der Kurs liegt 19 % unter seinem Schnitt der letzten 200 Tage, der große Trend zeigt also nach unten."), ("Etwas Unbekanntes", "Etwas Unbekanntes.")):
        assert KA.rede(q) == soll, (KA.rede(q), soll); assert set(re.findall(r"\d+", soll)) <= set(re.findall(r"\d+", q))
    con = T.sortiert([["Risiko", -1, "Der Kurs läuft in Dollar. Wird der Euro stärker, verlierst du beim Umrechnen.", 0, 1], ["Trend", -1, "Kein Aufwärtstrend: \u221239 % in 12 Monaten.", 1, 1], ["Trend", -1, "Der Kurs liegt 19 % unter seinem Schnitt der letzten 200 Tage. Der große Trend zeigt nach unten.", 1, 1], ["Zahlen", -1, "Hohe Schulden: 146 Mrd. €, das ist das 2,3-Fache des eigenen Geldes.", 0, 1]], -1)
    assert [q[0][:14] for q in con] == ["Der Kurs liegt", "Kein Aufwärtst", "Hohe Schulden:", "Der Kurs läuft"] and [q[0][:14] for q in T.die_besten(con, -1)] == ["Der Kurs liegt", "Hohe Schulden:"]


def test_pruefpunkte():
    c = [50 * 1.0015 ** i for i in range(280)]; z = T.kennzahlen(c); f = A.Firma(["TST", "Test", "US0000000019", 0, "USA", 61, 9, 5.0, 0, 1]); V = {"v": [], "w": [], "m": [], "br": {61: {"kgv": 20.0, "marge": 10.0}}, "markt": .05}
    x = dict(f=f, z=z, k={"d": list(range(20000, 20280)), "c": c, "u": 5e7}, kap=5.0, gr="m", cur="USD", eur=90.0, fremd=False, pa=.95, pb=.9, branche=(.2, 9, "Software"), news=[[int(JETZT), "t", "u", "q"]], sec={"m": []}, ana=[[JETZT - 86400, "UBS", 1, "Buy", "u"]], reakt=[[int(JETZT // 86400) - 20, 7.0]], naechste=JETZT + 40 * 86400,
             zahlen={"bis": "2026-09-30", "art": "q", "u": [2e8, 1.5e8], "uw": 33.3, "uw0": 10.0, "g": [3e7, 1e7], "gw": 200.0, "marge": 15.0, "f": 5e8, "schuld": 1e7, "kasse": 9e7, "eigen": 5e8, "mehr": 8.0, "kgv": 12.0})
    P = T.pruefe(x, JETZT, V, 1.2); tx = {s: " ".join(p[2] for p in P if p[1] == s) for s in (1, 0, -1)}; assert all(w in tx[1] for w in ("Starker Aufwärtstrend", "Trend lebt noch", "Die Firma wächst", "Wachstum wird schneller", "Gewinn steigt", "Mehr Geld auf dem Konto", "Günstiger als die Branche", "kamen gut an", "raten zum Kauf")), tx[1]
    assert "8 % mehr Aktien" in tx[-1] and "Quartalszahlen kommen etwa am 4. Februar" in tx[-1] and "Dollar" in tx[-1] and next(p for p in P if "Quartalszahlen kommen" in p[2])[4] == 40; x["pruef"] = P; n = {a: b for a, b, _ in T.noten(x, V)}; assert n["Trend"] in (92, 93) and n["Preis"] > 60 and n["Stimmung"] > 60 and n["Wachstum"] is None
    x.update(fremd=True, zahlen={}, naechste=None); P = T.pruefe(x, JETZT, V, 1.2); assert len(P) >= 9 and not any("Branche" in p[2] or "Umsatz" in p[2] for p in P)


def test_nachschlagen():
    import ki_aktien as K
    W = K.woerter({"br": [["Chips", 0, 0, 0.3], ["Banken", 0, 0, 0.2], ["Autos", 0, 0, 0.1], ["Medien", 0, 0, 0.05], ["Pharma", 0, 0, 0.0], ["Wasser", 0, 0, -0.1], ["Immobilien", 0, 0, -0.2]], "markt": 0.05})
    assert len(W) == len(K.WOERTER) + 1 and len({w[0] for w in W}) == len(W) and K.woerter({"br": [], "markt": 0}) == K.WOERTER
    for f, a, o in W: assert f and a.endswith((".", "!", "“")) and o in K.MODULE and "  " not in a and len(a) < 480 and "Gedanken" not in a, f
    a = W[-1][1]; assert "Chips (+30 %)" in a and "Immobilien (−20 %)" in a and "+5 %" in a, a


def test_wikipedia():
    seiten = lambda *l: Netz({"wikipedia": {"query": {"pages": {str(i): {"index": i, "title": a, "extract": b, "fullurl": "https://de.wikipedia.org/wiki/X%d" % i} for i, (a, b) in enumerate(l)}}}})
    r = Q.hole_wiki(seiten(("Lam Dong", "Lam Dong ist eine Provinz und hat ein Unternehmen dort in der Nähe."), ("Lam Research", "Lam Research ist ein US-amerikanisches Unternehmen, das Maschinen für die Chipherstellung baut.")), "Lam Research"); assert r and r[0].startswith("Lam Research ist") and r[1].endswith("X1")
    assert Q.hole_wiki(seiten(("Box (Sport)", "Boxen ist eine Kampfsportart, bei der sich zwei Personen gegenüberstehen.")), "Box") is None and Q.hole_wiki(Netz({"wikipedia": '{"batchcomplete":""}'}), "Box") is None


def test_abruf():
    """Gepackte Antworten, Pause nach einer Absage, Grund im Protokoll (ohne Mail-Adresse), alte Pausen verfallen nach einer Aenderung."""
    alt, roh = Q.urllib.request.urlopen, b'{"a": 1}'; pack = zlib.compressobj(9, zlib.DEFLATED, -15)
    antworten = [("gzip", gzip.compress(roh)), ("deflate", zlib.compress(roh)), ("deflate", pack.compress(roh) + pack.flush()), ("", roh)]
    class R(io.BytesIO): headers = {}
    def gut(req, timeout=0): art, b = antworten.pop(0); r = R(b); r.headers = {"Content-Encoding": art} if art else {}; return r
    def absage(req, timeout=0): raise urllib.error.HTTPError("x", 403, "Forbidden", {}, io.BytesIO(b"<html><style>a{}</style><h1>Request Rate Threshold Exceeded</h1> geheim@beispiel.de</html>"))
    try:
        n = Q.Netz({}, 1000, 60); Q.urllib.request.urlopen = gut; assert [n.hole("SEC", "https://x.invalid/") for _ in range(4)] == [roh] * 4
        Q.urllib.request.urlopen = absage; aus = io.StringIO()
        for lauf in range(3):                                                                               # jede weitere Absage verlaengert die Pause: 20, 40, 60 Minuten
            n = Q.Netz(n.p, n.p.get("SEC", 1000) + 1, 60)
            with contextlib.redirect_stdout(aus):
                try: n.hole("SEC", "https://x.invalid/"); assert False
                except urllib.error.HTTPError: pass
            assert n.p["SEC"] - n.jetzt == 1200 * (lauf + 1), n.p
            try: n.hole("SEC", "https://x.invalid/"); assert False
            except Q.Pause: pass
        assert aus.getvalue().count("SEC sagt 403: Request Rate Threshold Exceeded") == 3 and "geheim@" not in aus.getvalue(), aus.getvalue()
    finally: Q.urllib.request.urlopen = alt
    S = {"pause": {"SEC": 9e9}}; assert A.pausen(S) == {} and A.pausen(S) is S["pause"]; S["pause"]["SEC"] = 5; assert A.pausen(S) == {"SEC": 5}


def test_dividende():
    import aktien_dividende as AD
    h = 20813; a = AD.werte([[h - 590, 13.8], [h - 226, 15.4]], h, 350, 12, False, {"v250": .012, "r252": .2}); assert (a["y"], a["w"], a["n"], a["x"], a["p"], a["so"]) == (4.4, 12, 1, h + 138, 53, 0) and a["q"] > 90
    q = AD.werte([[h - 20 - 91 * i, .5 + .01 * (8 - i)] for i in range(8, -1, -1)], h, 50); assert q["n"] == 4 and q["y"] == 4.5 and q["w"] == 8 and q["x"] == h - 20 - 273 + 364
    m = AD.werte([[h - 5 - 30 * i, .1] for i in range(8, -1, -1)], h, 12, None, True); assert m["n"] == 12 and m["y"] == 10.0 and m["p"] == -1 and m["w"] is None and m["x"] == h + 25          # nur neun Monate gespeichert: aufs Jahr hochgerechnet
    s = AD.werte([[h - 20 - 91 * i, 5 if i == 2 else 1] for i in range(8, -1, -1)], h, 100); assert s["so"] == 1 and s["y"] == 4.0 and s["w"] == 0          # Sonderzahlung zaehlt nicht mit
    f = AD.werte([[h - 590, 2], [h - 226, 1]], h, 8, 3, False, {"v250": .035, "r252": -.55}, "k"); assert f["w"] == -50 and f["q"] < 35 < q["q"]
    assert AD.werte([[h - 590, 2]], h, 8) is None and AD.werte([], h, 8) is None and AD.werte(None, h, 8) is None and AD.werte([[h - 9, 5]], h, 8) is None and AD.werte([[h - 9, 1]], h, 0) is None
    o = AD.werte([[h - 610, .4], [h - 497, .41], [h - 245, .43], [h - 132, .44]], h, 20); assert o["n"] == 2 and o["y"] == 4.3 and o["x"] == h + 119          # April und August: zweimal im Jahr, nicht viermal
    b = AD.werte([[h - 600, .06], [h - 480, .02], [h - 235, 1.5], [h - 110, .02]], h, 4); assert b["so"] == 1 and b["y"] == 2.0 and b["n"] in (1, 2), b          # einmal sehr viel, sonst wenig
    assert AD.werte([[h - 100, 5]], h, 16) is None and AD.werte([[h - 100, 1]], h, 16)["y"] == 6.2          # die erste Zahlung ueberhaupt und gleich 31 %: keine laufende Dividende
    k = lambda dv, c=100.0: {"k": {"dv": dv, "c": [c]}, "z": {"v250": .01, "r252": .1}, "gr": "g", "zahlen": {"kgv": 15, "g": [5, 4]}}; X = {"A": k([[h - 100, 1]]), "B": k([[h - 100, 4]]), "C": k([]), "D": k([[h - 100, 9]])}
    w = AD.liste(X, h, lambda x: x is not X["D"]); assert w[0] == ["B", "A"] and len(w) == len(AD.SPALTEN) and X["B"]["div"]["y"] == 4.0 and "div" not in X["D"] and AD.liste({}, h, bool) == [[] for _ in AD.SPALTEN]


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok  " + name)
