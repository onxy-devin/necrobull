"""NecroBull: Startseite "Heute". Laeuft bei GitHub als Letztes und fasst zusammen, was die anderen Programme gerade geschrieben haben.
Aufruf: python bot/heute.py public
Liest daten.json, muenzen.json, aktien.json, reisen.json, reisen/hotels.json und reisen/verlauf.json. Fehlt etwas, fehlt nur dieser Teil.
Schreibt index.html (die Startseite, ohne 3D, darum schnell), app.html (als App aufs Handy holen), abstimmung.html (die Seite hinter dem Link der Familien-Abstimmung), spiel.html (das Mini-Spiel), extra.html (Rahmen der Zusatzseite) und heute.json. Die Krypto-Seite liegt daneben als krypto.html."""
import hashlib, json, math, sys, time, traceback
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

WEB = Path(__file__).resolve().parent / "web"; BERLIN = ZoneInfo("Europe/Berlin")
DATEIEN = ("heute.html", "seite.css", "heute.css", "hell.css", "konto.css", "himmel.css", "handy.js", "himmel.js", "klang.js", "konto.js", "eigener.js", "heute.js", "app.html", "film.js", "haus.js", "figur.js")
MON = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
TAG = "Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonntag".split()


def lies(p, name):
    try: return json.loads((p / name).read_text(encoding="utf-8"))
    except Exception: return None


def zahl(v, n=0): return ("{:,.%df}" % n).format(v).replace(",", "x").replace(".", ",").replace("x", ".")
def pz(v, n=1): return ("+" if round(v, n) > 0 else "−" if round(v, n) < 0 else "") + zahl(abs(v), n) + "\u00a0%"
def wann(t): d = datetime.fromtimestamp(t, BERLIN); return "%s, %d. %s um %d:%02d Uhr" % (TAG[d.weekday()], d.day, MON[d.month - 1], d.hour, d.minute)


def krypto(p, jetzt):
    D, M = lies(p, "daten.json"), lies(p, "muenzen.json"); o = {"m": [], "z": []}; m = (M or {}).get("m") or {}
    if D and D.get("px"): m = {**m, "btc": {**(m.get("btc") or {}), "px": D["px"], "chg": D.get("chg") or 0}}
    for k, n in (("btc", "Bitcoin"), ("eth", "Ethereum"), ("sol", "Solana")):
        if m.get(k) and m[k].get("px"): o["m"].append([k, n, m[k]["px"], m[k].get("chg") or 0])
    b = m.get("btc") or {}
    if b.get("eq") and b.get("st"):
        r = 100 * (b["eq"] / b["st"] - 1); v = b.get("vorn"); o["vorn"] = v[0] if v else ""; o["r"] = round(r, 2); o["z"].append(["krypto.html#bots", "Alle Bots zusammen: %s" % pz(r), "Spielgeld, %s $ von %s $.%s" % (zahl(b["eq"]), zahl(b["st"]), (" Vorn liegt %s, gerade etwa bei null." % v[0] if abs(v[1]) < .05 else " Vorn liegt %s mit %s." % (v[0], pz(v[1]))) if v and v[1] is not None else "")])
    if not D: return o if o["m"] else None
    if datetime.fromtimestamp(jetzt, BERLIN).day <= 3:                                     # am Monatsanfang: Wer hat den Pokal gewonnen?
        import ki as KI
        s = next((x for x in KI.pokale(D) if not x[1]), None) if D.get("bots") else None
        if s: o["pokal"] = s[2][0][0]; o["z"].insert(1, ["krypto.html#bots/pokale", "Der Pokal für %s geht an %s" % (s[0].split()[0], s[2][0][0]), "%s in einem Monat, mehr als jeder andere Bot." % pz(s[2][0][1])])
    W = D.get("welt") or {}; f = next((x for x in W.get("lage") or [] if x.get("id") == "fng"), None)
    n = next((x for x in sorted(W.get("news") or [], key=lambda x: (-x.get("w", 0), -x["t"])) if jetzt - x["t"] < 86400), None)
    if n: o["z"].append(["krypto.html#news", n["ti"], n["q"]])
    t = next((x for x in sorted(W.get("termine") or [], key=lambda x: x["t"]) if x["t"] > jetzt and x.get("w")), None)
    if t and t["t"] - jetzt < 3 * 86400: o["z"].append(["krypto.html#termine", t["ti"], wann(t["t"]) + ". Die Bots machen davor und danach Pause."])
    if f: o["z"].append(["krypto.html#welt", "Angst und Gier: " + f["v"], f.get("s", "")])
    l = next((x for x in W.get("lage") or [] if x.get("id") == "t200"), None)
    if l and len(o["z"]) < 3: o["z"].append(["krypto.html#welt", l["n"] + ": " + l["v"], l.get("s", "")])
    return o


def aktien(p, jetzt):
    A, D = lies(p, "aktien.json"), lies(p, "daten.json"); o = {"m": [], "z": []}
    for i, n in (("spx", "S&P 500"), ("ndq", "Nasdaq"), ("gold", "Gold")):
        x = next((y for y in ((D or {}).get("welt") or {}).get("lage") or [] if y.get("id") == i and y.get("t1") is not None), None)
        if x: o["m"].append([i, n, x["v"], x["t1"]])
    if not A: return o if o["m"] else None
    br = sorted((b for b in A.get("br") or [] if b[1] >= 15 and b[3] is not None), key=lambda b: -b[3])
    if br: o["stark"] = br[0][0]; o["z"].append(["aktien.html#markt", "Stärkste Branche: " + br[0][0], "%s im letzten Monat, gemessen an %s Aktien.%s" % (pz(100 * br[0][3], 0), zahl(br[0][1]), " Danach %s mit %s." % (br[1][0], pz(100 * br[1][3], 0)) if len(br) > 1 else "")])
    n = next((x for x in A.get("news") or [] if jetzt - x[0] < 2 * 86400), None)
    if n: o["z"].append(["aktien.html#news", n[2], n[4]])
    t = next((x for x in A.get("termine") or [] if x[0] > jetzt), None)
    if t: o["z"].append(["aktien.html#termine", t[1], wann(t[0]) + ". " + t[2]])
    return o


def reisen(p, jetzt):
    R, H, V = lies(p, "reisen.json"), lies(p, "reisen/hotels.json"), lies(p, "reisen/verlauf.json"); o = {"z": []}
    if not R: return o
    tag = datetime.fromtimestamp(jetzt, BERLIN); mo = (tag.month - 1 + (tag.day > 20)) % 12; W = []          # ab dem 21. zaehlt schon der naechste Monat
    for x in R["orte"]:
        w = x.get("w")
        if w and w[0][mo] >= 25 and w[3][mo] <= 8: W.append((w[0][mo] - w[3][mo] * .5, x, w))
    W.sort(key=lambda q: -q[0]); L, da = [], set()
    for _, x, w in W:
        if x["l"] not in da: da.add(x["l"]); l = R["laender"][x["l"]]["n"]; L.append("%s %d°" % (x["n"] if l in x["n"] else "%s (%s)" % (x["n"], l), round(w[0][mo])))
    if L: o["z"].append(["reisen.html#wetter", "Im %s ist es hier warm" % MON[mo], ", ".join(L[:3]) + "."])
    if H and V and V.get("w"):
        sp = {k: i for i, k in enumerate(H["sp"])}; nr = {d: i for i, d in enumerate(H["w"][sp["d"]])}; best = None
        for d, (von, l) in V["w"].items():
            i = nr.get(int(d)) if str(d).isdigit() else None; pr = preise(l)
            if i is None or not pr or von * 86400 < jetzt: continue
            r = 100 * (pr[1] / pr[0] - 1)
            if r <= -5 and (best is None or r < best[0]): best = (r, H["w"][sp["n"]][i], R["orte"][H["w"][sp["z"]][i]], pr, d)
        if best: o["z"].append(["reisen.html#hotels/" + str(best[4]), "%s ist %d\u00a0%% billiger" % (best[1], round(-best[0])), "%s, jetzt %s\u00a0€ statt %s\u00a0€ pro Nacht." % (best[2]["n"], zahl(best[3][1]), zahl(best[3][0]))])
    return o


WARM = 19                                                                            # Grad: ab da gilt ein Ort als warm
MUENCHEN = ["", "München", 48.137, 11.575, None, 519]                                # zu Hause: Kennung (leer, kein Reiseziel), Name, Lage, uebliche Temperatur, Hoehe


def _weit(o):
    """Luftlinie von Muenchen in km"""
    a, b, c, d = (math.radians(x) for x in (MUENCHEN[2], MUENCHEN[3], o["p"][0], o["p"][1]))
    return 12742 * math.asin(math.sqrt(math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2))


def _sicher(R, o): return ((R["laender"].get(o["l"]) or {}).get("hin") or [0])[0] != 3      # keine Tipps fuer Laender mit einer Reisewarnung des Auswaertigen Amts


def _los(*t): return hashlib.md5("|".join(str(x) for x in t).encode()).hexdigest()      # feste Mischung: jeden Tag dieselbe fuer alle


def _dort(H, z):
    """Wo an einem Ziel die meisten Hotels stehen, sonst None. Die Mitte einer Insel ist oft ein Berg, dort waere es viel zu kalt."""
    if not H: return None
    s = dict(zip(H["sp"], H["w"])); P = [(s["la"][i], s["lo"][i]) for i, x in enumerate(s["z"]) if x == z and s["la"][i] and s["lo"][i]][:150]
    return max(P, key=lambda a: sum(1 for b in P if abs(a[0] - b[0]) < .06 and abs(a[1] - b[1]) < .07)) if len(P) > 4 else None


def wetterorte(p, jetzt):
    """Fuer das Wetter auf der Startseite: Muenchen und zwei bekannte Orte am Meer, hoechstens etwa fuenf Flugstunden weg, an denen es in diesem Monat angenehm warm und meistens trocken ist.
    Jeden Tag zwei andere aus zwei Laendern. Danach stehen die uebliche Hoechsttemperatur im Monat, falls die Vorhersage einmal nicht laedt, und die Hoehe: Alle liegen am Meer."""
    R, H = lies(p, "reisen.json") or {}, lies(p, "reisen/hotels.json"); t = datetime.fromtimestamp(jetzt, BERLIN); m = t.month - 1; L = []; nr = {o.get("id"): i for i, o in enumerate(R.get("orte") or [])}
    for o in R.get("orte") or []:
        if o.get("w") and "s" in (o.get("art") or "") and (o.get("nh") or 0) >= 60 and o["w"][0][m] >= WARM and _weit(o) < 3900 and _sicher(R, o): L.append((abs(o["w"][0][m] - 27) + o["w"][3][m] * .5, o))
    L = [o for _, o in sorted(L, key=lambda q: q[0])[:12]]; L.sort(key=lambda o: _los(t.toordinal(), o["id"])); da, l = set(), [MUENCHEN]
    for o in L:
        if o["l"] not in da and len(l) < 3: da.add(o["l"]); a = _dort(H, nr[o["id"]]) or o["p"]; l.append([o["id"], o["n"].split(" und ")[0].split(" (")[0], round(a[0], 3), round(a[1], 3), round(o["w"][0][m]), 15])
    return l


def haus_des_tages(p, jetzt):
    """Jeden Tag ein anderes Haus aus einem anderen Land, von Muenchen hoechstens etwa fuenf Flugstunden weg: Villa, Ferienhaus oder Ferienwohnung mit sehr guten Bewertungen, Bild und Preis.
    Rueckgabe: das von heute und die naechsten sieben, fuer "Noch eins"."""
    R, H = lies(p, "reisen.json"), lies(p, "reisen/hotels.json")
    if not R or not H: return []
    s = dict(zip(H["sp"], H["w"])); nah = {i for i, o in enumerate(R["orte"]) if o.get("p") and _weit(o) < 3700 and _sicher(R, o)}; C = {}
    for i, z in enumerate(s["z"]):
        if z in nah and s["a"][i] in (3, 5, 6) and s["b"][i] and s["p"][i] and (s["r"][i] or 0) >= 4.5 and (s["c"][i] or 0) >= 20: C.setdefault(R["orte"][z]["l"], []).append(i)
    for l in C.values(): l.sort(key=lambda i: _los(s["d"][i]))
    if not C: return []
    tag, l = datetime.fromtimestamp(jetzt, BERLIN).toordinal(), []
    for k in range(8):
        runde, n = divmod(tag + k, len(C)); c = sorted(C, key=_los)[n]; i = C[c][runde % len(C[c])]; o = R["orte"][s["z"][i]]; land = R["laender"][c]["n"]
        l.append([s["d"][i], s["n"][i], o["n"] if land in o["n"] else "%s, %s" % (o["n"], land), s["r"][i], s["c"][i], s["b"][i], s["p"][i], (s["e"][i] or 0) & 32767])
    return l


def preise(l):
    """Aus [Tag, Preis, Tage danach, Preis, ...]: (Mitte der letzten 14 Tage ohne heute, Preis heute) oder None. 0 heisst kein Angebot."""
    if len(l) < 4 or not l[-1]: return None
    t, P = 0, []
    for i in range(0, len(l), 2): t += l[i]; P.append((t, l[i + 1]))
    e = P[-1][0]; w = []
    for i, (a, v) in enumerate(P): w += [v] * max(0, min(e, P[i + 1][0] if i + 1 < len(P) else a) - max(a, e - 14)) if v else []
    if e - P[0][0] < 2 or not w: return None
    w.sort(); return w[len(w) // 2], P[-1][1]


def _vor(kerzen, t, laenge):
    """Schlusskurs der letzten Kerze, die zum Zeitpunkt t schon fertig war"""
    w = None
    for k in kerzen or []:
        if k[0] + laenge > t: break
        w = k[4]
    return w


def woche(p, jetzt):
    """Wochenrueckblick fuer die Startseite, von Montag bis Sonntag. Es gibt ihn am Sonntag und noch am Montagvormittag, sonst None. Das Wetter der Woche und die Abstimmung holt die Seite selbst."""
    d = datetime.fromtimestamp(jetzt, BERLIN)
    if d.weekday() != 6 and (d.weekday() or d.hour >= 12): return None
    so = d.date() - timedelta(days=(d.weekday() + 1) % 7); mo = so - timedelta(days=6); o = {"von": mo.isoformat(), "bis": so.isoformat()}; ab = jetzt - 7 * 86400
    D, A, V = lies(p, "daten.json"), lies(p, "aktien.json"), lies(p, "reisen/verlauf.json")
    if D and D.get("bots"):
        k = o["krypto"] = {"m": [], "t": []}; B = [b for b in D["bots"] if b.get("d7") is not None]; X = sorted((b for b in B if b["g"] != "kontrolle"), key=lambda b: -b["d7"])
        if B: k["summe"] = round(sum(b["d7"] for b in B), 2); k["n"] = len(B)
        if X and X[0]["d7"] - X[-1]["d7"] > .05: k["best"], k["schwach"] = ([b["n"].split(" (")[0], b["d7"], b["id"]] for b in (X[0], X[-1]))
        T = [t for b in D["bots"] for t in b.get("tr") or [] if t[4] > ab]; k["trades"] = [len(T), sum(t[6] > 0 for t in T)]
        for f, n in (("daten.json", "Bitcoin"), ("daten-eth.json", "Ethereum"), ("daten-sol.json", "Solana")):
            E = lies(p, f) or {}; w = _vor(E.get("k4"), E.get("kurs_ts", 0) - 7 * 86400, 14400)
            if w and E.get("px"): k["m"].append([n, round(100 * (E["px"] / w - 1), 2)])
        for i in range(7):                                                                 # Bitcoin Tag fuer Tag, deutsche Zeit
            t0 = datetime.combine(mo + timedelta(days=i), datetime.min.time(), BERLIN).timestamp(); a, e = _vor(D.get("k4"), t0, 14400), _vor(D.get("k4"), min(t0 + 86400, D["kurs_ts"]), 14400)
            if t0 + 86400 >= D["kurs_ts"] and t0 < D["kurs_ts"]: e = D["px"]
            k["t"].append(round(100 * (e / a - 1), 2) if a and e and t0 < D["kurs_ts"] else None)
    if A and A.get("sp"):
        w = dict(zip(A["sp"], A["w"])); S = {}; G = []
        for i, m in enumerate(w["m"]):
            x = w["r5"][i]
            if x is None or not m & 8 or m & (32 | 64 | 128): continue                      # gut handelbar, keine alten Kurse, keine zweite Notierung, keine Fonds (siehe aktien.py)
            S.setdefault(w["sek"][i], []).append(x)
            if m & 1 and (w["kap"][i] or 0) >= 40: G.append((x, w["n"][i], w["s"][i]))
        l = sorted(((A["sektoren"][k], round(100 * sum(v) / len(v), 2)) for k, v in S.items() if len(v) >= 15 and A["sektoren"][k] != "Sonstige"), key=lambda q: -q[1]); G.sort()
        if len(l) > 3: o["aktien"] = {"s": l, "hoch": [G[-1][1], round(100 * G[-1][0], 1), G[-1][2]] if G else None, "tief": [G[0][1], round(100 * G[0][0], 1), G[0][2]] if G else None}
    H = [preis_woche(l) for _, l in ((V or {}).get("w") or {}).values()]; H = [x for x in H if x]
    if len(H) >= 30: o["hotels"] = [sum(x < -.03 for x in H), sum(x > .03 for x in H), len(H)]
    N = {}
    for t, n in [(x["t"], x["ti"]) for x in ((D or {}).get("welt") or {}).get("termine") or [] if x.get("w")] + [(x[0], x[1]) for x in (A or {}).get("termine") or []]:
        if jetzt < t < jetzt + 7.5 * 86400: N.setdefault(datetime.fromtimestamp(t, BERLIN).date().isoformat(), [t, n])
    o["bald"] = sorted(N.values())[:3]
    return o


def preis_woche(l):
    """Um wie viel hat sich ein Hotelpreis in den letzten sieben Tagen veraendert? l wie bei preise()."""
    if len(l) < 4 or not l[-1]: return None
    t, P = 0, []
    for i in range(0, len(l), 2): t += l[i]; P.append((t, l[i + 1]))
    a = [v for d, v in P if d <= P[-1][0] - 7]
    return P[-1][1] / a[-1] - 1 if a and a[-1] else None


def bau():
    h = hashlib.sha1()
    for n in DATEIEN: h.update((WEB / n).read_bytes())
    return h.hexdigest()[:10]


def daten(ordner, jetzt=None):
    p = Path(ordner); jetzt = int(jetzt or time.time()); o = {"v": 1, "ts": jetzt, "bau": bau()}
    for k, f in (("krypto", krypto), ("aktien", aktien), ("reisen", reisen)):
        try: o[k] = f(p, jetzt)
        except Exception as e: o[k] = None; print("Heute: %s fehlt (%s)" % (k, e)); traceback.print_exc(limit=2, file=sys.stdout)
    for k, f in (("haus", lambda: haus_des_tages(p, jetzt)), ("wetter", lambda: wetterorte(p, jetzt)), ("woche", lambda: woche(p, jetzt))):
        try: o[k] = f()
        except Exception as e: o[k] = None; print("Heute: %s fehlt (%s)" % (k, e)); traceback.print_exc(limit=2, file=sys.stdout)
    return o


def html(o):
    import seite as SE
    lies_ = lambda n: (WEB / n).read_text(encoding="utf-8"); css = "\n".join(lies_(n) for n in ("seite.css", "heute.css", "hell.css", "konto.css", "himmel.css")).replace("__SCHRIFT_TAFEL__", SE._b64("tafel.woff2")).replace("__SCHRIFT_TEXT__", SE._b64("text.woff2"))
    return lies_("heute.html").replace("/*CSS*/", css).replace("/*HANDY*/", SE.handy()).replace("/*APP*/", lies_("eigener.js") + "\n" + lies_("heute.js")).replace("__DATEN__", json.dumps(o, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/"))


def film():
    """film.js: der Film beim Oeffnen, mit den 3D-Bausteinen vom Krypto-Haus. Die Startseite laedt ihn nur, wenn er dran ist (einmal am Tag)."""
    return "\n;\n".join((WEB / n).read_text(encoding="utf-8") for n in ("three.min.js", "haus.js", "figur.js", "film.js"))


def html_app():
    """app.html: NecroBull als App auf iPhone und Android holen. Gleiche Schrift und Farben wie die Startseite, keine Zahlen."""
    import seite as SE
    lies_ = lambda n: (WEB / n).read_text(encoding="utf-8"); css = "\n".join(lies_(n) for n in ("seite.css", "heute.css", "hell.css")).replace("__SCHRIFT_TAFEL__", SE._b64("tafel.woff2")).replace("__SCHRIFT_TEXT__", SE._b64("text.woff2"))
    return lies_("app.html").replace("/*CSS*/", css).replace("/*HANDY*/", lies_("handy.js"))


def html_wahl():
    """abstimmung.html: das Einzige, was jemand mit dem Familien-Link sieht. Welche Abstimmung es ist, steht hinter dem # im Link, geladen wird sie vom Dienst."""
    import seite as SE
    lies_ = lambda n: (WEB / n).read_text(encoding="utf-8"); css = "\n".join(lies_(n) for n in ("seite.css", "wahl.css", "hell.css", "konto.css", "himmel.css")).replace("__SCHRIFT_TAFEL__", SE._b64("tafel.woff2")).replace("__SCHRIFT_TEXT__", SE._b64("text.woff2"))
    return lies_("abstimmung.html").replace("/*CSS*/", css).replace("/*HANDY*/", SE.handy()).replace("/*WAHL*/", lies_("wahl.js"))


def html_spiel():
    """spiel.html: das Mini-Spiel "Bullenlauf" mit der eigenen Figur auf dem Bullen. Die 3D-Bausteine sind dieselben wie im Krypto-Haus."""
    import seite as SE
    lies_ = lambda n: (WEB / n).read_text(encoding="utf-8"); css = "\n".join(lies_(n) for n in ("seite.css", "hell.css", "konto.css", "himmel.css", "spiel.css")).replace("__SCHRIFT_TAFEL__", SE._b64("tafel.woff2")).replace("__SCHRIFT_TEXT__", SE._b64("text.woff2"))
    return lies_("spiel.html").replace("/*CSS*/", css).replace("/*HANDY*/", SE.handy()).replace("/*THREE*/", lies_("three.min.js")).replace("/*APP*/", "\n".join(lies_(n) for n in ("haus.js", "feste.js", "figur.js", "spiel_kern.js", "spiel.js")))


def html_extra():
    """extra.html: die Zusatzseite des Chef-Kontos. Hier ist sie leer, ihr Inhalt kommt vom Dienst (ki_dienst/extra.js)."""
    import seite as SE
    lies_ = lambda n: (WEB / n).read_text(encoding="utf-8"); css = "\n".join(lies_(n) for n in ("seite.css", "hell.css", "konto.css", "himmel.css", "extra.css")).replace("__SCHRIFT_TAFEL__", SE._b64("tafel.woff2")).replace("__SCHRIFT_TEXT__", SE._b64("text.woff2"))
    return lies_("extra.html").replace("/*CSS*/", css).replace("/*HANDY*/", SE.handy()).replace("/*APP*/", lies_("extra.js"))


if __name__ == "__main__":
    p = Path(sys.argv[1] if len(sys.argv) > 1 else "public"); o = daten(p)
    (p / "heute.json").write_text(json.dumps(o, separators=(",", ":"), ensure_ascii=False), encoding="utf-8"); s = html(o); (p / "index.html").write_text(s, encoding="utf-8"); (p / "film.js").write_text(film(), encoding="utf-8"); (p / "app.html").write_text(html_app(), encoding="utf-8"); (p / "abstimmung.html").write_text(html_wahl(), encoding="utf-8"); (p / "spiel.html").write_text(html_spiel(), encoding="utf-8"); (p / "extra.html").write_text(html_extra(), encoding="utf-8")
    print("Heute: Startseite mit %d KB, %d Zeilen" % (len(s) // 1024, sum(len((o[k] or {}).get("z") or []) for k in ("krypto", "aktien", "reisen"))))
