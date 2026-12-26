"""Weltlage fuer NecroBull: Nachrichten, Termine, Boersen, Stimmung, Futures-Markt (nur oeffentliche Quellen, keine Schluessel).

Jede Quelle wird einzeln geholt. Faellt eine aus, gilt der letzte gute Stand aus dem Zwischenspeicher
(~/.cache/necrobull/welt.json) und die Website zeigt, wie alt er ist. Die Seite geht dadurch nie kaputt.
Die Texte der Nachrichten bleiben bei den Anbietern: Wir zeigen nur Ueberschrift, Quelle, Uhrzeit und den Link.
Keine Anlageberatung."""
import email.utils, html, json, re, time, urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
CACHE = Path.home() / ".cache" / "necrobull" / "welt.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; necrobull-dashboard)", "Accept": "*/*"}

# ---------------------------------------------------------------- Feste Termine (Quellen: bls.gov/schedule, federalreserve.gov, Stand 25.12.2026)
CPI = ["2026-12-10", "2027-01-13", "2027-02-11", "2027-03-10", "2027-04-13", "2027-05-12", "2027-06-10", "2027-07-14",
       "2027-08-11", "2027-09-14", "2027-10-14", "2027-11-10", "2027-12-10"]                       # 08:30 New York
JOBS = ["2026-12-04", "2027-01-08", "2027-02-05", "2027-03-05", "2027-04-02", "2027-05-07", "2027-06-04", "2027-07-02",
        "2027-08-06", "2027-09-03", "2027-10-08", "2027-11-05", "2027-12-03"]                      # 08:30 New York
FOMC = ["2026-12-09", "2027-01-27", "2027-03-17", "2027-04-28", "2027-06-09", "2027-07-28", "2027-09-15", "2027-11-17"]   # 14:00 New York

TERMIN_TEXT = {
    "cpi": ("US-Inflation (CPI)", "Höher als erwartet ist meist schlecht für BTC, niedriger meist gut."),
    "jobs": ("US-Arbeitsmarkt", "Starke Zahlen sprechen gegen Zinssenkungen, das drückt BTC oft."),
    "fomc": ("Fed-Zinsentscheid", "Der wichtigste Termin. Niedrigere Zinsen sind meist gut für BTC."),
    "opt": ("Großer Optionsverfall", "Viele BTC-Optionen laufen aus, der Kurs kann kurz unruhig werden."),
}


def _ny(tag, std, minute): return int(datetime.strptime(tag, "%Y-%m-%d").replace(hour=std, minute=minute, tzinfo=NY).timestamp())


def feste_termine():
    """[(Zeitpunkt, Art)] der drei grossen US-Termine."""
    ev = [(_ny(d, 8, 30), "cpi") for d in CPI] + [(_ny(d, 8, 30), "jobs") for d in JOBS] + [(_ny(d, 14, 0), "fomc") for d in FOMC]
    return sorted(ev)


def optionsverfall(jetzt, monate=3):
    """Letzter Freitag im Monat, 08:00 UTC (Deribit)."""
    out, j, m = [], datetime.fromtimestamp(jetzt, timezone.utc).year, datetime.fromtimestamp(jetzt, timezone.utc).month
    for _ in range(monate + 1):
        n = datetime(j + (m == 12), m % 12 + 1, 1, 8, tzinfo=timezone.utc) - timedelta(days=1)
        while n.weekday() != 4: n -= timedelta(days=1)
        out.append(int(n.timestamp())); j, m = j + (m == 12), m % 12 + 1
    return out


# ---------------------------------------------------------------- Holen
def _roh(url, timeout=10):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def _json(url, timeout=10): return json.loads(_roh(url, timeout).decode("utf-8"))


def hole_futures():
    """OKX: offene Positionen (USD) und Verhaeltnis Long- zu Short-Konten, neueste zuerst."""
    b = "https://www.okx.com/api/v5/rubik/stat/contracts/"
    oi = _json(b + "open-interest-volume?ccy=BTC&period=1D")["data"][:30]
    ls = _json(b + "long-short-account-ratio?ccy=BTC&period=1D")["data"][:30]
    if not oi or not ls: raise ValueError("leer")
    return {"oi": [[int(x[0]) // 1000, round(float(x[1]) / 1e6)] for x in reversed(oi)], "ls": [[int(x[0]) // 1000, float(x[1])] for x in reversed(ls)]}


def hole_stimmung():
    d = _json("https://api.alternative.me/fng/?limit=31")["data"]
    return {"hist": [[int(x["timestamp"]), int(x["value"])] for x in reversed(d)]}


def hole_krypto():
    d = _json("https://api.coingecko.com/api/v3/global")["data"]
    return {"dom": round(float(d["market_cap_percentage"]["btc"]), 1), "an": {k: round(float(d["market_cap_percentage"][k]), 1) for k in ("eth", "sol") if k in d["market_cap_percentage"]}, "mcap": round(float(d["total_market_cap"]["usd"]) / 1e9), "chg": round(float(d["market_cap_change_percentage_24h_usd"]), 1)}


MAERKTE = [("spx", "S&P 500", "^GSPC", "SP500", 0), ("ndq", "Nasdaq", "^IXIC", "NASDAQCOM", 0), ("dxy", "US-Dollar", "DX-Y.NYB", "DTWEXBGS", 2),
           ("us10", "US-Zins 10 Jahre", "^TNX", "DGS10", 2), ("gold", "Gold", "GC=F", None, 0), ("vix", "Angst-Index VIX", "^VIX", "VIXCLS", 1)]


def _yahoo(sym):
    r = _json("https://query1.finance.yahoo.com/v8/finance/chart/%s?range=6mo&interval=1d" % urllib.request.quote(sym))["chart"]["result"][0]
    c = [(int(t), float(x)) for t, x in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if x is not None]
    p = r["meta"].get("regularMarketPrice"); t = r["meta"].get("regularMarketTime")
    if p and t and c:
        if t - c[-1][0] < 86400 and datetime.fromtimestamp(t, NY).date() == datetime.fromtimestamp(c[-1][0], NY).date(): c[-1] = (c[-1][0], float(p))
    return c


def _fred(serie):
    ab = (datetime.now(timezone.utc) - timedelta(days=200)).strftime("%Y-%m-%d")
    z = _roh("https://fred.stlouisfed.org/graph/fredgraph.csv?id=%s&cosd=%s" % (serie, ab), 15).decode("utf-8").splitlines()[1:]
    return [(int(datetime.strptime(a, "%Y-%m-%d").replace(hour=21, tzinfo=timezone.utc).timestamp()), float(b)) for a, b in (x.split(",")[:2] for x in z if x) if b not in ("", ".")]


def hole_markt(m):
    id_, name, sym, serie, nk = m; fehler = None
    for q, f in (("Yahoo", lambda: _yahoo(sym)), ("FRED", lambda: _fred(serie) if serie else [])):
        try:
            c = f()
            if len(c) >= 25: return {"id": id_, "n": name, "nk": nk, "q": q, "c": [[t, round(x, 3)] for t, x in c[-60:]]}
        except Exception as e: fehler = e
    raise fehler or ValueError("keine Daten")


# ---------------------------------------------------------------- Nachrichten
FEEDS = [("Cointelegraph", "https://cointelegraph.de/rss"), ("BTC-ECHO", "https://www.btc-echo.de/feed/"), ("Blocktrainer", "https://www.blocktrainer.de/feed"),
         ("US-Notenbank", "https://www.federalreserve.gov/feeds/press_monetary.xml")]
THEMEN = [
    ("Zinsen & Fed", r"\bfed\b|fomc|federal|notenbank|zins|inflation|\bcpi\b|\bpce\b|arbeitsmarkt|powell|ezb\b|konjunktur|rezession"),
    ("ETF & Großanleger", r"\betfs?\b|blackrock|strategy|microstrategy|saylor|fidelity|grayscale|treasury|wale\b|whale|institutionell|unternehmen kauf"),
    ("Politik & Gesetze", r"\bsec\b|cftc|gesetz|regulier|verbot|verbiet|senat|kongress|trump|\beu\b|mica|china|kreml|russland|zoll|handels(?:frieden|krieg|streit|waffenstillstand|konflikt)|steuer|haft|klage|gericht|\bocc\b|finanzministerium|aufsicht|genius act"),
    ("Sicherheit", r"hack|exploit|angriff|gestohlen|diebstahl|betrug|phishing|insolven"),
    ("Kurs & Markt", r"kurs|rall[ye]|crash|us-dollar|prognose|analyst|liquidation|unterstützung|widerstand|allzeithoch|marktboden|glassnode|futures|optionen|funding|volatil"),
]
RELEVANT = r"bitcoin|\bbtc\b|krypto|\bfed\b|fomc|federal reserve|federal open market|zins|inflation|\betfs?\b|handels(?:frieden|krieg|streit)|zoll|stablecoin|coinbase|binance|bybit|bitget|kraken|kucoin|tether|okx"
WEG = r"xrp|ripple|solana|dogecoin|shiba|cardano|ethereum|\beth\b|memecoin|token-genehm|\bnft|geschenk zu weihnachten|frohe weihnacht|gewinnspiel|anzeige|sponsored|das geschah heute|podcast|\bplus\+|discount rate meetings|satoshi|quanten|fragen zur|kryptografie|kryptographie|privatsphäre|weihnachtsgeschichte|frauen und|familie|polizei|ukraine|selenskyj|revolution|interview|sonne\b|buchtipp|steuererklärung"
# Ausblicke und Meinungen: nie "wichtig", und ohne klare Richtung gar nicht zeigen
MEINUNG = r"ausblick|trends? 20\d\d|20\d\d:|prognose|experte|kommentar|kursanalyse|fragen|warum |was .* wirklich|zurückblick|rückblick|umfrage|befragt"
WICHTIG = r"\bfed\b|fomc|zins|inflation|\bcpi\b|\betfs?\b.*(?:mio|mrd|million|milliard)|hack|exploit|crash(?!-jahr)|liquidation|zoll|handels(?:frieden|krieg|waffenstillstand)|allzeithoch|verbot|verbiet|insolven|50\.000|100\.000|40\.000|rekord|\bkrieg|statement|projections"
GUT = r"steigt|stieg|erreicht|klettert|rall[ye]|zufl(?:uss|üsse)|ziehen .* an\b|genehmigt|erlaubt|rekord(?!abfl|verlust|tief)|kauft|frieden|waffenstillstand|einigung|lockerung|senkt|zinssenkung|erholt|erholung|durchbricht|über [\d.]+ ?(?:us-)?dollar|optimis"
SCHLECHT = r"fällt|fiel\b|gibt nach|stürzt|sturz|crash(?!-jahr)|abfl(?:uss|üsse)|verbot|verbiet|hack|exploit|warnt|warnung|klage|insolven|liquidation|einbruch|bricht ein|verlust|unter druck|zinsdruck|zinserhöhung|erhöht zins|haft\b|angriff|krieg|noch nicht erreicht|sorge|verschärf"


def _sauber(s): return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or ""))).strip()


def hole_feed(f):
    quelle, url = f; out = []
    for it in ET.fromstring(_roh(url, 12).lstrip(b"\xef\xbb\xbf \r\n\t")).iter("item"):
        ti = _sauber(it.findtext("title")); li = (it.findtext("link") or "").strip()
        try: t = int(email.utils.parsedate_to_datetime(it.findtext("pubDate")).timestamp())
        except Exception: continue
        if ti and re.match(r"https?://", li): out.append({"t": t, "q": quelle, "ti": ti[:180], "u": li.split("?utm")[0].split("&utm")[0]})
    if not out: raise ValueError("leer")
    return {"items": out[:40]}


FED_DE = [(r"issues FOMC statement", "Die US-Notenbank veröffentlicht ihren Zinsentscheid"), (r"economic projections", "Die US-Notenbank veröffentlicht neue Prognosen zu Zinsen und Wirtschaft"),
          (r"^Minutes of the Federal Open Market", "Das Protokoll der letzten Fed-Sitzung ist da"), (r"schedule of Federal Open Market", "Die US-Notenbank nennt ihre Sitzungstermine")]


def bewerte_news(items, jetzt, tage=4, maxn=30, relevant=RELEVANT, weg=WEG, doch=r"bitcoin.*(?:kurs|dollar|etf)|\betfs?\b"):
    """Filtert auf BTC-relevante Meldungen, ordnet ein Thema zu und schaetzt die Wirkung nach Stichwoertern. Andere Muenzen geben eigene Muster mit (muenzen.py)."""
    out, titel = [], []
    for x in sorted(items, key=lambda z: -z["t"]):
        ti = x["ti"]; k = ti.lower(); fed = x["q"] == "US-Notenbank"
        if x["t"] > jetzt + 3600 or jetzt - x["t"] > (30 if fed else tage) * 86400: continue
        if not re.search(relevant, k) or re.search(weg, k) and not re.search(doch, k): continue
        if fed:
            de = next((d for m, d in FED_DE if re.search(m, ti)), None)
            if not de: continue
            ti = de; k = de.lower()
        w = set(re.findall(r"[a-zäöüß]{5,}|\d{2,}", k))
        um = {m for m, r_ in (("btc", r"bitcoin|\bbtc\b"), ("eth", r"ethereum|\beth\b"), ("sol", r"solana|\bsol\b")) if re.search(r_, k)}
        if any(len(w & v) >= 0.6 * min(len(w), len(v)) and abs(x["t"] - t) < 86400 and not (um and u and not um & u) for v, t, u in titel if v and w): continue   # fast gleiche Meldung (aber "Bitcoin steigt" und "Ethereum steigt" sind zwei)
        titel.append((w, x["t"], um)); g, s = len(re.findall(GUT, k)), len(re.findall(SCHLECHT, k))
        if re.search(r"(?:kehr|stopp|beend)\w*.{0,40}abfl", k): g += 1; s -= 1
        th = next((n for n, m in THEMEN if re.search(m, k)), None); w_ = 1 if re.search(WICHTIG, k) else 0; r = 0 if fed else (1 if g > s else -1 if s > g else 0); meinung = not fed and re.search(MEINUNG, k)
        if meinung: w_ = 0
        if not w_ and not r and (meinung or th in (None, "Kurs & Markt")): continue          # sagt nichts ueber den Kurs aus
        out.append({"t": x["t"], "q": x["q"], "ti": ti, "u": x["u"], "th": th or "Krypto", "w": w_, "s": r})
        if len(out) >= maxn: break
    return out


# ---------------------------------------------------------------- Wirtschaftskalender (Forex-Factory-Feed, derselbe wie im Telegram-Bot)
TITEL_DE = [(r"^(Core )?CPI", "US-Inflation (CPI)", "cpi"), (r"^(Core )?PCE", "US-Inflation (PCE)", "pce"), (r"Non-Farm Employment", "US-Arbeitsmarkt", "jobs"), (r"^Unemployment Rate", "US-Arbeitslosenquote", "jobs"),
            (r"Average Hourly Earnings", "US-Stundenlöhne", "jobs"), (r"Federal Funds Rate|FOMC Statement|FOMC Economic", "Fed-Zinsentscheid", "fomc"), (r"FOMC Press", "Pressekonferenz der Fed", "fomc"), (r"FOMC Meeting Minutes", "Protokoll der Fed-Sitzung", "x"),
            (r"^(Core )?PPI", "US-Erzeugerpreise (PPI)", "x"), (r"^(Core )?Retail Sales", "US-Einzelhandel", "x"), (r"ISM Manufacturing", "US-Industrie (ISM)", "x"), (r"ISM Services", "US-Dienstleister (ISM)", "x"),
            (r"GDP", "US-Wirtschaftswachstum", "x"), (r"JOLTS", "Offene Stellen in den USA", "x"), (r"ADP", "US-Jobs (ADP)", "x"), (r"Unemployment Claims", "US-Arbeitslosenanträge", "x"), (r"Fed Chair|Powell", "Rede des Fed-Chefs", "x"),
            (r"Consumer (Confidence|Sentiment)", "US-Verbraucherstimmung", "x")]


def hole_kalender():
    out = []
    for e in _json("https://nfs.faireconomy.media/ff_calendar_thisweek.json"):
        if e.get("country") != "USD" or e.get("impact") != "High": continue
        t = int(datetime.fromisoformat(e["date"]).timestamp()); de = next(((d, a) for m, d, a in TITEL_DE if re.search(m, e.get("title", ""))), (e.get("title", ""), "x"))
        out.append({"t": t, "ti": de[0], "a": de[1], "p": e.get("forecast") or "", "v": e.get("previous") or ""})
    return {"items": out}


def termine(kal, jetzt, tage=45):
    """Feste Termine und Wochen-Feed zusammen, ohne Doppelte."""
    out = []
    for t, a in feste_termine():
        if jetzt - 3600 <= t <= jetzt + tage * 86400:
            f = next((x for x in kal if x["a"] == a and abs(x["t"] - t) < 3 * 3600), None)
            out.append({"t": t, "a": a, "ti": TERMIN_TEXT[a][0], "tx": TERMIN_TEXT[a][1], "w": 1, "p": f["p"] if f else "", "v": f["v"] if f else ""})
    for t in optionsverfall(jetzt):
        if jetzt - 3600 <= t <= jetzt + tage * 86400: out.append({"t": t, "a": "opt", "ti": TERMIN_TEXT["opt"][0], "tx": TERMIN_TEXT["opt"][1], "w": 0, "p": "", "v": ""})
    da = set()
    for x in kal:
        if x["t"] < jetzt - 3600 or any(y["a"] == x["a"] and abs(y["t"] - x["t"]) < 3 * 3600 for y in out if y["a"] != "x") or (x["t"], x["ti"]) in da: continue
        da.add((x["t"], x["ti"])); out.append({"t": x["t"], "a": "x", "ti": x["ti"], "tx": "", "w": 0, "p": x["p"], "v": x["v"]})
    return sorted(out, key=lambda x: x["t"])[:14]


# ---------------------------------------------------------------- Alles zusammen
def _pct(a, b): return 100.0 * (a / b - 1) if b else 0.0


def lade(jetzt=None):
    """Holt alle Quellen gleichzeitig. Rueckgabe: {quelle: {"ts": Zeitpunkt, "d": Daten}}"""
    jetzt = jetzt or time.time()
    try: alt = json.loads(CACHE.read_text(encoding="utf-8"))
    except Exception: alt = {}
    # Quellen, die sich selten aendern, nicht alle 5 Minuten neu holen (Abruf-Limits schonen)
    jobs = {"futures": (hole_futures, 240), "stimmung": (hole_stimmung, 1800), "krypto": (hole_krypto, 540), "kalender": (hole_kalender, 4 * 3600)}
    for m in MAERKTE: jobs["m_" + m[0]] = ((lambda m=m: hole_markt(m)), 540)
    for f in FEEDS: jobs["n_" + f[0]] = ((lambda f=f: hole_feed(f)), 540)
    offen = {k: f for k, (f, alter) in jobs.items() if jetzt - alt.get(k, {}).get("ts", 0) >= alter}
    neu = dict(alt)
    with ThreadPoolExecutor(8) as ex:
        fut = {k: ex.submit(f) for k, f in offen.items()}
        for k, f in fut.items():
            try: neu[k] = {"ts": int(jetzt), "d": f.result(timeout=40)}
            except Exception as e: print("Weltlage: %s nicht abrufbar (%s)" % (k, str(e)[:80]))
    neu = {k: v for k, v in neu.items() if k in jobs}
    try: CACHE.parent.mkdir(parents=True, exist_ok=True); CACHE.write_text(json.dumps(neu, ensure_ascii=False), encoding="utf-8")
    except Exception: pass
    return neu


def lage(px, sma50, sma200, funding, w):
    """Ampel: Was spricht gerade fuer steigende (+1), was fuer fallende Kurse (-1)? b = beachten die Bots."""
    def eu(v, n=0): return ("{:,.%df}" % n).format(v).replace(",", "X").replace(".", ",").replace("X", ".")
    def vz(v, n=1): return ("+" if v > 0 else "−" if v < 0 else "") + eu(abs(v), n)
    out = []
    def add(id_, n, wert, r, satz, b=0): out.append({"id": id_, "n": n, "v": wert, "r": r, "s": satz, "b": b})
    for id_, n, m in (("t200", "Großer Trend (200 Tage)", sma200), ("t50", "Mittlerer Trend (50 Tage)", sma50)):
        if m: a = _pct(px, m); add(id_, n, vz(a) + " %", 1 if a > 0 else -1, "BTC liegt %s der Linie bei %s $." % ("über" if a > 0 else "unter", eu(m, 0 if m >= 1000 else 2)), 1)
    if funding is not None:
        f = 100 * funding; add("fund", "Funding", vz(f, 4) + " %", -1 if f >= 0.03 else 1 if f <= -0.005 else 0,
                               "Sehr viele setzen auf Long, das macht den Markt anfällig." if f >= 0.03 else "Shorts zahlen drauf, das kann den Kurs nach oben drücken." if f <= -0.005 else "Normal. Weder Long noch Short ist überhitzt.", 1)
    d = lambda k: (w.get(k) or {}).get("d")
    fu = d("futures")
    if fu and len(fu["oi"]) >= 8:
        o = [x[1] for x in fu["oi"]]; a = _pct(o[-1], o[-8]); r = fu["ls"][-1][1]
        add("oi", "Offene Positionen (OKX)", eu(o[-1] / 1000, 2) + " Mrd. $", 0, "%s %% in einer Woche. %s" % (vz(a), "Es kommt frisches Geld in den Markt." if a > 5 else "Geld fließt ab." if a < -5 else "Kaum verändert."))
        add("ls", "Long-Konten je Short-Konto", eu(r, 2), -1 if r >= 3 else 1 if r < 0.95 else 0, "Fast alle setzen auf Long, oft ein Warnzeichen." if r >= 3 else "Mehr Short als Long, oft ein gutes Zeichen." if r < 0.95 else "Keine extreme Schieflage.")
    st = d("stimmung")
    if st:
        v = st["hist"][-1][1]; add("fng", "Angst und Gier", "%d von 100" % v, 1 if v <= 20 else -1 if v >= 80 else 0,
                                   "Extreme Angst. Oft nahe an Tiefpunkten, der Kurs kann aber weiter fallen." if v <= 20 else "Extreme Gier. Oft nahe an Hochpunkten." if v >= 80 else "Angst." if v < 45 else "Neutral." if v <= 55 else "Gier.")
    for m in MAERKTE:
        x = d("m_" + m[0])
        if not x: continue
        c = [y[1] for y in x["c"]]; v, t1, t20 = c[-1], _pct(c[-1], c[-2]), _pct(c[-1], c[-21]); s50 = sum(c[-50:]) / len(c[-50:])
        if m[0] in ("spx", "ndq"): r, s = (1, "Aktien steigen, Anleger trauen sich etwas. Das hilft BTC meistens.") if v > s50 and t20 > 0 else (-1, "Aktien fallen, das zieht BTC meistens mit.") if v < s50 and t20 < 0 else (0, "Keine klare Richtung bei Aktien.")
        elif m[0] == "dxy": r, s = (-1, "Der Dollar wird stärker, das bremst BTC meistens.") if t20 > 1 else (1, "Der Dollar wird schwächer, das hilft BTC meistens.") if t20 < -1 else (0, "Der Dollar bewegt sich kaum.")
        elif m[0] == "us10": dz = c[-1] - c[-21]; r, s = (-1, "Die Zinsen steigen, das macht BTC weniger attraktiv.") if dz > 0.15 else (1, "Die Zinsen fallen, das hilft BTC meistens.") if dz < -0.15 else (0, "Die Zinsen bewegen sich kaum.")
        elif m[0] == "gold": r, s = 0, "Gold steigt, Anleger suchen Sicherheit." if t20 > 2 else "Gold fällt." if t20 < -2 else "Gold bewegt sich kaum."
        else: r, s = (-1, "Große Nervosität an der Börse.") if v >= 25 else (1, "Die Börse ist entspannt.") if v < 17 else (0, "Normale Nervosität.")
        add(m[0], m[1], eu(v, m[4]) + (" %" if m[0] == "us10" else ""), r, s); out[-1].update(t1=round(t1, 2), t20=round(t20, 1), k=[round(y, 2) for y in c[-30:]])
    return out


def fuer_seite(w, jetzt, px, sma50, sma200, funding):
    """Baut die Daten fuer die Website."""
    items = [x for k, v in w.items() if k.startswith("n_") for x in v["d"]["items"]]; kal = (w.get("kalender") or {}).get("d", {}).get("items", [])
    alter = {k: int(jetzt - v["ts"]) for k, v in w.items()}
    d = lambda k: (w.get(k) or {}).get("d")
    return {"news": bewerte_news(items, jetzt), "termine": termine(kal, jetzt), "lage": lage(px, sma50, sma200, funding, w), "krypto": d("krypto"),
            "fng": d("stimmung")["hist"][-30:] if d("stimmung") else None, "oi": d("futures")["oi"] if d("futures") else None, "ls": d("futures")["ls"] if d("futures") else None,
            "alt": sorted(k for k, a in alter.items() if a > 6 * 3600 and k != "kalender")}


if __name__ == "__main__":
    j = time.time(); w = lade(j); print({k: int(j - v["ts"]) for k, v in w.items()}); print(json.dumps(fuer_seite(w, j, 50000, 55000, 68000, 0.00003), ensure_ascii=False, indent=1)[:6000])
