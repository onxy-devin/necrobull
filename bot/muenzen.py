"""Ethereum und Solana: dieselben Bots und dieselben Regeln wie bei Bitcoin, aber eigene Papierkonten mit je 1.000 $. Es werden KEINE Orders gesendet.

Laeuft nur bei GitHub, nach der Bitcoin-Seite: python bot/muenzen.py public
Kurse und Funding kommen von der oeffentlichen Schnittstelle von OKX (ohne Schluessel). Alles wird zwischengespeichert, je Lauf kommt nur das Neueste dazu.
Beim ersten Mal wird die Vergangenheit nachgeladen: 4-Stunden-Kerzen fuer gut ein Jahr (fuer die 200-Tage-Linie) und 5-Minuten-Kerzen seit dem Start der Bots.
Geht etwas schief, bleibt der letzte gute Stand stehen. Die Bitcoin-Seite ist davon nie betroffen. Keine Anlageberatung."""
import gzip, json, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import ki as KI
import profis as P
import welt as W

TZ = ZoneInfo("Europe/Berlin")
LAGER = Path.home() / ".cache" / "necrobull"
BASIS = "https://www.okx.com/api/v5/"
LIVE_AB = 1798333200        # 27.12.2026 02:00 Uhr: ab hier laufen die Bots fuer Ethereum und Solana live, davor sind ihre Trades mit echten Kursen nachgerechnet
M5, TAGE4, TAGE_BOT = 300, 430, 940          # TAGE_BOT: zwei Jahre Test und 200 Tage Vorlauf fuer die eigenen Bots der Besucher
MUENZEN = {
    "eth": {"k": "ETH", "n": "Ethereum", "da": r"|ethereum|\beth\b|\bether\b|vitalik|buterin", "nicht": r"ethereum|\beth\b|",
            "was": "Ethereum ist ein Netzwerk, auf dem Programme laufen, zum Beispiel für digitales Geld oder für Tauschbörsen ohne Bank. Die Münze dazu heißt Ether, kurz ETH. Damit bezahlt man die Gebühren im Netz. Eine feste Höchstmenge wie bei Bitcoin gibt es nicht."},
    "sol": {"k": "SOL", "n": "Solana", "da": r"|solana|\bsol\b", "nicht": r"solana|",
            "was": "Solana ist ein Netzwerk für Programme, ähnlich wie Ethereum, nur schneller und mit kleineren Gebühren. Die Münze dazu heißt SOL. Früher ist das Netz mehrmals für Stunden ausgefallen, und der Kurs schwankt noch stärker als der von Bitcoin."},
}


# ---------------------------------------------------------------- Zwischenspeicher
def _lies(name):
    try: return json.loads(gzip.decompress((LAGER / name).read_bytes()).decode("utf-8"))
    except Exception: return None


def _schreib(name, daten):
    try: LAGER.mkdir(parents=True, exist_ok=True); (LAGER / name).write_bytes(gzip.compress(json.dumps(daten, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), 6))
    except Exception as e: print("Zwischenspeicher %s nicht geschrieben: %s" % (name, e))


# ---------------------------------------------------------------- Kurse von OKX
def _holen(pfad):
    with urllib.request.urlopen(urllib.request.Request(BASIS + pfad, headers={"User-Agent": "necrobull-dashboard"}), timeout=9) as r: J = json.loads(r.read().decode("utf-8"))
    if str(J.get("code")) != "0": raise ValueError("OKX: " + str(J.get("msg"))[:80])
    return J.get("data") or []


def _zeilen(daten): return {int(z[0]) // 1000: [float(x) for x in z[1:5]] for z in daten if float(z[4]) > 0 and float(z[3]) > 0}


def kerzen(inst, bar, sec, ab, alt, bis, hole=_holen, schlaf=time.sleep):
    """Kerzen ab dem Zeitpunkt ab. alt = {Zeit: [o, h, l, c]} aus dem Zwischenspeicher. Holt erst das Neueste und fuellt dann die Luecken, neueste zuerst, hoechstens bis zur Uhrzeit bis.
    Rueckgabe: (Kerzen, vollstaendig?). Kerzen, die es auch bei OKX nicht gibt, zaehlen nicht als fehlend."""
    d = {t: k for t, k in alt.items() if t >= ab}; d.update({t: k for t, k in _zeilen(hole("market/candles?instId=%s&bar=%s&limit=300" % (inst, bar))).items() if t >= ab}); tot = set()
    if not d: return {}, False
    while True:
        T = sorted(d); L = ([T[0]] if T[0] - ab >= sec else []) + [b for a, b in zip(T, T[1:]) if b - a > sec]; L = [b for b in L if b not in tot]
        if not L: return d, True
        if time.monotonic() > bis: return d, False
        neu = {t: k for t, k in _zeilen(hole("market/history-candles?instId=%s&bar=%s&limit=100&after=%d" % (inst, bar, L[-1] * 1000))).items() if ab <= t < L[-1] and t not in d}
        if neu: d.update(neu)
        else: tot.add(L[-1])
        schlaf(.12)


def funding(inst, alt, ab, bis, hole=_holen):
    """Funding-Raten ab dem Zeitpunkt ab: {Zeit: Rate}. OKX gibt nur die letzten drei Monate heraus, darum merken wir uns alles."""
    d, nach = dict(alt), ""
    for _ in range(6):
        l = hole("public/funding-rate-history?instId=%s&limit=100%s" % (inst, nach)); neu = {int(z["fundingTime"]) // 1000: float(z.get("realizedRate") or z["fundingRate"]) for z in l}; schon = all(t in d for t in neu); d.update(neu)
        if not neu or schon or min(neu) <= ab or time.monotonic() > bis: break
        nach = "&after=%d" % (min(neu) * 1000)
    return {t: r for t, r in d.items() if t >= ab}


def acht(fu):
    """Zahlt eine Muenze oefter als alle 8 Stunden, werden die Raten zusammengezaehlt, denn die Bots rechnen in 8-Stunden-Schritten."""
    d = {}
    for t, r in fu.items(): q = -(-t // 28800) * 28800; d[q] = d.get(q, 0.0) + r
    return sorted(d.items())


def lade(kz, start_ts, sekunden=75, hole=_holen, schlaf=time.sleep, jetzt=None):
    """{"k4", "f5", "fu", "akt", "fut"} oder None, solange noch Kurse fehlen."""
    k, bis, jetzt = MUENZEN[kz]["k"], time.monotonic() + sekunden, jetzt or time.time(); name = "muenze_%s.json.gz" % kz; c = _lies(name) or {}; alt = lambda n: {int(z[0]): z[1:] for z in c.get(n) or []}
    k4, ganz4 = kerzen(k + "-USDT", "4H", P.H4, int(jetzt - TAGE4 * 86400) // P.H4 * P.H4, alt("k4"), bis, hole, schlaf); f5, ganz5 = kerzen(k + "-USDT", "5m", M5, start_ts // M5 * M5 - 86400, alt("f5"), bis, hole, schlaf)
    fu, akt, fut = {int(t): r for t, r in c.get("fu") or []}, None, c.get("fut")
    try: fu = funding(k + "-USDT-SWAP", fu, start_ts - 8 * 86400, bis + 5, hole); akt = hole("public/funding-rate?instId=%s-USDT-SWAP" % k)[0]
    except Exception as e: print("%s: Funding nicht abrufbar (%s)" % (k, type(e).__name__))
    if not fut or jetzt - fut["ts"] > 240:
        try:
            oi, ls = (hole("rubik/stat/contracts/%s?ccy=%s&period=1D" % (q, k))[:30] for q in ("open-interest-volume", "long-short-account-ratio"))
            if oi and ls: fut = {"ts": int(jetzt), "d": {"oi": [[int(x[0]) // 1000, round(float(x[1]) / 1e6)] for x in reversed(oi)], "ls": [[int(x[0]) // 1000, float(x[1])] for x in reversed(ls)]}}
        except Exception as e: print("%s: offene Positionen nicht abrufbar (%s)" % (k, type(e).__name__))
    fertig = lambda d, sec: [[t] + d[t] for t in sorted(d) if t + sec <= jetzt]          # die laufende Kerze aendert sich noch, sie kommt nicht in den Speicher
    _schreib(name, {"k4": fertig(k4, P.H4), "f5": fertig(f5, M5), "fu": sorted(fu.items()), "fut": fut})
    if not (ganz4 and ganz5): print("%s: Die Kurse werden noch gesammelt (%d und %d Kerzen). Der naechste Lauf macht weiter." % (k, len(k4), len(f5))); return None
    if akt:
        ft, nf = int(akt["fundingTime"]) // 1000, int(akt.get("nextFundingTime") or 0) // 1000; ih = round(abs(nf - ft) / 3600) if nf else 8; ih = ih if ih in (1, 2, 4, 8) else 8
        nxt = min([x for x in (ft, nf) if x > jetzt] or [ft + ih * 3600 * (int((jetzt - ft) // (ih * 3600)) + 1)]); akt = {"rate": float(akt["fundingRate"]), "next": nxt, "ih": ih}
    return {"k4": [tuple([t] + k4[t]) for t in sorted(k4)], "f5": [tuple([t] + f5[t]) for t in sorted(f5)], "fu": acht(fu) or None, "akt": akt, "fut": fut}


# ---------------------------------------------------------------- Kurse fuer eigene Bots (web/eigener.js rechnet damit im Browser)
def pack4(d, jetzt):
    """Kerzen {Zeit: [o, h, l, c]} als kleine ganze Zahlen: je Kerze [Schluss minus Schluss davor, Docht oben, Docht unten]. Der Anfang einer Kerze ist der Schluss der davor, fehlende Kerzen sind flach."""
    t0, t1 = min(d), max(d); px = d[t1][3]; f = 0 if px >= 5000 else 1 if px >= 500 else 2 if px >= 20 else 4; q = 10 ** f; vor = a = round(d[t0][0] * q); k = []
    for t in range(t0, t1 + 1, P.H4):
        if t not in d: k += [0, 0, 0]; continue
        _, h, l, c = (round(x * q) for x in d[t]); k += [c - vor, max(0, h - max(vor, c)), max(0, min(vor, c) - l)]; vor = c
    return {"v": 1, "s": t0, "ts": int(jetzt), "f": f, "a": a, "k": k}


def kurse4(kz, ziel, sekunden=45, hole=_holen, schlaf=time.sleep, jetzt=None):
    """Schreibt kurse4-<Muenze>.json. Beim ersten Mal wird die Vergangenheit nachgeladen, bis dahin fehlt die Datei und die Seite sagt das. Ist OKX nicht erreichbar, gilt der letzte Stand."""
    k, jetzt = "BTC" if kz == "btc" else MUENZEN[kz]["k"], jetzt or time.time(); name = "bot4_%s.json.gz" % kz; alt = {int(z[0]): z[1:] for z in _lies(name) or []}; ab = int(jetzt - TAGE_BOT * 86400) // P.H4 * P.H4
    try: d, ganz = kerzen(k + "-USDT", "4H", P.H4, ab, alt, time.monotonic() + sekunden, hole, schlaf)
    except Exception as e: print("%s: Kurse fuer eigene Bots nicht abrufbar (%s)" % (k, type(e).__name__)); d, ganz = {t: z for t, z in alt.items() if t >= ab}, len(alt) > 200 * 6
    if d: _schreib(name, [[t] + list(d[t]) for t in sorted(d) if t + P.H4 <= jetzt])
    if not ganz or not d: print("%s: Kurse fuer eigene Bots werden noch gesammelt (%d Kerzen)" % (k, len(d))); return False
    (Path(ziel) / ("kurse4-%s.json" % kz)).write_text(json.dumps(pack4(d, jetzt), separators=(",", ":")), encoding="utf-8"); return True


# ---------------------------------------------------------------- Das Datenpaket der Seite
def _bitcoin(basis):
    """Fuer die anderen Muenzen ist Bitcoin selbst ein Zeichen: Er zieht sie meistens mit."""
    c = [b[4] for b in basis.get("k1") or []]
    if len(c) < 60: return None
    v, t1, t20, s50 = c[-1], 100 * (c[-1] / c[-2] - 1), 100 * (c[-1] / c[-21] - 1), sum(c[-50:]) / 50.0
    r, s = (1, "Bitcoin steigt, das zieht BTC meistens mit.") if v > s50 and t20 > 0 else (-1, "Bitcoin fällt, das zieht BTC meistens mit nach unten.") if v < s50 and t20 < 0 else (0, "Bitcoin hat gerade keine klare Richtung.")
    return {"id": "btc", "n": "Bitcoin", "v": KI.zahl(v) + " $", "r": r, "s": s, "b": 0, "t1": round(t1, 2), "t20": round(t20, 1), "k": [round(x) for x in c[-30:]]}


def weltlage(kz, roh, basis, jetzt, px, s50, s200, rate, fut):
    """Wie welt.fuer_seite, nur mit dem Blick auf diese Muenze: eigene Meldungen, eigener Futures-Markt, eigener Anteil am Kryptomarkt."""
    z, w = MUENZEN[kz], dict(roh); w.pop("futures", None)
    if fut: w["futures"] = fut
    d = W.fuer_seite(w, jetzt, px, s50, s200, rate); items = [x for k, v in w.items() if k.startswith("n_") for x in v["d"]["items"]]
    d["news"] = W.bewerte_news(items, jetzt, relevant=W.RELEVANT + z["da"], weg=W.WEG.replace(z["nicht"], "", 1), doch=r"bitcoin.*(?:kurs|dollar|etf)" + z["da"]); b = _bitcoin(basis)
    if b: d["lage"].insert(sum(x["id"] in ("t200", "t50", "fund") for x in d["lage"]), b)
    for x in d["lage"]: x["s"] = x["s"].replace("BTC", z["k"])
    for x in d["termine"]: x["tx"] = x["tx"].replace("BTC-Optionen", "Krypto-Optionen").replace("BTC", z["k"])
    if d.get("krypto"): d["krypto"] = dict(d["krypto"], dom=(d["krypto"].get("an") or {}).get(kz)); d["krypto"].pop("an", None)
    return d


def daten(kz, basis, roh, jetzt, L):
    """Dasselbe Datenpaket wie fuer Bitcoin (seite.daten), nur mit einer anderen Muenze. Fuer sie gibt es keinen langen Test und kein Archiv."""
    z, start, fein, fu, akt = MUENZEN[kz], int(basis["reset"]), L["f5"], L["fu"], L["akt"] or {}; m = P.Markt(L["k4"]); ts, px = fein[-1][0], fein[-1][4]; st = 1 if px >= 1000 else 2 if px >= 20 else 4; alt = P.STELLEN; P.STELLEN = max(2, st)
    try:
        bots = P.rechne_alle(m, fein, start, fu, [(t - P.SPERRE_VOR, t + P.SPERRE_NACH) for t, _ in W.feste_termine()]); k = m.k1; i = k.fertig(ts); s50, s200 = (k.sma(50)[i], k.sma(200)[i]) if i >= 200 else (None, None)
        for b in bots:
            for f in ("kurz", "ein", "aus", "ri"): b[f] = b[f].replace("BTC", z["k"])
        tag, erst, r = [b for b in fein if b[0] >= ts - 86400], next((b for b in fein if b[0] >= start), None), lambda b: [int(b[0])] + [round(x, st) for x in b[1:5]]
        return {"v": 3, "muenze": {"id": kz, "k": z["k"], "n": z["n"]}, "ts": int(jetzt), "stand": datetime.fromtimestamp(jetzt, TZ).strftime("%d.%m.%Y %H:%M"), "kurs_ts": int(min(jetzt, ts + M5)), "reset": start, "live": LIVE_AB, "px": round(px, st),
                "chg": round(100 * (px / tag[0][1] - 1), 2) if len(tag) > 270 else None, "h24": round(max(b[2] for b in tag), st), "l24": round(min(b[3] for b in tag), st), "hold": round(P.START * px / erst[1], 2) if erst else None,
                "atr": round(k.atr(14)[i], st) if i > 14 else None, "s50": s50 and round(s50, st), "s200": s200 and round(s200, st), "marken": P.marken(m, px, ts),
                "k4": [r(b) for b in L["k4"][-240:]], "k1": [r(b) for b in zip(k.t[-420:], k.o[-420:], k.h[-420:], k.l[-420:], k.c[-420:])], "bots": bots, "hodl": None, "jahre": [], "regel": basis["regel"],
                "funding": {"rate": akt.get("rate"), "next": akt.get("next"), "ih": akt.get("ih"), "hist": [[int(a), b] for a, b in (fu or [])[-90:]]},
                "welt": weltlage(kz, roh, basis, jetzt, px, s50, s200, akt.get("rate"), L["fut"]), "archiv": []}
    finally: P.STELLEN = alt


# ---------------------------------------------------------------- Kurzer Ueberblick und Wissen fuer die KI
def kurz(D):
    """Das Wichtigste einer Muenze in einer Zeile, fuer den Umschalter der Seite und fuer die KI."""
    e = sorted((b for b in D["bots"] if b["g"] != "kontrolle" and (b["nt"] or b["off"])), key=lambda b: -b["eq"]); P_, a, b = D["px"], D["s50"], D["s200"]
    return {"px": P_, "chg": D["chg"], "ts": D["ts"], "eq": round(sum(b["eq"] for b in D["bots"]), 2), "st": D["regel"]["start"] * len(D["bots"]), "h": round(100 * (D["hold"] / D["regel"]["start"] - 1), 1) if D["hold"] else None,
            "vorn": [e[0]["n"], e[0]["pc"]] if e else None, "tr": 0 if not a or not b else 1 if P_ > a and P_ > b else -1 if P_ < a and P_ < b else 0}


def _fest(t): return t.replace("Bitcoin", "\ue001").replace("bitcoin", "\ue003").replace("BTC", "\ue002")          # hier ist wirklich Bitcoin gemeint
def _frei(t, z): return t.replace("den Bitcoin", z["n"]).replace("Bitcoins", z["n"]).replace("Bitcoin", z["n"]).replace("bitcoin", z["n"].lower()).replace("BTC", z["k"]).replace("\ue001", "Bitcoin").replace("\ue003", "bitcoin").replace("\ue002", "BTC")


def _sicher(D):
    """Kopie des Datenpakets, in der Meldungen und das Zeichen "Bitcoin" ihre echten Namen behalten."""
    D = json.loads(json.dumps(D))
    for n in D["welt"]["news"]: n["ti"], n["q"] = _fest(n["ti"]), _fest(n["q"])
    for x in D["welt"]["lage"]:
        if x["id"] == "btc": x["n"], x["s"] = _fest(x["n"]), _fest(x["s"])
    if not (D["welt"].get("krypto") or {}).get("dom"): D["welt"]["krypto"] = None
    return D


def absatz(kz, D):
    """Alles Wichtige zu einer Muenze auf engem Raum. Der Absatz kommt ins Wissen der Bitcoin-Seite, denn dort schaut die KI bei jeder Frage nach."""
    z = MUENZEN[kz]; D = _sicher(D); Z = KI.Zeit(TZ, D["ts"]); O, bots, px = KI.offene(D), D["bots"], D["px"]; KI.KLEIN = px < 1000
    try:
        ges, st = sum(b["eq"] for b in bots), D["regel"]["start"] * len(bots); aktive, stille, zufall = KI.rangliste(D); t = ["# Bitcoin (BTC)", "Das gilt nur für Bitcoin. Die gleichen Bots handeln es mit eigenen Konten, jeder hat am %s mit 1.000 $ Spielgeld angefangen." % Z.datum(D["reset"])]; a = t.append
        a("Kurs: %s.%s" % (KI.usd(px), "" if D["chg"] is None else " In 24 Stunden %s." % KI.pz(D["chg"])) + (" An einem normalen Tag bewegt sich BTC etwa um %s." % KI.usd(D["atr"]) if D["atr"] else ""))
        if D["s50"] and D["s200"]: u, v = px < D["s50"], px < D["s200"]; a("Großer Trend: %s. 50-Tage-Linie %s, 200-Tage-Linie %s." % ("abwärts" if u and v else "gemischt" if u or v else "aufwärts", KI.usd(D["s50"]), KI.usd(D["s200"])))
        M = sorted(D["marken"], key=lambda m: m[1]); h, l = next((m for m in M if m[1] > px), None), next((m for m in reversed(M) if m[1] <= px), None)
        if h or l: a("Nächste Marken: %s." % " und ".join("%s %s (%s)" % (w, KI.usd(m[1]), m[0]) for w, m in (("oben", h), ("unten", l)) if m))
        d = lambda n: None if any(b.get(n) is None for b in bots) else sum(b[n] for b in bots)
        a("Alle %d Bots zusammen: %s von %s, das sind %s.%s%s" % (len(bots), KI.usd(ges, 0), KI.usd(st, 0), KI.pz(100 * (ges / st - 1)), "".join(" In %s %s." % (w, KI.plus(d(n))) for n, w in (("d1", "24 Stunden"), ("d7", "7 Tagen")) if d(n) is not None), " Wer einfach BTC gehalten hat, liegt bei %s." % KI.pz(100 * (D["hold"] / D["regel"]["start"] - 1)) if D["hold"] else ""))
        if aktive: a("Rangliste: " + ", ".join("%d. %s %s" % (i + 1, b["n"], KI.pz(b["pc"])) for i, b in enumerate(aktive)) + ".")
        if stille: a("Noch kein Trade: %s." % ", ".join(b["n"] for b in stille))
        if zufall: a("Außer Wertung: %s %s." % (zufall["n"], KI.pz(zufall["pc"])))
        a("Offene Trades: " + ("; ".join("%s %s seit %s, Einstieg %s, Stop %s, gerade %s" % (g["b"]["n"], KI._ri(g["d"]), Z.datum(g["t"]), KI.usd(g["e"]), KI.usd(g["s"]), KI.plus(g["p"])) if g["d"] and g["s"] else "%s gerade %s" % (g["b"]["n"], KI.plus(g["p"])) for g in O) + "." if O else "keine."))
        N = sorted(((abs(n[1] / px - 1), b, n) for b in bots for n in b["nx"]), key=lambda x: x[0])
        if N: a("Nächste Einstiege: " + ", ".join("%s %s bei %s (%s %% entfernt)" % (b["n"], KI._ri(n[0]), KI.usd(n[1]), KI.zahl(100 * x, 1)) for x, b, n in N[:4]) + ".")
        T = sorted(((x, b) for b in bots for x in b["tr"]), key=lambda q: -q[0][4])[:4]
        if T: a("Zuletzt beendet: " + "; ".join("%s %s, %s" % (b["n"], Z.tag(x[4]), KI.plus(x[6])) for x, b in T) + ".")
        for x in KI.lage(D, TZ).split("\n"):
            if x.startswith("Springt BTC sofort"): a(x)
            elif x.startswith("Das Gleiche für runde Kurse"): a(x.replace("Das Gleiche für runde Kurse", "Das Gleiche, wenn BTC auf einen dieser Kurse springt"))
        F = {f: x for f, x, _ in KI.fertig(D, Z, O, N)}
        for f, w in (("Warum sind die Bots im Minus?", "Warum die Bots im Minus sind"), ("Womit verdienen die Bots gerade?", "Womit die Bots verdienen"), ("Soll ich jetzt Bitcoin kaufen oder verkaufen?", "Kaufen oder verkaufen")):
            if f in F: a("%s: %s" % (w, F[f].replace(" Alles ist Spielgeld.", "")))
        L = D["welt"]["lage"]; je = lambda r: ", ".join(x["n"].split(" (")[0] for x in L if x["r"] == r)
        if L: a("Dafür sprechen: %s. Dagegen: %s." % (je(1) or "nichts", je(-1) or "nichts"))
        E = [n for n in D["welt"]["news"] if n["ti"].lower().find(z["n"].lower()) >= 0][:2]
        if E: a("Meldungen dazu: " + "; ".join("%s (%s, %s)" % (n["ti"], n["q"], Z.vor(n["t"])) for n in E) + ".")
        return _frei("\n".join(t), z)
    finally: KI.KLEIN = False


def vergleich(U):
    """Die Muenzen nebeneinander, dazu wer gerade vorn ist. So muss die KI nicht selbst rechnen."""
    n = {"btc": "Bitcoin", **{k: z["n"] for k, z in MUENZEN.items()}}; g = lambda q: 100 * (q["eq"] / q["st"] - 1); t = ["# Münzen im Vergleich"]
    for k, q in U.items():
        t.append("- %s: Kurs %s%s, großer Trend %s, die Bots stehen zusammen bei %s%s." % (n[k], KI.usd(q["px"], 0 if q["px"] >= 1000 else 2), "" if q["chg"] is None else ", in 24 Stunden %s" % KI.pz(q["chg"]), {1: "aufwärts", -1: "abwärts"}.get(q["tr"], "gemischt"), KI.pz(g(q)), "" if q["h"] is None else ", einfach halten brachte seit dem Start %s" % KI.pz(q["h"])))
    B = max(U, key=lambda k: g(U[k])); H = [k for k in U if U[k]["h"] is not None]; T = [k for k in U if U[k]["chg"] is not None]
    if H and T: t.append("Vorn liegen gerade: bei den Bots %s, beim einfachen Halten %s, in den letzten 24 Stunden %s." % (n[B], n[max(H, key=lambda k: U[k]["h"])], n[max(T, key=lambda k: U[k]["chg"])]))
    return "\n".join(t)


REGEL = """
WELCHE MÜNZE
- Die Seite zeigt %s. Ohne weitere Angabe geht es um Bitcoin.
- Fängt eine Frage mit „Es geht um ...“ an oder fragt jemand nach einer anderen Münze, nimmst du nur die Zahlen aus dem Abschnitt mit ihrem Namen, zum Beispiel „# %s“. Misch die Zahlen der Münzen nie, und nenn die Münze im ersten Satz.
- Will jemand wissen, welche Münze besser ist, sagst du im ersten Satz klar, welche nach den Zahlen unter „# Münzen im Vergleich“ gerade besser dasteht und worin. Danach kommt, was für die andere spricht, und dass sich das schnell drehen kann. Sag nie, dass du das nicht vergleichen kannst.
- Fragt jemand, was bei einem bestimmten Kurs passiert, nimmst du die Liste mit den runden Kursen und den Wert, der am nächsten dran ist.
"""


def mit_anderen(j, F, U):
    """Die Absaetze zu den anderen Muenzen kommen vor die Weltlage von Bitcoin."""
    i = j["lage"].find("\n# Weltlage"); namen = ["Bitcoin"] + [MUENZEN[k]["n"] for k in F]
    if not F or i < 0: return j
    alles = "\n" + "\n\n".join([vergleich(U)] + [absatz(k, D) for k, D in F.items()]) + "\n"
    if j.get("lang"): n = j["lang"].find("\n# Weltlage"); j["lang"] = j["lang"][:n] + alles + j["lang"][n:]; alles = "\n" + vergleich(U) + "\n"          # die KI bekommt nur den Vergleich, den Rest schickt die Seite passend zur Frage mit
    j["lage"] = j["lage"][:i] + alles + j["lage"][i:]
    liste = ", ".join(namen[:-1]) + " und " + namen[-1]; j["anweisung"] = j["anweisung"].replace("Bitcoin handeln.", liste + " handeln.", 1).replace("\nGRENZEN\n", REGEL % (liste, namen[1]) + "\nGRENZEN\n", 1); return j


def wissen(kz, D):
    """Antworten der Seite selbst, wenn die KI gerade nicht kann: gleiche Bausteine wie bei Bitcoin (ki.json), nur mit den Worten dieser Muenze."""
    z = MUENZEN[kz]; KI.KLEIN = D["px"] < 1000
    try: j = KI.daten(_sicher(D), TZ)
    finally: KI.KLEIN = False
    j["woerter"] = [w for w in j["woerter"] if not w[0].startswith(("Was ist Bitcoin?", "Was ist ein Halving", "Was ist ein Backtest"))] + [
        ["Was ist %s? Was ist %s?" % (z["n"], z["k"]), _fest(z["was"]), "chart"],
        ["Was ist Staking?", "Beim Staking legt man seine Münzen für eine Weile fest und hilft so, das Netzwerk zu sichern. Dafür bekommt man eine kleine Belohnung in %s. Die Bots hier machen das nicht, sie kaufen und verkaufen nur." % z["k"], "chart"],
        ["Gibt es einen langen Test? Was ist ein Backtest? Was ist der lange Test?", _fest("Für %s gibt es hier noch keinen langen Test. Den 10-Jahre-Test der gleichen Regeln siehst du, wenn du oben auf Bitcoin umschaltest." % z["n"]), "bots"]]
    j["lage"] = j.pop("lang", j["lage"]); j["lage"] = j["lage"].replace("Rangliste und 10-Jahre-Test", "Rangliste").replace("die 53 alten 15-Minuten-Regeln.", _fest("die 53 alten 15-Minuten-Regeln, die gibt es nur für Bitcoin.")).replace(" Kein langer Test.", "")
    for k in ("anweisung", "modelle"): j.pop(k, None)          # die braucht nur der Dienst, und der liest ki.json
    return json.loads(_frei(json.dumps(j, ensure_ascii=False), z))


# ---------------------------------------------------------------- Ablauf
def eine(kz, basis, roh, sekunden, hole=_holen, schlaf=time.sleep, jetzt=None):
    """Rechnet eine Muenze. Klappt es nicht, kommt der letzte gute Stand (mit seiner alten Uhrzeit)."""
    D = None
    try:
        L = lade(kz, int(basis["reset"]), sekunden, hole, schlaf, jetzt)
        if L: D = daten(kz, basis, roh, jetzt or time.time(), L)
        if D and len(D["bots"]) < len(basis["bots"]): raise ValueError("nur %d Bots" % len(D["bots"]))
    except Exception as e: print("%s: ging diesmal nicht (%s: %s)" % (kz, type(e).__name__, str(e)[:120])); D = None
    if D: _schreib("muenze_%s_seite.json.gz" % kz, D); print("%s: %d Bots, Kurs %s, zusammen %.2f $, %d Meldungen" % (D["muenze"]["n"], len(D["bots"]), D["px"], sum(b["eq"] for b in D["bots"]), len(D["welt"]["news"])))
    return D or _lies("muenze_%s_seite.json.gz" % kz)


def main(ziel, sekunden=75, hole=_holen, schlaf=time.sleep, jetzt=None):
    ziel = Path(ziel); basis = json.loads((ziel / "daten.json").read_text(encoding="utf-8")); U, F = {"btc": kurz(basis)}, {}
    try: roh = json.loads(W.CACHE.read_text(encoding="utf-8"))          # Nachrichten, Boersen und Termine hat der Bitcoin-Lauf gerade geholt
    except Exception: roh = {}
    with ThreadPoolExecutor(len(MUENZEN)) as ex: vor = {kz: ex.submit(lambda k=kz: lade_still(k, int(basis["reset"]), sekunden, hole, schlaf, jetzt)) for kz in MUENZEN}; [f.result() for f in vor.values()]          # das Nachladen beim ersten Mal gleichzeitig
    for kz in MUENZEN:
        D = eine(kz, basis, roh, min(5, sekunden), hole, schlaf, jetzt)
        if D: D["bau"], D["ki"] = basis.get("bau"), basis.get("ki"); F[kz] = D; U[kz] = kurz(D)
    dump = lambda name, x: (ziel / name).write_text(json.dumps(x, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    for kz, D in F.items(): dump("daten-%s.json" % kz, D)
    dump("muenzen.json", {"ts": int(jetzt or time.time()), "m": U})
    for kz, D in F.items():
        try: dump("ki-%s.json" % kz, wissen(kz, D))
        except Exception as e: print("%s: Wissen fuer die KI fehlt (%s: %s)" % (kz, type(e).__name__, str(e)[:120]))
    if F and (ziel / "ki.json").exists():
        try: dump("ki.json", mit_anderen(json.loads((ziel / "ki.json").read_text(encoding="utf-8")), F, U))
        except Exception as e: print("Bitcoin: Absatz zu den anderen Muenzen fehlt (%s)" % type(e).__name__)
    with ThreadPoolExecutor(3) as ex: [f.result() for f in [ex.submit(kurse4_still, kz, ziel, sekunden, hole, schlaf, jetzt) for kz in ("btc", "eth", "sol")]]
    return F


def kurse4_still(kz, *a):
    try: kurse4(kz, *a)
    except Exception as e: print("%s: Kurse fuer eigene Bots fehlen (%s: %s)" % (kz, type(e).__name__, str(e)[:100]))


def lade_still(*a):
    try: lade(*a)
    except Exception as e: print("%s: Nachladen ging nicht (%s)" % (a[0], type(e).__name__))


if __name__ == "__main__":
    a = time.time(); f = main(sys.argv[1] if len(sys.argv) > 1 else "public"); print("Muenzen fertig: %s, %.0f Sekunden" % (", ".join(f) or "keine", time.time() - a))
