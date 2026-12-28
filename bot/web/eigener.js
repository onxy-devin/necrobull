/* NecroBull: eigener Bot. Rechnet Regeln, die sich jemand selbst zusammenstellt, mit echten 4-Stunden-Kerzen im Browser nach.
   Es gibt nur Spielgeld: Der Bot kauft nirgends etwas, er ist eine Rechnung. Darum kann ihn jeder zu jeder Zeit genau gleich nachrechnen, und gespeichert werden nur Name, Regeln und Startzeit.
   Entschieden wird immer am Ende einer 4-Stunden-Kerze, gekauft wird zum naechsten Kurs. Stop und Gewinnziel gelten auch dazwischen. Trifft eine Kerze beides, zaehlt der Stop (vorsichtig). */
var NBBot = (function () {
  "use strict";
  var KERZE = 14400, JE_TAG = 6, START = 1000, GEB = .05, SLIP = .02, FUND = .0001, VORLAUF = 200, TEST = 730;          // Gebuehr und Slippage je Seite in %, Funding je 8 Stunden (Long zahlt), Tage Vorlauf und Test
  var ART = { trend: "Mit dem Trend", hoch: "Beim Ausbruch", tief: "Wenn es billig ist" }, MUENZE = { btc: "Bitcoin", eth: "Ethereum", sol: "Solana" };
  var GRENZEN = { trend: { n: [5, 200] }, hoch: { n: [3, 60] }, tief: { n: [2, 30], x: [3, 30] }, sl: [0, 30], tp: [0, 60], h: [0, 60], e: [10, 100] };

  // Datei kurse4-*.json: a = erster Kurs, k = je Kerze [Schluss minus Schluss davor, Docht oben, Docht unten], alles ganze Zahlen mit f Stellen hinter dem Komma
  function kerzen(j) {
    var n = j.k.length / 3, f = Math.pow(10, j.f), K = { s: j.s, n: n, o: new Float64Array(n), h: new Float64Array(n), l: new Float64Array(n), c: new Float64Array(n) }, v = j.a, i, c;
    for (i = 0; i < n; i++) { c = v + j.k[i * 3]; K.o[i] = v / f; K.c[i] = c / f; K.h[i] = (Math.max(v, c) + j.k[i * 3 + 1]) / f; K.l[i] = (Math.min(v, c) - j.k[i * 3 + 2]) / f; v = c; }
    K.ts = j.ts || K.s + n * KERZE; K.fertig = Math.min(n, Math.floor((K.ts - K.s) / KERZE)); return K;          // fertig = so viele Kerzen sind abgeschlossen, die letzte laeuft meistens noch
  }
  function zeit(K, i) { return K.s + i * KERZE; }
  function live(K, px, ts) { if (!px || !(ts > K.ts)) return K; var i = K.n - 1; if (ts < zeit(K, K.n)) { K.c[i] = px; K.h[i] = Math.max(K.h[i], px); K.l[i] = Math.min(K.l[i], px); } return K; }          // Live-Kurs in die laufende Kerze

  function schnitt(a, n) { var o = new Float64Array(a.length), s = 0, i; for (i = 0; i < a.length; i++) { s += a[i]; if (i >= n) s -= a[i - n]; o[i] = i >= n - 1 ? s / n : NaN; } return o; }
  function rand(a, n, hoch) {                                                             // hoechster oder tiefster Wert der n Kerzen DAVOR
    var o = new Float64Array(a.length), q = [], k = 0, i; for (i = 0; i < a.length; i++) { while (k < q.length && q[k] < i - n) k++; o[i] = i >= n && k < q.length ? a[q[k]] : NaN; while (q.length > k && (hoch ? a[q[q.length - 1]] <= a[i] : a[q[q.length - 1]] >= a[i])) q.pop(); q.push(i); } return o;
  }

  // r = Regel {m, a, n Tage, x %, sl %, tp %, h Tage, e % Einsatz, sh}. ab = Kerze, ab deren Ende entschieden wird
  function laufe(K, r, ab) {
    var c = K.c, n = Math.max(2, Math.round(r.n * JE_TAG)), d2 = Math.max(2, Math.round(n / 2)), S = r.a !== "hoch" ? schnitt(c, n) : null, HO = r.a === "hoch" ? rand(K.h, n, true) : r.a === "tief" ? rand(c, n, true) : null, TI = r.a === "hoch" ? rand(K.l, n, false) : r.a === "tief" ? rand(c, n, false) : null, HO2 = r.a === "hoch" ? rand(K.h, d2, true) : null, TI2 = r.a === "hoch" ? rand(K.l, d2, false) : null;
    var bar = START, p = null, tr = [], kv = [], sp = START, dd = 0, geb = 0, frei = { 1: true, "-1": true }, i, ohne = r.a === "tief" && !r.tp && !r.h;
    function rein(d, i) { var ein = c[i] * (1 + d * SLIP / 100), w = bar * r.e / 100, g = w * GEB / 100; bar -= g; geb += g; p = { d: d, ein: ein, m: w / ein, w: w, i: i, g: g, f: 0, sl: r.sl ? ein * (1 - d * r.sl / 100) : 0, tp: r.tp ? ein * (1 + d * r.tp / 100) : 0 }; }
    function raus(k, i, grund, t) { var aus = k * (1 - p.d * SLIP / 100), g = p.m * aus * GEB / 100, br = p.m * (aus - p.ein) * p.d; bar += br - g; geb += g; tr.push({ t: zeit(K, p.i + 1), d: p.d, ein: p.ein, aus: aus, ta: t || zeit(K, i + 1), p: br - g - p.g - p.f, g: grund, w: p.w }); if (grund !== "signal") frei[p.d] = false; p = null; }
    function will(d, i) { var x = r.a === "trend" ? (c[i] - S[i]) * d > 0 : r.a === "hoch" ? (d > 0 ? c[i] > HO[i] : c[i] < TI[i]) : d > 0 ? c[i] <= Math.max(HO[i], c[i]) * (1 - r.x / 100) : c[i] >= Math.min(TI[i], c[i]) * (1 + r.x / 100); return !!x; }
    function geh(d, i) { return r.a === "trend" ? (c[i] - S[i]) * d < 0 : r.a === "hoch" ? (d > 0 ? c[i] < TI2[i] : c[i] > HO2[i]) : ohne && (c[i] - S[i]) * d > 0; }
    for (i = Math.max(ab, 0); i < K.n; i++) {
      var zu = i < K.fertig;
      if (p && i > p.i) {
        var st = p.sl && (p.d > 0 ? K.l[i] <= p.sl : K.h[i] >= p.sl), zi = p.tp && (p.d > 0 ? K.h[i] >= p.tp : K.l[i] <= p.tp);
        if (st) raus(p.d > 0 ? Math.min(p.sl, K.o[i]) : Math.max(p.sl, K.o[i]), i, "stop"); else if (zi) raus(p.d > 0 ? Math.max(p.tp, K.o[i]) : Math.min(p.tp, K.o[i]), i, "ziel");
        else if (p.d > 0) { var fu = p.m * c[i] * FUND / 2; bar -= fu; p.f += fu; }
      }
      if (zu) {
        if (p && r.h && i - p.i >= r.h * JE_TAG) raus(c[i], i, "zeit"); else if (p && geh(p.d, i)) raus(c[i], i, "signal");
        [1, -1].forEach(function (d) { if (d < 0 && !r.sh) return; var w = will(d, i); if (!w) frei[d] = true; else if (!p && frei[d]) rein(d, i); });
      }
      var eq = bar + (p ? p.m * (c[i] - p.ein) * p.d : 0); sp = Math.max(sp, eq); dd = Math.max(dd, 100 * (sp - eq) / sp); kv.push(eq);
    }
    var ende = kv.length ? kv[kv.length - 1] : START, gw = tr.filter(function (t) { return t.p > 0; }).length;
    return { eq: ende, pc: 100 * (ende / START - 1), tr: tr, k: kv, ab: ab, dd: dd, geb: geb, gw: gw, wr: tr.length ? 100 * gw / tr.length : null, offen: p ? { d: p.d, ein: p.ein, w: p.w, t: zeit(K, p.i + 1), sl: p.sl, tp: p.tp, p: p.m * (c[K.n - 1] - p.ein) * p.d - p.g - p.f } : null, halten: ab < K.n ? START * c[K.n - 1] / c[Math.max(0, ab)] : START };
  }
  function test(K, r) {                                                                   // die letzten zwei Jahre, fuer jede Regel derselbe Zeitraum
    var ab = Math.max(VORLAUF * JE_TAG, K.n - TEST * JE_TAG), E = laufe(K, r, ab), m = Math.floor(E.k.length / 2); E.j1 = 100 * (E.k[m] / START - 1); E.j2 = 100 * (E.eq / E.k[m] - 1); E.von = zeit(K, ab); E.tage = Math.round((K.n - ab) / JE_TAG); return E;
  }
  function rennen(K, r, t) {                                                              // ab dem Startschuss. Vor dem Ende der ersten Kerze danach passiert noch nichts
    var ab = Math.max(0, Math.ceil((t - K.s) / KERZE) - 1); while (zeit(K, ab + 1) < t) ab++; if (ab >= K.n) { return { eq: START, pc: 0, tr: [], k: [START], ab: K.n - 1, dd: 0, geb: 0, gw: 0, wr: null, offen: null, halten: START, wartet: true }; } var E = laufe(K, r, ab); E.wartet = ab >= K.fertig; return E;
  }
  function naechste(ts) { return (Math.floor(ts / KERZE) + 1) * KERZE; }                  // wann der Bot das naechste Mal entscheidet

  // ---------------------------------------------------------------- Regeln in Worten
  function tage(n) { return n === 1 ? "einem Tag" : n + " Tagen"; }
  function letzte(n) { return n === 1 ? "des letzten Tages" : "der letzten " + n + " Tage"; }
  function pz(v) { return String(Math.round(v * 10) / 10).replace(".", ",") + "\u00a0%"; }
  function kauf(r) { return r.a === "trend" ? "Er kauft, wenn der Kurs über dem Durchschnitt " + letzte(r.n) + " liegt." : r.a === "hoch" ? "Er kauft, wenn der Kurs höher steigt als in den letzten " + tage(r.n) + "." : "Er kauft, wenn der Kurs um " + pz(r.x) + " unter dem höchsten Stand " + letzte(r.n) + " liegt."; }
  function verkauf(r) {
    var l = []; if (r.a === "trend") l.push("wenn der Kurs unter den Durchschnitt fällt"); if (r.a === "hoch") l.push("wenn der Kurs tiefer fällt als in den letzten " + tage(Math.max(1, Math.round(r.n / 2)))); if (r.sl) l.push("bei " + pz(r.sl) + " Verlust"); if (r.tp) l.push("bei " + pz(r.tp) + " Gewinn"); if (r.h) l.push("spätestens nach " + tage(r.h)); if (r.a === "tief" && !r.tp && !r.h) l.push("wenn der Kurs wieder über dem Durchschnitt liegt");
    return "Er verkauft" + (/^wenn/.test(l[0]) ? ", " : " ") + (l.length > 1 ? l.slice(0, -1).join(", ") + " oder " + l[l.length - 1] : l[0]) + ".";
  }
  function rest(r) { return "Er setzt " + (r.e === 100 ? "das ganze Konto" : pz(r.e) + " vom Konto") + " ein" + (r.sh ? " und wettet umgekehrt auch auf fallende Kurse." : "."); }
  function worte(r) { return [kauf(r), verkauf(r), rest(r)]; }
  function urteil(E) {                                                                    // ehrliche Einordnung, das Wichtigste zuerst. Hoechstens zwei Saetze
    var l = [], z = function (v) { return (v > 0 ? "+" : v < 0 ? "\u2212" : "") + String(Math.abs(Math.round(v))) + "\u00a0%"; }; if (!E.tr.length && !E.offen) return ["Mit diesen Regeln hat er in zwei Jahren nie gekauft."];
    if (E.tr.length < 8) l.push("Nur " + (E.tr.length + (E.offen ? 1 : 0)) + (E.tr.length + (E.offen ? 1 : 0) === 1 ? " Trade" : " Trades") + " in zwei Jahren. Das kann reiner Zufall sein.");
    if (E.j1 > 5 && E.j2 < -5) l.push("Im ersten Jahr " + z(E.j1) + ", im zweiten " + z(E.j2) + ". Zuletzt hat die Regel nicht mehr funktioniert."); else if (E.j1 < -5 && E.j2 > 5) l.push("Im ersten Jahr " + z(E.j1) + ", im zweiten " + z(E.j2) + ". Auf beide Jahre war kein Verlass."); else if (E.j1 > 5 && E.j2 > 5 && E.tr.length >= 8) l.push("In beiden Jahren im Plus: " + z(E.j1) + " und " + z(E.j2) + ". Das ist ein gutes Zeichen.");
    if (E.dd > 35) l.push("Zwischendurch lag das Konto " + Math.round(E.dd) + "\u00a0% unter seinem Höchststand. Das muss man aushalten."); if (E.geb > 120 && l.length < 2) l.push("Allein die Gebühren haben " + Math.round(E.geb) + "\u00a0$ gekostet. Weniger Trades wären billiger."); if (!l.length) l.push(E.eq > E.halten ? "Besser als einfach nur halten." : "Einfach nur halten hätte mehr gebracht."); return l.slice(0, 2);
  }
  function wuerfel(m) { var z = function (a, b, s) { return Math.round((a + Math.random() * (b - a)) / s) * s; }, a = ["trend", "hoch", "tief"][Math.floor(Math.random() * 3)], g = GRENZEN[a]; return { m: m || "btc", a: a, n: z(g.n[0], g.n[1] * .7, 1), x: z(5, 20, 1), sl: Math.random() < .25 ? 0 : z(3, 15, 1), tp: a === "tief" ? z(4, 25, 1) : Math.random() < .5 ? 0 : z(8, 50, 1), h: Math.random() < .5 ? 0 : z(5, 40, 1), e: z(30, 100, 10), sh: Math.random() < .35 ? 1 : 0 }; }
  function gleich(a, b) { return !!a && !!b && ["m", "a", "n", "x", "sl", "tp", "h", "e", "sh"].every(function (k) { return a[k] === b[k] || k === "x" && a.a !== "tief"; }); }

  return { kerzen: kerzen, live: live, laufe: laufe, test: test, rennen: rennen, naechste: naechste, zeit: zeit, worte: worte, kauf: kauf, verkauf: verkauf, urteil: urteil, wuerfel: wuerfel, gleich: gleich, ART: ART, MUENZE: MUENZE, GRENZEN: GRENZEN, START: START, KERZE: KERZE };
})();
if (typeof module !== "undefined") module.exports = NBBot;
