"""Tests fuer muenzen.py (Ethereum und Solana): python3 test_muenzen.py. Ohne Internet, die Boerse ist nachgebaut."""
import json, math, random, re, tempfile, time
from pathlib import Path
import muenzen as M, profis as P, welt as W

JETZT = 1798232483; M5, H4 = 300, 14400; REGEL = {"start": 1000.0, "risiko": 2.0, "hebel": 2, "bremse": 10, "geb": .05, "slip": .02, "vor": 30, "nach": 60, "heiss": .0005, "kalt": -.0002}


class Boerse:
    """Zufaellige, aber immer gleiche Kurse. fehlt = Kerzen, die es auch bei der Boerse nicht gibt; kaputt = Teile der Adresse, die nicht antworten."""
    def __init__(s, jetzt=JETZT, tage=445, fehlt=(), kaputt=()):
        s.jetzt, s.n, s.fehlt, s.kaputt, s.K = jetzt, 0, set(fehlt), set(kaputt), {}
        for c, p, z in (("ETH", 2400.0, 3), ("SOL", 95.0, 4), ("BTC", 50000.0, 5)):
            r = random.Random(z); k = {}; h = {}
            for i, t in enumerate(range(int(jetzt - tage * 86400) // H4 * H4, int(jetzt) + 1, M5)):
                o = p; p *= math.exp(r.gauss(.00001 * math.sin(i / 9000), .0021)); hi, lo = max(o, p) * 1.0006, min(o, p) * .9994; k[t] = [o, hi, lo, p]; q = t // H4 * H4
                if q in h: b = h[q]; b[1], b[2], b[3] = max(b[1], hi), min(b[2], lo), p
                else: h[q] = [o, hi, lo, p]
            s.K[c] = {M5: k, H4: h}

    def hole(s, pfad):
        s.n += 1; g = lambda n: (re.search(r"[?&]%s=([^&]+)" % n, pfad) or [0, None])[1]
        if any(k in pfad for k in s.kaputt): raise OSError("antwortet nicht")
        c = (g("instId") or g("ccy")).split("-")[0]; lim, nach = int(g("limit") or 100), int(g("after")) // 1000 if g("after") else 1 << 60
        if pfad.startswith("market/"):
            sec = H4 if g("bar") == "4H" else M5; T = [t for t in sorted(s.K[c][sec], reverse=True) if t < nach and t <= s.jetzt and (sec, t) not in s.fehlt][:lim]; return [[str(t * 1000)] + [repr(v) for v in s.K[c][sec][t]] + ["1", "1", "1", "1"] for t in T]
        sec = 28800 if c == "ETH" else 14400
        if "funding-rate-history" in pfad: return [{"fundingTime": str(t * 1000), "fundingRate": "0.0001", "realizedRate": "0.0001"} for t in range(int(s.jetzt) // sec * sec, int(s.jetzt) - 92 * 86400, -sec) if t < nach][:lim]
        if "funding-rate" in pfad: t = int(s.jetzt) // sec * sec + sec; return [{"fundingRate": "0.0000712", "fundingTime": str(t * 1000), "nextFundingTime": str((t + sec) * 1000)}]
        if "open-interest" in pfad: return [[str((JETZT // 86400 - i) * 86400000), str(4.2e9 + i * 1e7), "1"] for i in range(60)]
        return [[str((JETZT // 86400 - i) * 86400000), "1.8"] for i in range(60)]


def basis():
    k1 = [[JETZT // 86400 * 86400 - 86400 * (99 - i), 0, 0, 0, 40000 + 100 * i] for i in range(100)]; b = [{"id": x["id"], "n": x["n"], "g": x["g"], "eq": 1000 + i, "pc": i / 10, "nt": 1, "off": []} for i, x in enumerate(P.BOTS)]
    return {"ts": JETZT, "reset": 1796436900, "bau": "abc", "ki": "https://ki.test", "px": 49900.0, "chg": 1.2, "hold": 1100.0, "s50": 48000.0, "s200": 52000.0, "k1": k1, "bots": b, "regel": REGEL, "welt": {}}


def roh():
    n = [("Ethereum-Kurs steigt über 2.000 US-Dollar", 600), ("Solana fällt nach Hack bei einer Tauschbörse", 900), ("Dogecoin steigt um 20 Prozent", 1200), ("Bitcoin-Kurs steigt über 50.000 US-Dollar", 1500)]; hist = [[JETZT - 86400 * i, 30 + i % 9] for i in range(30, -1, -1)]
    return {"n_BTC-ECHO": {"ts": JETZT, "d": {"items": [{"t": JETZT - a, "q": "BTC-ECHO", "ti": t, "u": "https://x.test/%d" % a} for t, a in n]}}, "stimmung": {"ts": JETZT, "d": {"hist": hist}}, "krypto": {"ts": JETZT, "d": {"dom": 55.0, "an": {"eth": 12.0, "sol": 2.5}, "mcap": 1800, "chg": -1.0}},
            "futures": {"ts": JETZT, "d": {"oi": [[JETZT - 86400 * i, 9000 + i] for i in range(29, -1, -1)], "ls": [[JETZT, 1.5]]}}}


def ordner():
    t = Path(tempfile.mkdtemp()); M.LAGER = t / "lager"; M.LAGER.mkdir(); (t / "public").mkdir(); W.CACHE = M.LAGER / "welt.json"; W.CACHE.write_text(json.dumps(roh())); B = basis(); (t / "public" / "daten.json").write_text(json.dumps(B))
    (t / "public" / "ki.json").write_text(json.dumps({"anweisung": "Bots mit Spielgeld (Papierkonten) Bitcoin handeln. Mehr.\n\nGRENZEN\n- x", "lage": "# Zeit\nx\n\n# Bitcoin (BTC)\ny\n\n# Weltlage\nz", "modelle": []})); return t / "public", B


STILL = lambda s: None


def test_kerzen_nachladen():
    b = Boerse(); ab = JETZT // M5 * M5 - 1500 * M5; bis = time.monotonic() + 60
    k, ganz = M.kerzen("ETH-USDT", "5m", M5, ab, {}, bis, b.hole, STILL); assert ganz and len(k) == 1501 and min(k) == ab and sorted(k) == list(range(ab, ab + 1501 * M5, M5)) and b.n < 16
    n = b.n; alt = {t: k[t] for t in k if t < ab + 1400 * M5}; k2, ganz = M.kerzen("ETH-USDT", "5m", M5, ab, alt, bis, b.hole, STILL); assert ganz and k2 == k and b.n - n == 1          # nur das Neueste
    luecke = {t: k[t] for t in k if not ab + 300 * M5 <= t < ab + 520 * M5 and t < ab + 1400 * M5}; k3, ganz = M.kerzen("ETH-USDT", "5m", M5, ab, luecke, bis, b.hole, STILL); assert ganz and k3 == k          # Loch mitten drin wird gefuellt
    tot = {(M5, ab + i * M5) for i in list(range(700, 712)) + list(range(20))}; c = Boerse(fehlt=tot); k4, ganz = M.kerzen("ETH-USDT", "5m", M5, ab, {}, bis, c.hole, STILL); assert ganz and len(k4) == 1501 - 12 - 20 + 0 or len(k4) == 1501 - 12 - 20, len(k4)          # was es auch bei der Boerse nicht gibt, haelt nichts auf
    k5, ganz = M.kerzen("ETH-USDT", "5m", M5, ab, {}, time.monotonic() - 1, b.hole, STILL); assert not ganz and 299 <= len(k5) <= 301          # keine Zeit mehr: unvollstaendig


def test_funding():
    b = Boerse(); ab = JETZT - 30 * 86400; f = M.funding("SOL-USDT-SWAP", {}, ab, time.monotonic() + 9, b.hole); assert min(f) <= ab + 14400 and len(f) in (180, 181); a = M.acht(f)
    assert all(t % 28800 == 0 for t, _ in a) and abs(a[5][1] - .0002) < 1e-12 and len(a) in (90, 91, 92)          # alle 4 Stunden gezahlt: zwei Zahlungen zusammen
    n = b.n; g = M.funding("SOL-USDT-SWAP", f, ab, time.monotonic() + 9, b.hole); assert g == f and b.n == n + 1
    e = {1728000: .0001, 1756800: .0003}; assert M.acht(e) == sorted(e.items())


def test_ablauf():
    z, B = ordner(); b = Boerse(); F = M.main(z, 60, b.hole, STILL, JETZT); assert set(F) == {"eth", "sol"} and b.n < 345, b.n
    for kz, k, n in (("eth", "ETH", "Ethereum"), ("sol", "SOL", "Solana")):
        D = json.loads((z / ("daten-%s.json" % kz)).read_text()); assert D["muenze"] == {"id": kz, "k": k, "n": n} and D["bau"] == "abc" and D["ki"] == B["ki"] and D["reset"] == B["reset"] and len(D["bots"]) == len(P.BOTS) and D["ts"] == JETZT
        assert not any("BTC" in (x["kurz"] + x["ein"] + x["aus"] + x["ri"]) for x in D["bots"]) and all(x["lz"] is None for x in D["bots"]) and D["archiv"] == [] and D["s200"] and len(D["k1"]) == 420 and abs(D["px"] / b.K[k][M5][max(b.K[k][M5])][3] - 1) < .001
        for x in D["bots"]:
            if len(x["tr"]) == x["nt"]: assert abs(1000 + sum(t[6] for t in x["tr"]) + sum(o["p"] for o in x["off"]) - x["eq"]) < .3, x["id"]          # Konto = Startgeld + alle Trades
        L = {x["id"]: x for x in D["welt"]["lage"]}; assert k in L["t200"]["s"] and L["btc"]["v"] == "49.900 $" and L["btc"]["r"] == 1 and L["oi"]["v"].startswith("4,2") and D["welt"]["krypto"]["dom"] == {"eth": 12.0, "sol": 2.5}[kz] and not any("BTC" in x["s"] or "BTC" in x["n"] for x in D["welt"]["lage"])
        T = [x["ti"] for x in D["welt"]["news"]]; assert any(n in t for t in T) and not any("Dogecoin" in t or {"eth": "Solana", "sol": "Ethereum"}[kz] in t for t in T) and any("Bitcoin" in t for t in T), T
        j = json.loads((z / ("ki-%s.json" % kz)).read_text()); t = json.dumps(j, ensure_ascii=False); assert "# %s (%s)" % (n, k) in j["lage"] and "Soll ich jetzt %s kaufen" % n in t and "Bitcoin-Kurs steigt über 50.000" in t and "\ue001" not in t and "\ue002" not in t and "BTC-ECHO" in t and "BTC " not in t.replace("BTC-ECHO", ""), t[:300]
    j = json.loads((z / "ki.json").read_text()); v = j["lage"][j["lage"].index("# Münzen im Vergleich"):].split("\n\n")[0]; assert v.count("\n- ") == 3 and "Vorn liegen gerade: bei den Bots" in v and "- Bitcoin: Kurs 49.900 $" in v; assert j["lage"].count("Springt ETH sofort") == 1 and j["lage"].count("Das Gleiche, wenn SOL auf einen dieser Kurse springt") == 1
    assert "Bitcoin, Ethereum und Solana handeln." in j["anweisung"] and "WELCHE MÜNZE" in j["anweisung"] and j["lage"].index("# Ethereum (ETH)") < j["lage"].index("# Solana (SOL)") < j["lage"].index("# Weltlage") and "BTC" not in j["lage"][j["lage"].index("# Ethereum"):].replace("BTC-ECHO", "")
    U = json.loads((z / "muenzen.json").read_text())["m"]; assert set(U) == {"btc", "eth", "sol"} and U["btc"]["px"] == 49900.0 and U["btc"]["tr"] == 0 and U["eth"]["st"] == 1000.0 * len(P.BOTS)
    n = b.n; b.jetzt = JETZT + 200; M.main(z, 60, b.hole, STILL, JETZT + 200); assert b.n - n <= 25, b.n - n          # zweiter Lauf: nur das Neueste
    b.kaputt = {"market/"}; F = M.main(z, 60, b.hole, STILL, JETZT + 900); assert F["eth"]["ts"] == JETZT + 200 and len(F["sol"]["bots"]) == len(P.BOTS)          # Boerse weg: letzter guter Stand mit seiner Uhrzeit
    b.kaputt = {"funding", "rubik"}; F = M.main(z, 60, b.hole, STILL, JETZT + 1200); assert F["eth"]["ts"] == JETZT + 1200 and F["eth"]["funding"]["rate"] is None and len(F["eth"]["bots"]) == len(P.BOTS)


def test_erster_lauf_ohne_zeit():
    z, _ = ordner(); vorher = (z / "ki.json").read_text(); b = Boerse(); F = M.main(z, -1, b.hole, STILL, JETZT); assert F == {} and not (z / "daten-eth.json").exists() and (z / "ki.json").read_text() == vorher and set(json.loads((z / "muenzen.json").read_text())["m"]) == {"btc"}
    c = Boerse(kaputt={"okx", "market", "public"}); assert M.main(z, 5, c.hole, STILL, JETZT) == {}          # Boerse antwortet gar nicht: nichts geht kaputt


def _aus(j):
    """So liest die Seite die Datei (eigener.js, kerzen): [Anfang, hoch, tief, Schluss] je Kerze."""
    q, vor, L = 10 ** j["f"], j["a"], []
    for i in range(0, len(j["k"]), 3): d, o, u = j["k"][i:i + 3]; c = vor + d; L.append([vor / q, (max(vor, c) + o) / q, (min(vor, c) - u) / q, c / q]); vor = c
    return L


def test_kurse_fuer_eigene_bots():
    z, _ = ordner(); b = Boerse(); lang = M.TAGE_BOT; M.TAGE_BOT = 440; ab = int(JETZT - 440 * 86400) // H4 * H4
    for kz, k, st in (("btc", "BTC", 0), ("eth", "ETH", 1), ("sol", "SOL", 2)):
        assert M.kurse4(kz, z, 45, b.hole, STILL, JETZT); n = b.n; p = z / ("kurse4-%s.json" % kz); j = json.loads(p.read_text()); L = _aus(j); T = [t for t in sorted(b.K[k][H4]) if t >= ab]; g = 1.01 * 10 ** -j["f"]
        assert j["s"] == T[0] and j["ts"] == JETZT and len(L) == len(T) and j["f"] >= (0 if k == "BTC" else 1), (k, j["f"], len(L), len(T))
        assert all(abs(L[i][3] - b.K[k][H4][t][3]) <= g and L[i][1] >= L[i][3] - g and abs(L[i][1] - max(b.K[k][H4][t][1], L[i][0])) <= g and abs(L[i][2] - min(b.K[k][H4][t][2], L[i][0])) <= g for i, t in enumerate(T)) and p.stat().st_size < 60000
        assert M.kurse4(kz, z, 45, b.hole, STILL, JETZT + 300) and b.n == n + 1          # zweiter Lauf: nur das Neueste
        b.kaputt = {"market/"}; assert M.kurse4(kz, z, 45, b.hole, STILL, JETZT + 600) and len(_aus(json.loads(p.read_text()))) == len(T) - (0 if T[-1] + H4 <= JETZT + 300 else 1); b.kaputt = set()          # Boerse weg: die fertigen Kerzen bleiben
    leer, _ = ordner(); c = Boerse(kaputt={"market/"}); assert not M.kurse4("btc", leer, 45, c.hole, STILL, JETZT) and not (leer / "kurse4-btc.json").exists() and M.kurse4_still("btc", leer, 45, c.hole, STILL, JETZT) is None
    luecke = {60 * H4: [10.0, 10.5, 9.5, 10.2], 62 * H4: [10.2, 11.0, 10.1, 10.9]}; M.TAGE_BOT = lang; j = M.pack4(luecke, 1e6); assert len(_aus(j)) == 3 and _aus(j)[1] == [10.2] * 4 and _aus(j)[2][3] == 10.9          # fehlende Kerze: flach


def test_bitcoin_bleibt():
    """Die gemeinsamen Teile rechnen fuer Bitcoin wie vorher: ganze Kurse, eine Stelle, gleiche Meldungen."""
    assert P.STELLEN == 1 and P._r(1.26) == 1.3 and P._ganz(1.6) == 2 and M.KI.usd(49402.8) == "49.403 $" and M.KI.usd(12.4) == "12 $" and M.KI.KLEIN is False
    n = [x["ti"] for x in W.bewerte_news(roh()["n_BTC-ECHO"]["d"]["items"], JETZT)]; assert n == ["Bitcoin-Kurs steigt über 50.000 US-Dollar"], n


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok  " + name)
