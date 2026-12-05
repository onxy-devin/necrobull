"""Marktphasen-Erkennung fuer das Strategie-Labor (nur Paper Trading, keine Anlageberatung).

Idee: Trendregeln verdienen in Trends und verlieren in Seitwaertsphasen. Umkehrregeln (Gegenbewegung) sind es umgekehrt.
Darum erkennt der Bot bei jeder 15-Minuten-Kerze die aktuelle Marktphase, zeigt, wie jede Regel in jeder Phase abschneidet,
und testet einen Phasen-Filter: Trendregeln handeln nur in Trendphasen, Umkehrregeln nur in Seitwaertsphasen.

Ehrlichkeit: Die Zuordnung (Trend gegen Umkehr) und die Schwellen (ADX 25 und 20) stehen VORHER fest (Lehrbuchwerte von J. Welles Wilder).
Sie werden nicht an den Daten angepasst. So kann der Filter nicht auf die Vergangenheit "zugeschnitten" werden.
Die Phase einer Kerze nutzt nur Daten bis zu dieser Kerze (kein Blick in die Zukunft)."""
from datetime import datetime

PHASEN = ["Trend aufwärts", "Trend abwärts", "Seitwärts ruhig", "Seitwärts unruhig", "Übergang"]
KURZ = ["Trend ↑", "Trend ↓", "Seitwärts ruhig", "Seitwärts unruhig", "Übergang"]
ADX_AN = 25.0         # ab hier beginnt ein Trend (Wilder: ueber 25 = starker Trend)
ADX_AUS = 20.0        # darunter endet der Trend (Wilder: unter 20 = kein Trend). Dazwischen bleibt die alte Einstufung (Hysterese).
VOL_HOCH = 1.2        # Seitwaerts "unruhig", wenn die Schwankung (ATR in % vom Kurs) 20 % ueber dem Median der letzten 96 Kerzen liegt
FENSTER = 96          # 96 Kerzen = 24 Stunden
WARMUP = 60           # so viele Kerzen Vorlauf, bevor eine Phase vergeben wird
MIN_N = 5             # unter so vielen Trades werden Tabellenwerte abgeblendet
ERLAUBT = {0: (0, 1), 1: (2, 3)}      # Trendregeln: Trendphasen. Umkehrregeln: Seitwaertsphasen (ruhig und unruhig).
GRUPPEN = ["Trendregeln", "Umkehrregeln", "Sonstige (Wächter, Zufall)"]

UMKEHR = ("RSI-Umkehr", "RSI(7)-Umkehr", "RSI 30/70", "Stochastik", "Bollinger-Rueckkehr", "Falscher Ausbruch", "Gummiband",
          "Grosse Kerze dagegen", "3 Kerzen in Folge: Umkehr", "Hammer", "Verschlingende Kerze")


def gruppe(name):
    """0 = Trend folgen, 1 = Umkehr / Gegenbewegung, 2 = sonstige (kein Phasen-Filter)."""
    if name.startswith(("Zufall", "Waechter")):
        return 2
    if name.startswith("Verschlingende Kerze mit Trend"):
        return 0
    if name.startswith(UMKEHR):
        return 1
    return 0


def klassifiziere(c, atr, adx, e20, e50):
    """Phase je Kerze: 0 Trend auf, 1 Trend ab, 2 Seitwaerts ruhig, 3 Seitwaerts unruhig, 4 Uebergang, -1 noch zu wenig Vorlauf.
    Benutzt fuer Kerze i nur Werte bis i."""
    out, trend = [], False
    for i in range(len(c)):
        if i < WARMUP or adx[i] <= 0:
            out.append(-1); continue
        if adx[i] >= ADX_AN:
            trend = True
        elif adx[i] < ADX_AUS:
            trend = False
        if trend:
            if e20[i] > e50[i] and c[i] > e50[i]:
                out.append(0)
            elif e20[i] < e50[i] and c[i] < e50[i]:
                out.append(1)
            else:
                out.append(4)
        elif adx[i] < ADX_AUS:
            vor = [atr[j] / c[j] for j in range(max(0, i - FENSTER), i + 1) if c[j]]
            med = sorted(vor)[len(vor) // 2] if vor else 0.0
            ratio = (atr[i] / c[i]) / med if (med and c[i]) else 1.0
            out.append(3 if ratio > VOL_HOCH else 2)
        else:
            out.append(4)
    return out


def filtere(regel, phase, erlaubt):
    """Die Regel entscheidet wie immer. Nur wenn die aktuelle Phase nicht passt, wird das Signal gestrichen."""
    erl = set(erlaubt)

    def f(d, i):
        return regel(d, i) if phase[i] in erl else None
    return f


def r_wert(x, fee):
    return (x["rr"] if x["ergebnis"] == "Ziel" else -1.0) - fee / x["risiko_pct"]


def je_phase(trades, pos, phase, fee):
    """[[Trades, Siege, Summe R] je Phase 0..4] fuer beendete Trades (Phase der Signal-Kerze)."""
    out = [[0, 0, 0.0] for _ in PHASEN]
    for x in trades:
        if x["ergebnis"] == "offen" or not x.get("risiko_pct"):
            continue
        i = pos.get(x["t"])
        if i is None or phase[i] < 0:
            continue
        o = out[phase[i]]
        o[0] += 1; o[1] += 1 if x["ergebnis"] == "Ziel" else 0; o[2] += r_wert(x, fee)
    return out


def _paar(o):
    return [o[0], None if not o[0] else round(o[2] / o[0], 3), None if not o[0] else round(100.0 * o[1] / o[0])]


def stat(trades, fee):
    zu = [x for x in trades if x["ergebnis"] != "offen" and x.get("risiko_pct")]
    n = len(zu)
    return n, (None if not n else sum(r_wert(x, fee) for x in zu) / n)


def daten(alle, gefiltert, konten_orig, konten_filter, k, phase, adx, e20, e50, atr, reset_ts, fee):
    """alle: [(name, trades)] Original-Regeln. gefiltert: [(name, trades, gruppe, name_original)].
    konten_*: Konto-Ergebnisse (kompakt) der Original- bzw. gefilterten Bots. Gibt das Dict fuer Dashboard und Notiz zurueck."""
    pos = {x[0]: i for i, x in enumerate(k)}
    seit = [i for i, x in enumerate(k) if x[0] >= reset_ts]
    i0 = seit[0] if seit else len(k)
    zaehl = [0] * len(PHASEN)
    for i in range(i0, len(k)):
        if phase[i] >= 0:
            zaehl[phase[i]] += 1
    summe = float(sum(zaehl)) or 1.0
    last = len(k) - 1
    code = phase[last]
    lauf = 0
    while last - lauf >= 0 and phase[last - lauf] == code:
        lauf += 1
    vor = [atr[j] / k[j][4] for j in range(max(0, last - FENSTER), last + 1) if k[j][4]]
    med = sorted(vor)[len(vor) // 2] if vor else 0.0
    jetzt = dict(code=code, adx=round(adx[last], 1), e20=round(e20[last], 1), e50=round(e50[last], 1), kurs=round(k[last][4], 1),
                 vol=None if not med else round((atr[last] / k[last][4]) / med, 2), seit=int(k[last - lauf + 1][0] - 900) if lauf and last - lauf + 1 >= 0 else None, kerzen=lauf)
    band = dict(t0=int(k[max(0, len(k) - 192)][0] - 900), c=phase[max(0, len(k) - 192):])
    # Regeln x Phasen
    regeln, pool = [], [[[0, 0, 0.0] for _ in PHASEN] for _ in GRUPPEN]
    for name, trades in alle:
        g = gruppe(name)
        pp = je_phase(trades, pos, phase, fee)
        for j in range(len(PHASEN)):
            for t in range(3):
                pool[g][j][t] += pp[j][t]
        regeln.append(dict(n=name, g=g, ph=[_paar(o) for o in pp]))
    gruppen = [dict(n=GRUPPEN[g], ph=[_paar(o) for o in pool[g]]) for g in range(len(GRUPPEN))]
    # beste und schlechteste Regeln je Phase
    top = []
    for j in range(len(PHASEN)):
        kand = [(r["ph"][j][1], r["ph"][j][0], r["n"]) for r in regeln if r["ph"][j][0] >= MIN_N and r["g"] != 2]
        kand.sort(key=lambda x: -x[0])
        top.append(dict(gut=[[n, c, rr] for rr, c, n in kand[:3]], schlecht=[[n, c, rr] for rr, c, n in kand[::-1][:3]]))
    # Phasen-Filter-Test
    ko0 = {a["n"]: a for a in konten_orig}
    ko1 = {a["n"]: a for a in konten_filter}
    orig = dict(alle)
    filt = []
    for name, trades, g, on in gefiltert:
        n0, r0 = stat(orig.get(on, []), fee)
        n1, r1 = stat(trades, fee)
        a0, a1 = ko0.get(on), ko1.get(name)
        filt.append(dict(n=name, o=on, g=g, n0=n0, r0=None if r0 is None else round(r0, 3), n1=n1, r1=None if r1 is None else round(r1, 3),
                         g0=None if not a0 else a0["g"], g1=None if not a1 else a1["g"], nt1=None if not a1 else a1["nt"], dd1=None if not a1 else a1["dd"]))
    echte = [f for f in filt if not f["n"].startswith("Zufall") and f["n0"] >= MIN_N and f["n1"] >= MIN_N and f["r0"] is not None and f["r1"] is not None]
    besser = sum(1 for f in echte if f["r1"] > f["r0"])
    zuf = [f for f in filt if f["n"].startswith("Zufall") and f["r1"] is not None]
    fazit = ""
    if echte:
        fazit = "Von %d Regeln mit genug Trades (mindestens %d vorher und nachher) ist das Ergebnis mit Phasen-Filter bei %d besser als ohne." % (len(echte), MIN_N, besser)
        z0 = next((f for f in orig_zufall(alle, fee)), None)
        if zuf:
            fazit += " Kontrollgruppe Zufall " + "; ".join("%s: Ø %+.2f R (%d Trades)" % (f["n"].replace("Zufall (Kontrollgruppe) ", ""), f["r1"], f["n1"]) for f in zuf) + "."
        if z0 is not None:
            fazit += " Zufall ohne Filter: Ø %+.2f R (%d Trades)." % (z0[1], z0[0])
    else:
        fazit = "Noch zu wenig Trades für einen Vergleich (mindestens %d vor und nach dem Filter nötig)." % MIN_N
    return dict(namen=PHASEN, kurz=KURZ, jetzt=jetzt, anteil=[round(100.0 * v / summe, 1) for v in zaehl], n_kerzen=int(summe), band=band,
                gruppen=gruppen, regeln=regeln, top=top, filter=filt, fazit=fazit, besser=besser, echte=len(echte), min_n=MIN_N,
                adx_an=ADX_AN, adx_aus=ADX_AUS, vol_hoch=VOL_HOCH, erlaubt={str(g): list(v) for g, v in ERLAUBT.items()}, gruppennamen=GRUPPEN)


def orig_zufall(alle, fee):
    for name, trades in alle:
        if name.startswith("Zufall"):
            n, r = stat(trades, fee)
            if r is not None:
                yield (n, r)


def notiz(ph, vault, tz, tage):
    """Obsidian-Notiz Marktphasen-Erkennung (wird bei jedem Lauf neu geschrieben)."""
    ordner = vault / "Lernen" / "Auswertung"; ordner.mkdir(parents=True, exist_ok=True)
    j = ph["jetzt"]
    z = ["---", "tags: [lernen, strategie-labor, marktphasen]", "datum: %s" % datetime.now(tz).strftime("%Y-%m-%d"), "---",
         "# Marktphasen-Erkennung", "",
         "Teil von [[00 Start hier]] - [[Strategie-Vergleich]] - [[Zufallsschutz]] - [[Kosten-Realismus]] - [[Trendfolge gegen Mean Reversion]] - [[Marktphasen]] - [[ADX]]", "",
         "Paper Trading, keine Anlageberatung. Stand %s. Datenbasis: %.1f Tage seit dem Reset. Die **Tages-Phasen** (Bullen-/Bärenmarkt) stehen in [[BTC-USDT-SWAP_Marktphasen]]." % (datetime.now(tz).strftime("%d.%m.%Y %H:%M"), tage), "",
         "## Warum Phasen?", "",
         "- Es gibt keine Regel, die immer funktioniert. Der Markt wechselt zwischen **Trend** und **Seitwärts**.",
         "- **Trendregeln** (Ausbruch, EMA-Kreuzung, MACD, Momentum, Supertrend) verdienen im Trend und verlieren seitwärts. Sie werden oft ausgestoppt, weil der Kurs hin und her läuft.",
         "- **Umkehrregeln** (RSI-Umkehr, Bollinger-Rückkehr, Gummiband) verdienen seitwärts und verlieren im Trend. Sie kaufen immer weiter gegen einen Kurs, der weiterläuft.",
         "- Die Idee: Jede Regel handelt nur in der Phase, die zu ihr passt. Siehe [[Trendfolge gegen Mean Reversion]].", "",
         "## Wie die Phase erkannt wird", "",
         "Die Phase wird bei **jeder 15-Minuten-Kerze** neu bestimmt. Es zählen nur Daten bis zu dieser Kerze (kein Blick in die Zukunft).", "",
         "| Phase | Bedingung |", "|---|---|",
         "| **Trend aufwärts** | ADX hat 25 erreicht und ist nicht unter 20 gefallen. EMA 20 über EMA 50 und Kurs über EMA 50. |",
         "| **Trend abwärts** | Wie oben, aber EMA 20 unter EMA 50 und Kurs unter EMA 50. |",
         "| **Seitwärts ruhig** | ADX unter 20 (kein Trend). Schwankung höchstens 20 % über dem Median der letzten 24 Stunden. |",
         "| **Seitwärts unruhig** | ADX unter 20, aber die Schwankung (ATR in % vom Kurs) liegt mehr als 20 % über dem Median der letzten 24 Stunden. |",
         "| **Übergang** | ADX zwischen 20 und 25 ohne laufenden Trend, oder Trend ohne klare EMA-Ordnung. Hier handelt der Filter nicht. |", "",
         "- **ADX** misst nur die **Stärke** eines Trends, nicht die Richtung. Siehe [[ADX]]. Über 25 gilt als Trend, unter 20 als kein Trend (Faustregel von J. Welles Wilder, dem Erfinder).",
         "- Zwischen 20 und 25 bleibt die alte Einstufung bestehen (**Hysterese**). So springt die Phase nicht bei jeder kleinen Schwankung hin und her.",
         "- Die Schwellen sind **Lehrbuchwerte** und wurden nicht an unseren Daten angepasst. Das schützt vor Zurechtbiegen ([[Overfitting]]).", "",
         "## Wie die Regeln eingeteilt sind", "",
         "- **Trendregeln:** alles, was dem Kurs folgt (EMA-Kreuzungen, MACD, Ausbrüche, Turtle, Keltner, Supertrend, Momentum, Trend + Rücksetzer, Verschlingende Kerze mit Trend).",
         "- **Umkehrregeln:** RSI-Umkehr, Stochastik, Bollinger-Rückkehr, Falscher Ausbruch, Gummiband, große Kerze dagegen, 3 Kerzen Umkehr, Hammer, Verschlingende Kerze.",
         "- **Sonstige:** Wächter-Varianten und die Zufalls-Kontrollgruppe (bekommen keinen Filter).", "",
         "## Jetzt", "",
         "- **Aktuelle Phase: %s** (seit %d Kerzen = %.1f Stunden)." % (PHASEN[j["code"]] if j["code"] >= 0 else "noch unklar", j["kerzen"], j["kerzen"] * 0.25),
         "- ADX %.1f, EMA 20 %.1f, EMA 50 %.1f, Kurs %.1f, Schwankung im Vergleich zum 24-Std-Median: %s." % (j["adx"], j["e20"], j["e50"], j["kurs"], "-" if j["vol"] is None else "%.2f x" % j["vol"]), "",
         "Anteil der Zeit seit dem Reset (%d Kerzen):" % ph["n_kerzen"], ""]
    for nm, a in zip(PHASEN, ph["anteil"]):
        z.append("- %s: %.1f %%" % (nm, a))
    z += ["", "## Wer passt zu welcher Phase?", "",
          "Zusammen aller Regeln einer Gruppe. Ø R = durchschnittliches Ergebnis pro Trade nach Gebühren, Trades in Klammern. Unter %d Trades ist es Zufall (in Klammern kursiv)." % MIN_N, "",
          "| Gruppe | " + " | ".join(PHASEN) + " |", "|---|" + "---|" * len(PHASEN)]
    def zelle(c):
        n, r, q = c
        if not n:
            return "-"
        return ("%+.2f R (%d)" % (r, n)) if n >= MIN_N else "*%+.2f R (%d)*" % (r, n)
    for g in ph["gruppen"]:
        z.append("| %s | %s |" % (g["n"], " | ".join(zelle(c) for c in g["ph"])))
    z += ["", "**Was wir erwarten (Hypothese):** Trendregeln sind in den Trendphasen besser als seitwärts. Umkehrregeln sind seitwärts besser als im Trend. Ob das in unseren Daten stimmt, zeigt die Tabelle. Bei wenigen Tagen Daten kann sie auch das Gegenteil zeigen.", "",
          "## Beste und schlechteste Regeln je Phase (mit mindestens %d Trades)" % MIN_N, ""]
    for j_, (nm, t) in enumerate(zip(PHASEN, ph["top"])):
        z.append("**%s**" % nm)
        z.append("")
        if t["gut"]:
            z.append("- gut: " + "; ".join("%s (Ø %+.2f R, %d Trades)" % (n, r, c) for n, c, r in t["gut"]))
            z.append("- schlecht: " + "; ".join("%s (Ø %+.2f R, %d Trades)" % (n, r, c) for n, c, r in t["schlecht"]))
        else:
            z.append("- noch keine Regel mit genug Trades")
        z.append("")
    z += ["## Phasen-Filter-Test", "",
          "- Jede Trend- und Umkehrregel läuft **ein zweites Mal**, aber handelt nur in ihren passenden Phasen (Trendregeln in Trendphasen, Umkehrregeln seitwärts).",
          "- Die Regel selbst bleibt unverändert. Der Filter kann Signale nur **streichen**.",
          "- Die Zufalls-Kontrollgruppe läuft mit denselben Filtern mit. Wird sie durch den Filter genauso besser, ist es kein echter Gewinn, sondern Zufall.",
          "- Alle gefilterten Varianten zählen im [[Zufallsschutz]] als zusätzliche Versuche mit.", "",
          "**%s**" % ph["fazit"], "",
          "| Regel | Art | Ø R vorher | Trades vorher | Ø R mit Filter | Trades mit Filter | Guthaben vorher | Guthaben mit Filter |", "|---|---|---|---|---|---|---|---|"]
    def r(v):
        return "-" if v is None else "%+.2f" % v
    def gu(v):
        return "-" if v is None else "%.2f" % v
    for f in sorted(ph["filter"], key=lambda f: (1 if (f["n0"] < MIN_N or f["n1"] < MIN_N) else 0, -(f["r1"] if f["r1"] is not None else -9))):
        z.append("| %s | %s | %s | %d | %s | %d | %s | %s |" % (f["n"], GRUPPEN[f["g"]] if f["g"] < 2 else "Kontrolle", r(f["r0"]), f["n0"], r(f["r1"]), f["n1"], gu(f["g0"]), gu(f["g1"])))
    z += ["", "## Grenzen", "",
          "- Der Zeitraum ist kurz (%.1f Tage). Vielleicht kam nur eine oder zwei Phasen vor. Dann sind manche Tabellenfelder leer oder Zufall." % tage,
          "- ADX hinkt hinterher: Ein neuer Trend wird erst nach einigen Kerzen erkannt. Das ist der Preis für weniger Fehlalarme.",
          "- Phase und Regel-Einteilung sind **Vereinfachungen**. Manche Regeln (z. B. Trend + Rücksetzer) sind Mischungen.",
          "- Die Regeln einer Gruppe sind verwandt. Die Gruppen-Zahlen zählen dieselben Marktbewegungen mehrfach und sind nur Beschreibung, kein Beweis.",
          "- Ein Filter, der besser aussieht, muss erst den [[Zufallsschutz]] bestehen.", ""]
    (ordner / "Marktphasen-Erkennung.md").write_text("\n".join(z), encoding="utf-8")


# ---------------------------------------------------------------- Website (wird in strategie_labor.HTML eingesetzt)
HTML_KARTE = r"""<details class="card fold" id="pha" data-fk="pha"><summary>Marktphasen: Trend oder Seitwärts?</summary><style>#phab table{width:100%;border-collapse:collapse}#phab th,#phab td{padding:5px 8px;text-align:left;border-bottom:1px solid #1f1f1f;font-size:12px;vertical-align:middle}#phab th{color:#9b9b9b;font-weight:500}#phab .badge2{display:inline-block;padding:4px 10px;border-radius:12px;font-weight:600;font-size:13px}#phab .band{width:100%;height:34px;display:block}#phab .lg{display:flex;flex-wrap:wrap;gap:14px;margin:6px 0;font-size:12px}#phab .lg i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px}</style><div id="phab"></div></details>
"""

JS = r"""(function(){var box=document.getElementById("pha"),el=document.getElementById("phab"),P=D.phasen;if(!box||!el)return;
 if(!P){box.style.display="none";return}
 var FA=["#3ddc84","#ff5c5c","#6b7f86","#25c9d3","#3a3a3a"];
 function e(t){return String(t).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
 function nm(v,d){return v==null?"-":(v>0?"+":"")+v.toFixed(d==null?2:d)}
 function cl(v){return v>0?"pos":v<0?"neg":""}
 function zt(t){return new Date(t*1000).toLocaleString("de-DE",{day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"})}
 function cell(c){var n=c[0];if(!n)return '<td class="mut">-</td>';return '<td class="'+cl(c[1])+'"'+(n<P.min_n?' style="opacity:.5"':'')+'>'+nm(c[1])+' R <small class="mut">('+n+(c[2]!=null?", "+c[2]+" %":"")+')</small></td>'}
 function band(){var b=P.band,n=b.c.length,w=960,s="";b.c.forEach(function(c,i){s+='<rect x="'+(i*w/n).toFixed(2)+'" y="0" width="'+(w/n+0.6).toFixed(2)+'" height="34" fill="'+(c<0?"#111":FA[c])+'"/>'});
  return '<svg class="band" viewBox="0 0 '+w+' 34" preserveAspectRatio="none">'+s+'</svg><div class="hint" style="margin:2px 0">Die letzten 48 Stunden, eine Kerze = 15 Minuten. Links ältester Wert ('+zt(b.t0)+'), rechts jetzt.</div>'}
 function legend(){return '<div class="lg">'+P.namen.map(function(n,i){return '<span><i style="background:'+FA[i]+'"></i>'+n+' '+P.anteil[i].toFixed(0)+' %</span>'}).join("")+'</div>'}
 var h='<div class="hint">Der Markt wechselt zwischen <b>Trend</b> und <b>Seitwärts</b>. Trendregeln verdienen im Trend und verlieren seitwärts, Umkehrregeln umgekehrt. Hier siehst du die aktuelle Phase, wie jede Regel in jeder Phase abschneidet und ob ein Phasen-Filter hilft. Paper-Trading, keine Anlageberatung.</div>';
 var j=P.jetzt;
 h+='<div style="margin:10px 0"><span class="badge2" style="background:'+(j.code<0?"#222":FA[j.code])+';color:'+(j.code==0||j.code==3||j.code==2?"#000":"#fff")+'">'+(j.code<0?"noch unklar":P.namen[j.code])+'</span> <span class="mut">seit '+j.kerzen+' Kerzen ('+(j.kerzen/4).toFixed(1).replace(".",",")+' Std). ADX '+j.adx+' (Trend ab '+P.adx_an+', kein Trend unter '+P.adx_aus+'). EMA 20 '+Math.round(j.e20).toLocaleString("de-DE")+', EMA 50 '+Math.round(j.e50).toLocaleString("de-DE")+(j.vol!=null?', Schwankung '+j.vol.toFixed(2).replace(".",",")+' x vom 24-Std-Median':'')+'.</span></div>';
 h+=band()+legend();
 h+='<div class="hint">Anteil der Zeit seit dem Reset ('+P.n_kerzen+' Kerzen). ADX misst nur die <b>Stärke</b> eines Trends, nicht die Richtung. Die Schwellen 25 und 20 sind Lehrbuchwerte (Wilder) und wurden <b>nicht</b> an den Daten angepasst.</div>';
 h+='<div class="hint" style="margin-top:12px"><b>1. Wer passt zu welcher Phase?</b> Alle Regeln einer Gruppe zusammen. Ø R pro Trade nach Gebühren, in Klammern Trades und Trefferquote. Abgeblendet: unter '+P.min_n+' Trades (Zufall). <b>Erwartung:</b> Trendregeln besser im Trend, Umkehrregeln besser seitwärts. Ob das stimmt, zeigt die Tabelle.</div>';
 h+='<div class="tabs2"><table><thead><tr><th>Gruppe</th>'+P.namen.map(function(n){return '<th>'+n+'</th>'}).join("")+'</tr></thead><tbody>'+P.gruppen.map(function(g){return '<tr><td>'+e(g.n)+'</td>'+g.ph.map(cell).join("")+'</tr>'}).join("")+'</tbody></table></div>';
 h+='<div class="hint" style="margin-top:12px"><b>2. Phasen-Filter-Test.</b> Jede Trend- und Umkehrregel läuft ein zweites Mal und handelt nur in ihren passenden Phasen (Trendregeln in Trendphasen, Umkehrregeln seitwärts). Die Regel selbst bleibt unverändert, der Filter streicht nur. Die Zufalls-Kontrollgruppe läuft mit denselben Filtern mit: Wird sie genauso besser, ist es nur Zufall.</div>';
 h+='<div class="hint"><b>'+e(P.fazit)+'</b></div>';
 var dimF=function(f){return (f.n0<P.min_n||f.n1<P.min_n)?1:0};
 var F=P.filter.slice().sort(function(a,b){if(dimF(a)!=dimF(b))return dimF(a)-dimF(b);return (b.r1==null?-9:b.r1)-(a.r1==null?-9:a.r1)});
 h+='<div class="tabs2" style="max-height:380px;overflow:auto"><table><thead><tr><th>Regel</th><th>Art</th><th>Ø R vorher</th><th>Ø R mit Filter</th><th>Trades vorher → mit Filter</th><th>Guthaben vorher</th><th>Guthaben mit Filter</th></tr></thead><tbody>';
 if(!F.length)h+='<tr><td colspan="7" class="mut">Noch keine Daten.</td></tr>';
 F.forEach(function(f){var dim=(f.n0<P.min_n||f.n1<P.min_n)?' style="opacity:.5"':'';h+='<tr'+dim+'><td>'+e(f.n)+'</td><td>'+(f.g<2?P.gruppennamen[f.g]:"Kontrolle")+'</td><td class="'+cl(f.r0)+'">'+nm(f.r0)+'</td><td class="'+cl(f.r1)+'"><b>'+nm(f.r1)+'</b></td><td>'+f.n0+' → '+f.n1+'</td><td>'+(f.g0==null?"-":"$"+f.g0.toFixed(2))+'</td><td>'+(f.g1==null?"-":"$"+f.g1.toFixed(2))+'</td></tr>'});
 h+='</tbody></table></div>';
 h+='<div class="hint" style="margin-top:12px"><b>3. Beste und schlechteste Regeln je Phase</b> (mindestens '+P.min_n+' Trades).</div><div class="tabs2"><table><thead><tr><th>Phase</th><th>Gut</th><th>Schlecht</th></tr></thead><tbody>';
 P.top.forEach(function(t,i){var f=function(a){return a.length?a.map(function(x){return e(x[0])+' <small class="'+cl(x[2])+'">'+nm(x[2])+' R ('+x[1]+')</small>'}).join("<br>"):'<span class="mut">noch keine Regel mit genug Trades</span>'};h+='<tr><td><i style="display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:6px;background:'+FA[i]+'"></i>'+P.namen[i]+'</td><td>'+f(t.gut)+'</td><td>'+f(t.schlecht)+'</td></tr>'});
 h+='</tbody></table></div>';
 h+='<details style="margin-top:10px"><summary class="hint" style="cursor:pointer"><b>4. Alle Regeln in jeder Phase</b> (aufklappen)</summary><div class="tabs2" style="max-height:420px;overflow:auto"><table><thead><tr><th>Regel</th><th>Art</th>'+P.namen.map(function(n){return '<th>'+n+'</th>'}).join("")+'</tr></thead><tbody>'+P.regeln.map(function(r){return '<tr><td>'+e(r.n)+'</td><td>'+(r.g==0?"Trend":r.g==1?"Umkehr":"-")+'</td>'+r.ph.map(cell).join("")+'</tr>'}).join("")+'</tbody></table></div></details>';
 h+='<details class="warn" style="margin-top:10px"><summary>Grenzen</summary><ul><li>Kurzer Zeitraum: Vielleicht kam nur eine Phase vor, dann sind Felder leer oder Zufall.</li><li>ADX hinkt hinterher: Ein neuer Trend wird erst nach einigen Kerzen erkannt.</li><li>Die Einteilung in Trend- und Umkehrregeln ist eine Vereinfachung. Gruppen-Zahlen zählen dieselben Marktbewegungen mehrfach.</li><li>Ein besser aussehender Filter muss erst den <b>Zufallsschutz</b> bestehen (alle gefilterten Varianten zählen dort als zusätzliche Versuche).</li></ul></details>';
 el.innerHTML=h;box.open=!!fo("pha",0)})();
"""
