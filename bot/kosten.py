"""Kosten-Realismus fuer das Strategie-Labor (nur Paper Trading, keine Anlageberatung).

Was hier passiert:
1. Holt die echten Funding-Raten von OKX (oeffentlich, kein Schluessel) fuer BTC-USDT-SWAP.
2. Die Konten (konten.py) ziehen damit Funding ab oder schreiben es gut.
3. Aus den Konten wird eine Kosten-Uebersicht gebaut: Brutto, Gebuehren, Slippage, Funding, Netto je Bot,
   dazu Was-waere-wenn-Rechnungen (Schaetzung) und Hinweise, wenn Kosten den Gewinn auffressen.
Alles ist bei jedem Lauf neu berechnet, es wird nichts gespeichert (ausser einem kleinen Zwischenspeicher fuer den Fall, dass OKX gerade nicht antwortet)."""
import json, time
from datetime import datetime
from pathlib import Path

INSTRUMENT = "BTC-USDT-SWAP"
CACHE = Path.home() / ".cache" / "necrobull_funding.json"
CACHE_MAX_ALTER = 3 * 86400        # ein alter Zwischenspeicher gilt hoechstens 3 Tage

# Annahmen fuer die Was-waere-wenn-Tabelle (Gebuehr je Seite in %, Quelle: OKX-Gebuehrentabelle, Standardstufe)
SZENARIEN = [
    ("Aktuell (Taker 0,05 %, Slippage 0,02 %, echtes Funding)", 1.0, 1.0, 1.0),
    ("Mit Limit-Orders (Maker 0,02 % statt Taker 0,05 %)", 0.4, 1.0, 1.0),
    ("Spot-Gebühr 0,10 % statt Perpetual-Gebühr 0,05 %", 2.0, 1.0, 1.0),
    ("Harter Markt: Slippage 0,05 % statt 0,02 %", 1.0, 2.5, 1.0),
    ("Funding doppelt so hoch (Stress)", 1.0, 1.0, 2.0),
    ("Ohne Funding", 1.0, 1.0, 0.0),
    ("Ganz ohne Kosten (Traumwert, gibt es nicht)", 0.0, 0.0, 0.0),
]


def _holen(url):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "necrobull-dashboard"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode("utf-8"))


def lade_funding(ab_ts, seiten=3):
    """Funding-Verlauf von OKX als sortierte Liste (Zeitpunkt in Sekunden, Rate je Zeitpunkt) oder None.
    ab_ts: so weit zurueck soll der Verlauf mindestens reichen. Bei Fehlern wird der Zwischenspeicher genutzt."""
    roh = {}
    try:
        after = None
        for _ in range(seiten):
            url = "https://www.okx.com/api/v5/public/funding-rate-history?instId=%s&limit=100" % INSTRUMENT
            if after:
                url += "&after=%d" % after
            daten = _holen(url).get("data") or []
            if not daten:
                break
            for h in daten:
                roh[int(h["fundingTime"]) // 1000] = float(h.get("realizedRate") or h["fundingRate"])
            aeltest = min(int(h["fundingTime"]) for h in daten)
            if aeltest // 1000 <= ab_ts:
                break
            after = aeltest
    except Exception as e:
        print("Funding-Verlauf nicht abrufbar:", e)
    if roh:
        out = sorted(roh.items())
        try:
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            CACHE.write_text(json.dumps({"ts": int(time.time()), "daten": out}), encoding="utf-8")
        except Exception:
            pass
        return out
    try:
        c = json.loads(CACHE.read_text(encoding="utf-8"))
        if time.time() - c["ts"] <= CACHE_MAX_ALTER:
            print("Funding aus Zwischenspeicher (OKX gerade nicht erreichbar).")
            return [(int(t), float(r)) for t, r in c["daten"]]
    except Exception:
        pass
    return None


def _summe(liste, schluessel):
    return round(sum(a.get(schluessel, 0.0) or 0.0 for a in liste), 2)


def uebersicht(konten, funding, reset_ts):
    """Baut die Kosten-Uebersicht fuer Dashboard und Obsidian aus den Konten (benutzt die Felder br, sl, fu usw. aus konten_alle)."""
    def bot(a):
        kosten = round(a["geb"] + a["sl"] + a["fu"], 2)
        net = round(a["br"] - kosten, 2)                   # nur beendete Trades (die offene Position ist noch nicht entschieden)
        anteil = None if a["vol"] <= 0 else round(100.0 * kosten / a["vol"], 3)
        if not a["nt"]:
            hinweis = 0
        elif a["br"] <= 0:
            hinweis = 2          # schon vor den Kosten im Minus
        elif net <= 0:
            hinweis = 1          # Kosten fressen den ganzen Gewinn auf
        else:
            hinweis = 3          # bleibt trotz Kosten im Plus
        return dict(n=a["n"], nt=a["nt"], br=a["br"], geb=a["geb"], sl=a["sl"], fu=a["fu"], p=net, k=kosten, anteil=anteil, h=hinweis)

    out = dict(funding_ok=bool(funding), param=konten["param"])
    if funding:
        out["f_von"] = funding[0][0]; out["f_bis"] = funding[-1][0]; out["f_n"] = len(funding)
        raten = [r for _, r in funding]
        out["f_schnitt"] = sum(raten) / len(raten)
        out["f_max"] = max(raten); out["f_min"] = min(raten)
        out["f_deckt"] = bool(funding[0][0] <= reset_ts + 8 * 3600)    # reicht der Verlauf bis zum Reset zurueck?
    for key in ("orig", "lern"):
        liste = konten[key]
        out[key] = dict(
            bots=sorted((bot(a) for a in liste), key=lambda b: -b["p"]),
            br=_summe(liste, "br"), geb=_summe(liste, "geb"), sl=_summe(liste, "sl"), fu=_summe(liste, "fu"),
            p=round(_summe(liste, "br") - _summe(liste, "geb") - _summe(liste, "sl") - _summe(liste, "fu"), 2), gesamt=_summe(liste, "p"),
            trades=sum(a["nt"] for a in liste), fn=sum(a["fn"] for a in liste),
            fl=_summe(liste, "fl"), fs=_summe(liste, "fs"), vol=_summe(liste, "vol"))
    # Was-waere-wenn (Schaetzung: Kosten werden linear umgerechnet, der Zinseszins-Effekt auf die Positionsgroesse fehlt)
    sz = []
    liste = [a for a in konten["orig"] if a["nt"]]
    for name, fg, fs_, ff in SZENARIEN:
        summe, plus = 0.0, 0
        for a in liste:
            neu = a["br"] - fg * a["geb"] - fs_ * a["sl"] - ff * a["fu"]
            summe += neu; plus += 1 if neu > 0 else 0
        sz.append(dict(n=name, p=round(summe, 2), plus=plus, von=len(liste)))
    out["szen"] = sz
    return out


def euro(v):
    return "%+.2f" % (v + 0.0)


def notiz(ko, tage, vault, tz):
    """Obsidian-Notiz Kosten-Realismus (wird bei jedem Lauf neu geschrieben)."""
    ordner = vault / "Lernen" / "Auswertung"; ordner.mkdir(parents=True, exist_ok=True)
    P = ko["param"]; o = ko["orig"]
    jetzt = datetime.now(tz).strftime("%d.%m.%Y %H:%M")
    z = ["---", "tags: [lernen, strategie-labor, kosten, funding]", "datum: %s" % datetime.now(tz).strftime("%Y-%m-%d"), "---",
         "# Kosten-Realismus (Gebühren, Slippage, Funding)", "",
         "Teil von [[00 Start hier]] - [[Bot-Konten]] - [[Zufallsschutz]] - [[Marktphasen-Erkennung]] - [[Funding-Rate]] - [[Transaktionskosten]]", "",
         "Paper Trading, keine Anlageberatung. Stand %s. Datenbasis: %.1f Tage seit dem Reset." % (jetzt, tage), "",
         "## Warum das wichtig ist", "",
         "- Ein Bot kann vor Kosten gut aussehen und nach Kosten verlieren. Genau das passiert bei vielen kleinen Trades.",
         "- Bisher zogen die Konten nur Gebühren und Slippage ab. **Neu: Funding.**",
         "- Ohne Funding sehen die Ergebnisse besser aus, als sie bei OKX wären.", "",
         "## Was Funding ist (kurz)", "",
         "- Wir handeln den Perpetual Swap `BTC-USDT-SWAP`. Er hat kein Ablaufdatum.",
         "- Damit sein Preis nah am Spot-Preis bleibt, zahlen sich Long und Short alle 8 Stunden gegenseitig Geld: das **Funding**.",
         "- **Positive Rate:** Long zahlt an Short. **Negative Rate:** Short zahlt an Long.",
         "- Bezahlt wird nur, wer **genau zum Funding-Zeitpunkt** eine Position hält (00:00, 08:00, 16:00 UTC).",
         "- Betrag = Positionswert x Rate. Beispiel: 500 $ Position x 0,01 % = 0,05 $.",
         "- Unsere Bots halten höchstens 24 Stunden, also zahlen sie höchstens drei Mal.", "",
         "## So rechnen die Konten jetzt", "",
         "- Pro Trade zählen alle Funding-Zeitpunkte, die zwischen Einstieg (nicht eingeschlossen) und Ausstieg (eingeschlossen) liegen.",
         "- Es werden die **echten Raten von OKX** benutzt, nicht eine Annahme.",
         "- Basis ist der Positionswert beim Einstieg. Das ist eine kleine Näherung, weil OKX den aktuellen Wert nimmt.",
         "- Offene Positionen tragen das bisher angefallene Funding.",
         "- Gebühren (%.2f %% je Seite) und Slippage (%.2f %% je Seite, Annahme) bleiben wie bisher." % (P["gebuehr"], P.get("slip", 0.0)), ""]
    if ko["funding_ok"]:
        z += ["## Funding-Daten von OKX", "",
              "- %d Funding-Zeitpunkte geladen, von %s bis %s." % (ko["f_n"], datetime.fromtimestamp(ko["f_von"], tz).strftime("%d.%m.%Y %H:%M"), datetime.fromtimestamp(ko["f_bis"], tz).strftime("%d.%m.%Y %H:%M")),
              "- Rate pro Zeitpunkt: Schnitt %+.4f %%, kleinster Wert %+.4f %%, größter Wert %+.4f %%." % (100 * ko["f_schnitt"], 100 * ko["f_min"], 100 * ko["f_max"]),
              "- Reicht der Verlauf bis zum Reset zurück: **%s**." % ("ja" if ko["f_deckt"] else "nein, ältere Zeitpunkte fehlen (dort wird kein Funding abgezogen)"), ""]
    else:
        z += ["## Funding-Daten von OKX", "",
              "- **Gerade nicht verfügbar.** OKX hat nicht geantwortet, darum wurde bei diesem Lauf **kein Funding abgezogen**. Beim nächsten Lauf wird es erneut versucht.", ""]
    z += ["## Bilanz aller Original-Bots (%d Trades)" % o["trades"], "",
          "| Posten | USDT |", "|---|---|",
          "| Ergebnis vor Kosten (brutto) | %s |" % euro(o["br"]),
          "| minus Gebühren | %s |" % euro(-o["geb"]),
          "| minus Slippage | %s |" % euro(-o["sl"]),
          "| minus Funding (%d Zeitpunkte) | %s |" % (o["fn"], euro(-o["fu"])),
          "| **Ergebnis nach Kosten (netto, nur beendete Trades)** | **%s** |" % euro(o["p"]),
          "| dazu offene Positionen (noch nicht entschieden) | %s |" % euro(o["gesamt"] - o["p"]),
          "| Stand aller Konten gegenüber dem Start | %s |" % euro(o["gesamt"]), "",
          "- Long zahlte insgesamt %s $ Funding, Short %s $ (negativ = bekommen)." % (euro(o["fl"]), euro(o["fs"])),
          "- Kosten insgesamt: %.2f $ bei %.0f $ gehandeltem Positionswert (%.3f %% je Trade, hin und zurück plus Funding)." % (o["geb"] + o["sl"] + o["fu"], o["vol"], 100.0 * (o["geb"] + o["sl"] + o["fu"]) / o["vol"] if o["vol"] else 0.0), ""]
    z += ["## Was wäre, wenn (Schätzung)", "",
          "Die Kosten werden linear umgerechnet. Der Zinseszins-Effekt auf die Positionsgröße fehlt dabei, deshalb nur eine Schätzung.", "",
          "| Fall | Summe aller Bots (USDT) | Bots im Plus |", "|---|---|---|"]
    for s in ko["szen"]:
        z.append("| %s | %s | %d von %d |" % (s["n"], euro(s["p"]), s["plus"], s["von"]))
    z += ["", "## Bots mit Kosten-Warnung", ""]
    heikel = [b for b in o["bots"] if b["h"] == 1]
    schlecht = [b for b in o["bots"] if b["h"] == 2]
    if heikel:
        z.append("**Brutto im Plus, netto im Minus** (die Kosten fressen den Gewinn auf):")
        z.append("")
        for b in heikel:
            z.append("- %s: brutto %s, Kosten %.2f, netto %s (%d Trades)" % (b["n"], euro(b["br"]), b["k"], euro(b["p"]), b["nt"]))
    else:
        z.append("Kein Bot, bei dem die Kosten einen Brutto-Gewinn komplett auffressen.")
    z += ["", "%d Bots sind schon **vor** den Kosten im Minus (da helfen niedrigere Kosten nicht)." % len(schlecht), ""]
    z += ["## Alle Original-Bots", "",
          "| Bot | Trades | Brutto | Gebühren | Slippage | Funding | Netto | Kosten je Trade (% vom Einsatz) |", "|---|---|---|---|---|---|---|---|"]
    for b in o["bots"]:
        z.append("| %s | %d | %s | %.2f | %.2f | %s | %s | %s |" % (b["n"], b["nt"], euro(b["br"]), b["geb"], b["sl"], euro(b["fu"]), euro(b["p"]),
                 "-" if b["anteil"] is None else "%.3f %%" % b["anteil"]))
    z += ["", "## Grenzen", "",
          "- Slippage (%.2f %%) ist eine Annahme. Echte Slippage hängt von Uhrzeit und Marktlage ab." % P.get("slip", 0.0),
          "- Funding wird vom Einstiegswert berechnet, nicht vom Marktwert zum Zeitpunkt.",
          "- Gebühren-Stufe: Standard. Mit höherem Handelsvolumen sind bei OKX niedrigere Gebühren möglich. Das gilt für uns nicht.",
          "- Die R-Zahlen in Strategie-Vergleich und Dashboard-Tabelle nutzen weiter eine einfache Gebühr von 0,10 % je Trade. Funding steckt nur in den **Konten** (USDT).",
          "- Bei sehr wenig Trades sagen die Summen wenig. Erst ab etwa 100 Trades pro Bot zählen sie.", ""]
    (ordner / "Kosten-Realismus.md").write_text("\n".join(z), encoding="utf-8")


# ---------------------------------------------------------------- Website (wird in strategie_labor.HTML eingesetzt)
HTML_KARTE = r"""<details class="card fold" id="kost" data-fk="kost"><summary>Kosten-Realismus: Gebühren, Slippage, Funding</summary><style>#kostb table{width:100%;border-collapse:collapse}#kostb th,#kostb td{padding:5px 8px;text-align:left;border-bottom:1px solid #1f1f1f;font-size:12px;vertical-align:middle}#kostb th{color:#9b9b9b;font-weight:500;white-space:nowrap}#kostb .seg{margin:8px 0}#kostb .wf{display:grid;grid-template-columns:200px 1fr 90px;gap:8px;align-items:center;margin:4px 0;font-size:12px}#kostb .wfb{height:12px;background:#151515;border-radius:3px;position:relative}#kostb .wfb i{position:absolute;top:0;height:12px;border-radius:3px}#kostb .wfb i.p{background:#3ddc84}#kostb .wfb i.n{background:#ff5c5c}#kostb .wfb i.t{background:#25c9d3}</style><div id="kostb"></div></details>
"""

JS = r"""(function(){var box=document.getElementById("kost"),el=document.getElementById("kostb"),Kx=D.kosten;if(!box||!el)return;
 if(!Kx){box.style.display="none";return}
 var mode="orig",sk="p",sd=-1;
 function e(t){return String(t).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
 function fm(v,p){p=p==null?2:p;return Math.abs(v).toLocaleString("de-DE",{minimumFractionDigits:p,maximumFractionDigits:p})}
 function sg(v){return v==null?"-":(v>0?"+":v<0?"-":"")+"$"+fm(v)}
 function cl(v){return v>0?"pos":v<0?"neg":""}
 function dt(t){return new Date(t*1000).toLocaleString("de-DE",{day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"})}
 var HIN=["ohne Trade","Kosten fressen den Gewinn auf","schon vor Kosten im Minus","bleibt im Plus"];
 function render(){var O=Kx[mode],P=Kx.param,h="";
  h+='<div class="hint">Bots verlieren nicht nur durch schlechte Trades, sondern auch durch Kosten. Hier siehst du, was von einem Brutto-Gewinn nach <b>Gebühren, Slippage und Funding</b> übrig bleibt. Alles in USDT, Paper-Trading.</div>';
  if(!Kx.funding_ok)h+='<div class="warn" style="margin:8px 0"><b>Funding gerade nicht verfügbar.</b> OKX hat bei dieser Berechnung nicht geantwortet, darum ist kein Funding abgezogen. Beim nächsten Update wird es erneut versucht.</div>';
  else h+='<div class="hint"><b>Funding:</b> '+Kx.f_n+' echte OKX-Zeitpunkte geladen (seit '+dt(Kx.f_von)+'). Schnitt je Zeitpunkt '+(Kx.f_schnitt*100>=0?"+":"")+(Kx.f_schnitt*100).toFixed(4)+' %. '+(Kx.f_deckt?'Der Verlauf reicht bis zum Reset zurück.':'<span class="neg">Der Verlauf reicht nicht ganz bis zum Reset zurück, ältere Zeitpunkte fehlen.</span>')+' Wer zum Funding-Zeitpunkt (alle 8 Std) eine Position hält, zahlt oder bekommt Geld: Positive Rate = Long zahlt an Short.</div>';
  h+='<div class="seg" id="kkseg"><button data-m="orig"'+(mode=="orig"?' class="on"':'')+'>Original-Regeln</button><button data-m="lern"'+(mode=="lern"?' class="on"':'')+'>Mit Lernen aus Fehlern</button></div>';
  var top=Math.max(Math.abs(O.br),O.geb,O.sl,Math.abs(O.fu),Math.abs(O.p),1e-9),offen=O.gesamt-O.p;
  function zeile(t,v,k,kls){var w=Math.max(1,Math.abs(v)/top*100);return '<div class="wf"><span>'+t+'</span><span class="wfb"><i class="'+kls+'" style="left:0;width:'+w.toFixed(1)+'%"></i></span><b class="'+cl(k)+'">'+sg(k)+'</b></div>'}
  h+='<div style="margin:12px 0"><div class="hint"><b>Bilanz aller '+Kx[mode].bots.length+' Bots zusammen ('+O.trades+' Trades)</b></div>'
   +zeile("Ergebnis vor Kosten (brutto)",O.br,O.br,O.br>=0?"p":"n")+zeile("minus Gebühren",O.geb,-O.geb,"n")+zeile("minus Slippage",O.sl,-O.sl,"n")+zeile("minus Funding ("+O.fn+" Zeitpunkte)",O.fu,-O.fu,O.fu>=0?"n":"p")
   +zeile("<b>Ergebnis nach Kosten (netto)</b>",O.p,O.p,"t")+(Math.abs(offen)>=0.005?zeile("dazu offene Positionen (noch nicht entschieden)",offen,offen,"t"):"")+'</div>';
  var kost=O.geb+O.sl+O.fu;
  h+='<div class="hint">Kosten insgesamt <b>'+sg(kost).replace("+","")+'</b> bei '+sg(O.vol).replace("+","")+' gehandeltem Positionswert'+(O.vol?' = <b>'+fm(100*kost/O.vol,3)+' %</b> je Trade (hin und zurück plus Funding)':'')+'. Long zahlte '+sg(O.fl)+' Funding, Short '+sg(O.fs)+' (Minus = bekommen).</div>';
  var B=O.bots.slice();B.sort(function(a,b){var x=a[sk],y=b[sk];if(sk=="n")return sd*String(x).localeCompare(String(y));x=x==null?-1e9:x;y=y==null?-1e9:y;return sd*(x-y)});
  var cols=[["n","Bot"],["nt","Trades"],["br","Brutto"],["geb","Gebühren"],["sl","Slippage"],["fu","Funding"],["p","Netto"],["anteil","Kosten je Trade"]];
  h+='<div class="tabs2"><table><thead><tr>'+cols.map(function(c){return '<th data-s="'+c[0]+'" style="cursor:pointer">'+c[1]+(sk==c[0]?(sd<0?" ↓":" ↑"):"")+'</th>'}).join("")+'<th>Hinweis</th></tr></thead><tbody>';
  B.forEach(function(b){h+='<tr'+(b.nt<10?' style="opacity:.55"':'')+'><td>'+e(b.n)+'</td><td>'+b.nt+'</td><td class="'+cl(b.br)+'">'+sg(b.br)+'</td><td>'+(b.geb?"-$"+fm(b.geb):"-")+'</td><td>'+(b.sl?"-$"+fm(b.sl):"-")+'</td><td class="'+(b.fu>0?"neg":b.fu<0?"pos":"")+'">'+(b.fu?(b.fu>0?"-$":"+$")+fm(b.fu):"-")+'</td><td class="'+cl(b.p)+'"><b>'+sg(b.p)+'</b></td><td>'+(b.anteil==null?"-":fm(b.anteil,3)+" %")+'</td><td class="'+(b.h==1?"neg":b.h==3?"pos":"mut")+'">'+HIN[b.h]+'</td></tr>'});
  h+='</tbody></table></div><div class="hint">Abgeblendet: unter 10 Trades, das ist noch Zufall. Klick auf eine Spaltenüberschrift sortiert.</div>';
  h+='<div class="hint" style="margin-top:14px"><b>Was wäre, wenn? (Schätzung, nur Original-Regeln)</b> Die Kosten werden linear umgerechnet, der Zinseszins-Effekt auf die Positionsgröße fehlt.</div><div class="tabs2"><table><thead><tr><th>Fall</th><th>Summe aller Bots</th><th>Bots im Plus</th></tr></thead><tbody>';
  Kx.szen.forEach(function(s){h+='<tr><td>'+e(s.n)+'</td><td class="'+cl(s.p)+'">'+sg(s.p)+'</td><td>'+s.plus+' von '+s.von+'</td></tr>'});
  h+='</tbody></table></div>';
  h+='<details class="warn" style="margin-top:10px"><summary>Grenzen</summary><ul><li>Slippage ('+P.slip+' % je Seite) ist eine Annahme, keine Messung.</li><li>Funding wird vom Einstiegswert der Position berechnet (kleine Näherung).</li><li>Gebühr '+P.gebuehr+' % je Seite = OKX-Standardstufe (Taker). Mit Limit-Orders (Maker) wären es weniger, dafür werden Orders manchmal nicht ausgeführt.</li><li>Die R-Zahlen in der Strategie-Übersicht rechnen weiter mit einer einfachen Gebühr von 0,1 % je Trade. Funding steckt nur in den Konten.</li><li>Bei wenigen Trades sind die Summen noch Zufall. Erst ab etwa 100 Trades pro Bot zählen sie.</li></ul></details>';
  el.innerHTML=h;
  Array.prototype.forEach.call(el.querySelectorAll("#kkseg button"),function(b){b.onclick=function(){mode=b.getAttribute("data-m");render()}});
  Array.prototype.forEach.call(el.querySelectorAll("th[data-s]"),function(t){t.onclick=function(){var k=t.getAttribute("data-s");if(sk==k)sd=-sd;else{sk=k;sd=k=="n"?1:-1}render()}})}
 render();box.open=!!fo("kost",0)})();
"""
