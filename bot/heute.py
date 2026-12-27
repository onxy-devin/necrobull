"""NecroBull: Startseite "Heute". Laeuft bei GitHub als Letztes und fasst zusammen, was die anderen Programme gerade geschrieben haben.
Aufruf: python bot/heute.py public
Liest daten.json, muenzen.json, aktien.json, reisen.json, reisen/hotels.json, reisen/verlauf.json, reisen/auto.json und berge/. Fehlt etwas, fehlt nur dieser Teil.
Schreibt index.html (die Startseite, ohne 3D, darum schnell), app.html (als App aufs Handy holen), abstimmung.html (die Seite hinter dem Link der Familien-Abstimmung) und heute.json. Die Krypto-Seite liegt daneben als krypto.html."""
import hashlib, json, sys, time, traceback
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

WEB = Path(__file__).resolve().parent / "web"; BERLIN = ZoneInfo("Europe/Berlin")
DATEIEN = ("heute.html", "seite.css", "heute.css", "hell.css", "konto.css", "himmel.css", "handy.js", "himmel.js", "konto.js", "heute.js", "app.html")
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
        r = 100 * (b["eq"] / b["st"] - 1); v = b.get("vorn"); o["vorn"] = v[0] if v else ""; o["z"].append(["krypto.html#bots", "Alle Bots zusammen: %s" % pz(r), "Spielgeld, %s $ von %s $.%s" % (zahl(b["eq"]), zahl(b["st"]), (" Vorn liegt %s, gerade etwa bei null." % v[0] if abs(v[1]) < .05 else " Vorn liegt %s mit %s." % (v[0], pz(v[1]))) if v and v[1] is not None else "")])
    if not D: return o if o["m"] else None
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


SUEDTIROL, KURZ = "Südtirol", {"meran": "Meran", "seiseralm": "Seiser Alm", "weinstrasse": "Weinstraße", "dreizinnen": "Drei Zinnen", "kronplatz": "Kronplatz", "eggental": "Eggental", "bozen": "Bozen", "brixen": "Brixen"}


def kurzname(o): return KURZ.get(o["id"]) or o["n"].split(",")[0].split(" und ")[0]


def haus_des_tages(p, jetzt):
    """Jeden Tag ein anderes Haus in Suedtirol, das laut eigener Website eine Sauna hat. Die Reihenfolge ist fest gemischt, so kommen alle dran. Rueckgabe: das von heute und die naechsten sieben, fuer "Noch eins"."""
    L = {}
    for o in (lies(p, "berge.json") or {}).get("orte") or []:
        if o.get("r") != SUEDTIROL: continue
        for u in (lies(p, "berge/%s.json" % o["id"]) or {}).get("u") or []:
            if len(u) > 12 and u[8] and u[10] in (3, 5, 6) and u[12] and u[12] & 4096 and u[4] and u[4] >= 4.3 and u[5] >= 5: L.setdefault(u[0], [u[0], u[2], kurzname(o), u[4], u[5], u[8], u[11] or 0, u[12] & 32767])
    l = sorted(L.values(), key=lambda h: hashlib.md5(str(h[0]).encode()).hexdigest()); i = datetime.fromtimestamp(jetzt, BERLIN).toordinal()
    return [l[(i + k) % len(l)] for k in range(min(8, len(l)))]


def urlaub(p):
    """Fuer den Countdown: je Gegend in Suedtirol, wie warm und sonnig es dort in jedem Monat ist und wie lange man mit dem Auto faehrt."""
    R, A = lies(p, "reisen.json"), (lies(p, "reisen/auto.json") or {}).get("z") or {}; g = lambda l: [round(x) for x in l]
    if not R: return None
    l = [[o["id"], kurzname(o), o["p"][0], o["p"][1], o.get("hoch") or 0, g(o["w"][0]), g(o["w"][2]), (A.get(o["id"]) or [None, None])[1]] for o in R["orte"] if o.get("r") == SUEDTIROL and o.get("w")]
    return {"o": l, "s": [[x[0], x[1]] for x in R.get("start") or []]} if l else None


def preise(l):
    """Aus [Tag, Preis, Tage danach, Preis, ...]: (Mitte der letzten 14 Tage ohne heute, Preis heute) oder None. 0 heisst kein Angebot."""
    if len(l) < 4 or not l[-1]: return None
    t, P = 0, []
    for i in range(0, len(l), 2): t += l[i]; P.append((t, l[i + 1]))
    e = P[-1][0]; w = []
    for i, (a, v) in enumerate(P): w += [v] * max(0, min(e, P[i + 1][0] if i + 1 < len(P) else a) - max(a, e - 14)) if v else []
    if e - P[0][0] < 2 or not w: return None
    w.sort(); return w[len(w) // 2], P[-1][1]


def bau():
    h = hashlib.sha1()
    for n in DATEIEN: h.update((WEB / n).read_bytes())
    return h.hexdigest()[:10]


def daten(ordner, jetzt=None):
    p = Path(ordner); jetzt = int(jetzt or time.time()); o = {"v": 1, "ts": jetzt, "bau": bau()}
    for k, f in (("krypto", krypto), ("aktien", aktien), ("reisen", reisen)):
        try: o[k] = f(p, jetzt)
        except Exception as e: o[k] = None; print("Heute: %s fehlt (%s)" % (k, e)); traceback.print_exc(limit=2, file=sys.stdout)
    for k, f in (("haus", lambda: haus_des_tages(p, jetzt)), ("urlaub", lambda: urlaub(p))):
        try: o[k] = f()
        except Exception as e: o[k] = None; print("Heute: %s fehlt (%s)" % (k, e)); traceback.print_exc(limit=2, file=sys.stdout)
    return o


def html(o):
    import seite as SE
    lies_ = lambda n: (WEB / n).read_text(encoding="utf-8"); css = "\n".join(lies_(n) for n in ("seite.css", "heute.css", "hell.css", "konto.css", "himmel.css")).replace("__SCHRIFT_TAFEL__", SE._b64("tafel.woff2")).replace("__SCHRIFT_TEXT__", SE._b64("text.woff2"))
    return lies_("heute.html").replace("/*CSS*/", css).replace("/*HANDY*/", SE.handy()).replace("/*APP*/", lies_("heute.js")).replace("__DATEN__", json.dumps(o, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/"))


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


if __name__ == "__main__":
    p = Path(sys.argv[1] if len(sys.argv) > 1 else "public"); o = daten(p)
    (p / "heute.json").write_text(json.dumps(o, separators=(",", ":"), ensure_ascii=False), encoding="utf-8"); s = html(o); (p / "index.html").write_text(s, encoding="utf-8"); (p / "app.html").write_text(html_app(), encoding="utf-8"); (p / "abstimmung.html").write_text(html_wahl(), encoding="utf-8")
    print("Heute: Startseite mit %d KB, %d Zeilen" % (len(s) // 1024, sum(len((o[k] or {}).get("z") or []) for k in ("krypto", "aktien", "reisen"))))
