"""Baut die Website NecroBull (Hochhaus mit Stockwerken) aus den Rechenergebnissen.

Die Seite ist eine einzige HTML-Datei: Vorlage und Programme liegen in bot/web/, die Daten kommen als `var D={...}` hinein.
Den Block `var D=` liest auch der Telegram-Bot (Daten/dashboard_info.py), darum bleiben die Felder ts, kerzen und regeln erhalten.
Nur Paper Trading, keine Anlageberatung."""
import base64, bisect, hashlib, json
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

import ki as KI
import profis as P
import profi_daten as PD
import welt as W

WEB = Path(__file__).resolve().parent / "web"
LIVE_AB = 1798243200        # 26.12.2026 01:00 Uhr: ab hier laufen die Profi-Bots live, davor sind ihre Trades mit echten Kursen nachgerechnet


def markt_und_feine_kerzen(ticks):
    """Startkerzen (2 Jahre OKX) plus Live-Kurse zu einem Markt verbinden, dazu 5-Minuten-Kerzen fuer Ein- und Ausstiege."""
    live = [k for k in P.kerzen_aus_ticks(ticks, P.H4)]
    if live and ticks[0][0] - live[0][0] > 900: live = live[1:]           # erste Kerze ist angeschnitten
    alt = PD.kerzen(); grenze = live[0][0] if live else 1 << 60
    if live and alt[-1][0] + P.H4 < grenze: print("Achtung: Luecke zwischen Startkerzen und Live-Kursen (%d Std)" % ((grenze - alt[-1][0]) // 3600 - 4))
    ab = max(grenze, alt[-1][0] + P.H4)                                    # wo beides da ist, gelten die Startkerzen
    return P.Markt(alt + [k for k in live if k[0] >= ab]), P.kerzen_aus_ticks(ticks, 300)


def archiv(konten):
    """Die 53 alten 15-Minuten-Regeln, nur noch als kurze Liste: [Name, Konto, Trades, gewonnen, groesster Rueckgang, offen]."""
    def schoen(n):
        for x, y in (("Waechter", "Wächter"), ("Rueck", "Rück"), ("Ruecks", "Rücks"), ("Beruehrung", "Berührung")): n = n.replace(x, y)
        return n
    return sorted([[schoen(a["n"]), a["g"], a["nt"], a["w"], a["dd"], 1 if a["off"] else 0] for a in (konten or {}).get("orig", [])], key=lambda a: -a[1])


def regeln_fuer_telegram(bots):
    """Format wie frueher: Trades = [Einstieg, Richtung, 1 Gewinn / 0 Verlust / 2 offen, Minuten, R, Kurs, Stop, Ziel]."""
    out = []
    for b in bots:
        if b["id"] == "arbitrage": continue
        t = [[x[0], x[1], 1 if x[6] > 0 else 0, int((x[4] - x[0]) / 60), x[10], x[2], x[8], x[9]] for x in b["tr"]] + [[o["t"], o["d"], 2, 0, None, o["e"], o["s"], o["z"]] for o in b["off"]]
        out.append({"name": b["n"], "trades": t})
    return out


def daten(ticks, start_ts, funding_verlauf, funding_jetzt, konten_alt, tz, jetzt, welt=None):
    m, fein = markt_und_feine_kerzen(ticks); px = ticks[-1][1]; ts = ticks[-1][0]
    sperren = [(t - P.SPERRE_VOR, t + P.SPERRE_NACH) for t, _ in W.feste_termine()]
    bots = P.rechne_alle(m, fein, start_ts, funding_verlauf, sperren, PD.LANGZEIT)
    zeiten = [t for t, _ in ticks]; i24 = bisect.bisect_left(zeiten, ts - 86400); tag = [p for _, p in ticks[i24:]]
    k = m.k1; i = k.fertig(ts); s50, s200 = (k.sma(50)[i], k.sma(200)[i]) if i >= 200 else (None, None)
    j0 = bisect.bisect_left(zeiten, start_ts); hold = round(P.START * px / ticks[j0][1], 2) if j0 < len(ticks) else None
    rate = (funding_jetzt or {}).get("rate"); w = welt if welt is not None else W.lade(jetzt); r5 = lambda b: [int(b[0])] + [round(x, 1) for x in b[1:5]]
    return {"v": 3, "ts": int(jetzt), "stand": datetime.fromtimestamp(jetzt, tz).strftime("%d.%m.%Y %H:%M"), "kurs_ts": int(ts), "reset": int(start_ts), "live": LIVE_AB, "px": round(px, 1),
            "chg": round(100 * (px / ticks[i24][1] - 1), 2) if i24 < len(ticks) and ts - ticks[i24][0] > 80000 else None, "h24": round(max(tag), 1), "l24": round(min(tag), 1), "hold": hold,
            "atr": round(k.atr(14)[i]) if i > 14 else None, "s50": s50 and round(s50), "s200": s200 and round(s200), "marken": P.marken(m, px, ts),
            "k4": [r5(b) for b in zip(m.k4.t[-240:], m.k4.o[-240:], m.k4.h[-240:], m.k4.l[-240:], m.k4.c[-240:])],
            "k1": [r5(b) for b in zip(k.t[-420:], k.o[-420:], k.h[-420:], k.l[-420:], k.c[-420:])],
            "bots": bots, "hodl": PD.HODL, "jahre": PD.JAHRE,
            "regel": {"start": P.START, "risiko": P.RISIKO_PCT, "hebel": P.MAX_HEBEL, "bremse": P.BREMSE_JE, "geb": P.GEB_TAKER, "slip": P.SLIP, "vor": P.SPERRE_VOR // 60, "nach": P.SPERRE_NACH // 60, "heiss": P.FUND_HEISS, "kalt": P.FUND_KALT},
            "funding": {"rate": rate, "next": (funding_jetzt or {}).get("next"), "ih": (funding_jetzt or {}).get("ih"), "hist": [[int(a), b] for a, b in (funding_verlauf or [])[-90:]]},
            "welt": W.fuer_seite(w, jetzt, px, s50, s200, rate), "archiv": archiv(konten_alt),
            "kerzen": [r5(b) for b in P.kerzen_aus_ticks(ticks[-3 * 1440:], 900)], "regeln": regeln_fuer_telegram(bots)}


def _b64(name): return base64.b64encode((WEB / name).read_bytes()).decode("ascii")


def bau():
    """Kennung der Website-Dateien: Aendert sie sich, laden offene Seiten sich einmal neu."""
    h = hashlib.sha1()
    for n in ("seite.html", "seite.css", "hell.css", "konto.css", "himmel.css", "handy.js", "himmel.js", "klang.js", "konto.js", "app.js", "haus.js", "feste.js", "figur.js", "leben.js", "buero.js", "eigener.js", "buero_tafel.js", "buero.css", "ki.js"): h.update((WEB / n).read_bytes())
    return h.hexdigest()[:10]


def handy():
    """Programme, die auf jeder Seite vor allen anderen laufen: App und Aussehen (handy.js), Himmel und Wetter (himmel.js), Geräusche dazu (klang.js), Einloggen (konto.js). Hier kommt hinein, wo der Dienst ist und ob er schon Konten kann."""
    lies = lambda n: (WEB / n).read_text(encoding="utf-8")
    return lies("handy.js") + "\n" + lies("himmel.js") + "\n" + lies("klang.js") + "\n" + lies("konto.js").replace("__DIENST__", json.dumps(KI.dienst(), separators=(",", ":")).replace("</", "<\\/"))


def html(D):
    """Setzt Vorlage, Stil, Programme, Schriften und Daten zu einer Datei zusammen."""
    lies = lambda n: (WEB / n).read_text(encoding="utf-8")
    s = lies("seite.html").replace("/*CSS*/", (lies("seite.css") + lies("buero.css") + lies("hell.css") + lies("konto.css") + lies("himmel.css")).replace("__SCHRIFT_TAFEL__", _b64("tafel.woff2")).replace("__SCHRIFT_TEXT__", _b64("text.woff2")))
    js = json.dumps(D, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    return s.replace("/*HANDY*/", handy()).replace("/*THREE*/", lies("three.min.js")).replace("/*HAUS*/", "\n".join(lies(n) for n in ("haus.js", "feste.js", "figur.js", "buero.js", "leben.js"))).replace("/*APP*/", "\n".join(lies(n) for n in ("eigener.js", "buero_tafel.js", "app.js"))).replace("/*KI*/", lies("ki.js")).replace("__DATEN__", js)


def schreibe(D, ordner, mit_json=False):
    ordner.mkdir(parents=True, exist_ok=True); D["bau"] = bau(); D["ki"] = KI.adresse()
    (ordner / "Strategie-Dashboard.html").write_text(html(D), encoding="utf-8")
    if mit_json:                                    # nur online: die offene Seite holt sich damit neue Zahlen, ohne neu zu laden
        (ordner / "Strategie-Daten.json").write_text(json.dumps(D, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
        try: KI.schreibe(D, ordner, ZoneInfo("Europe/Berlin"))          # Wissen fuer den Knopf "KI fragen"
        except Exception as e: print("Achtung: Das Wissen fuer die KI fehlt (%s: %s). Die Seite selbst ist in Ordnung." % (type(e).__name__, e))
