/* NecroBull: Rechenkern der Reise-Seite. Sucht, rechnet Preise fuer einen Zeitraum aus, bewertet und nennt Gruende dafuer und dagegen.
   Zeichnet nichts, darum laesst er sich auch ohne Browser pruefen (build/reisen/kern_test.mjs). Die Daten schreibt bot/reisen.py. */
var RZ = (function () {
  "use strict";
  var NB = "\u00a0", MON = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"], AI = 1, FR = 2, ERW = 4, FAM = 8, SPA = 16, STR = 32;
  var EX = ["Pool", "Klimaanlage", "WLAN", "Küche", "Waschmaschine", "Parkplatz", "Direkt am Strand", "Balkon oder Terrasse", "Haustiere erlaubt", "Whirlpool", "Meerblick", "Arbeitsplatz", "Sauna", "Kamin", "Ladestation fürs Auto"];          // Stelle = Bit, dieselbe Reihenfolge wie MERKMALE in bot/ausstattung.py und EXTRA in bot/reisen_quellen.py
  var EXH = [12, 0, 9, 5, 8, 1, 7, 14, 10], EXB = [12, 0, 9, 13, 3, 4, 5, 8, 1, 7, 14, 10, 11], WIRBT = 1 | 512 | 4096;          // Reihenfolge der Knoepfe bei Hotels und bei Haeusern. WIRBT: Pool, Whirlpool und Sauna nennt jedes Haus auf seiner Website, wenn es sie hat. Fehlt das Wort dort, gibt es sie nicht
  function hatE(q) { return (q.e || 0) | (q.haus && (q.a === 3 || q.a === 5 || q.a === 6) ? 8 : 0); }          // Ferienwohnung, Hof und Villa haben immer eine Kueche
  function hat(q, ex) {                                                                   // Hat die Unterkunft das alles? 1 = ja, 0 = nein, null = wissen wir nicht. Bei Airbnb steht es in der Anzeige, bei Hotels und Haeusern auf ihrer eigenen Website
    var f = ex & ~hatE(q); if (!f) return 1; if (q.art === "b") return 0; return q.e === null || q.e === undefined || !(f & WIRBT) || q.e & 32768 ? null : 0;          // 32768: Die Website spricht von Wellness, nennt aber keine Sauna. Dann wissen wir es nicht
  }
  function exNamen(ex) { return EXB.concat([6, 2]).filter(function (i) { return ex & 1 << i; }).map(function (i) { return EX[i]; }); }
  var MITART = { 0: "einen Pool", 1: "eine Klimaanlage", 2: "WLAN", 3: "eine Küche", 4: "eine Waschmaschine", 5: "einen Parkplatz", 6: "den Strand direkt vor der Tür", 7: "einen Balkon oder eine Terrasse", 9: "einen Whirlpool", 10: "Meerblick", 11: "einen Arbeitsplatz", 12: "eine Sauna", 13: "einen Kamin", 14: "eine Ladestation fürs Auto" };
  function undListe(l) { return l.length < 2 ? l.join("") : l.slice(0, -1).join(", ") + " und " + l[l.length - 1]; }
  function dinge(ex) { return [12, 0, 9, 5, 13, 3, 4, 1, 7, 14, 10, 11, 6, 2].filter(function (i) { return ex & 1 << i; }).map(function (i) { return MITART[i]; }); }          // "eine Sauna", "einen Pool"
  function obDabei(ex) { var l = dinge(ex); return "ob " + (l.length ? "es dort " + undListe(l) + " gibt" : "") + (ex & 256 ? (l.length ? " und " : "") + "Haustiere erlaubt sind" : ""); }          // "ob es dort eine Sauna gibt"
  function womoeglich(q) { return q.e === null || q.e === undefined ? /\bspa\b|wellness|therm|relax|vital|resort|alpin|alpen/i.test(q.n) || q.s >= 4 : !!(q.e & 32768); }          // Haus ohne gelesene Website oder mit "Wellness" auf der Website, bei dem eine Sauna wahrscheinlich ist
  var ARTEN = { s: "Strand", k: "Kultur und Stadt", f: "Familie", p: "Party", r: "Ruhe", n: "Natur und Wandern", t: "Schnorcheln und Tauchen", w: "Surfen und Kiten", l: "Luxus" };
  var D = null, H = [], B = [], HO = [], HA = [], O = {}, L = [], FL = {}, LP = {}, FERIEN = {}, FREI = {}, STRAND = [], AU = {}, FAHRT = {}, BMIN = 100;          // HO Hotels, HA Haeuser und Ferienwohnungen, AU Fahrzeiten

  // ================================================================ Tage und Zahlen
  function nr(iso) { return Math.round(Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / 864e5); }
  function iso(n) { return new Date(n * 864e5).toISOString().slice(0, 10); }
  function monat(n) { return new Date(n * 864e5).getUTCMonth(); }
  function zahl(v, k) { return Math.abs(v).toLocaleString("de-DE", { minimumFractionDigits: k || 0, maximumFractionDigits: k || 0 }); }
  function euro(v) { return zahl(v) + NB + "€"; }
  function tag(n, mitJahr) { var d = new Date(n * 864e5); return d.getUTCDate() + "." + NB + MON[d.getUTCMonth()] + (mitJahr ? " " + d.getUTCFullYear() : ""); }
  function spanne(a, b) { return (monat(a) === monat(b) && b - a < 32 ? new Date(a * 864e5).getUTCDate() + "." : tag(a)) + " bis " + tag(b); }
  function weite(m) { return m < 1000 ? zahl(Math.round(m / 10) * 10 || 10) + NB + "m" : zahl(m / 1000, m < 9950 ? 1 : 0) + NB + "km"; }
  function grad(v) { return Math.round(v) + NB + "Grad"; }
  function km(a, b, c, d) { var r = Math.PI / 180, q = Math.pow(Math.sin((c - a) * r / 2), 2) + Math.cos(a * r) * Math.cos(c * r) * Math.pow(Math.sin((d - b) * r / 2), 2); return 12742 * Math.asin(Math.min(1, Math.sqrt(q))); }
  var AUF = " kreta rhodos kos korfu zakynthos santorin mykonos naxos kefalonia lefkada mallorca menorca ibiza formentera teneriffa grancanaria fuerteventura lanzarote madeira sizilien sardinien malta djerba sal boavista phuket samui bali phuquoc langkawi mauritius sansibar jamaika ", DEN = { malediven: "auf den ", seychellen: "auf den ", algarve: "an der ", costabrava: "an der ", costadelsol: "in ", sonnenstrand: "am ", goldstrand: "am " };
  function inOrt(o) { return o.wo || (DEN[o.id] || (AUF.indexOf(" " + o.id + " ") >= 0 ? "auf " : "in ")) + o.n; }                  // "auf Kreta", "in Side"
  function mitLand(o) { var l = D.laender[o.l].n; if (o.berg) return o.n + ", " + o.r; return o.n + (l === o.n || o.n.indexOf(l) >= 0 ? "" : ", " + l); }
  function mz(n, eins, viele) { return zahl(n) + " " + (n === 1 ? eins : viele); }

  function regionen() {                                                                   // Gegenden, nach denen man suchen kann: Namen, die fuer sich allein eindeutig sind
    var n = {}; L.forEach(function (o) { if (!ALLG_R.test(o.r) && o.r !== D.laender[o.l].n && !O[o.r.toLowerCase()]) n[o.r] = 1; }); return Object.keys(n);
  }
  var ALLG_R = /^(Inseln|Festland|Atlantik|Pazifik|Anden|Mittelmeer|Mitte|Küste|Hochland|Südküste|Nordosten|Nordwesten|Südosten|Südwesten|Westküste|Ostküste|Zentralküste|Küstenland|Inland|Norden|Süden|Westen|Osten|Marmara|Nil|Westkap)$/;

  // ================================================================ Daten einlesen
  function tabelle(J, orte) { var o = [], n = J.w[0] ? J.w[0].length : 0, sp = J.sp; for (var i = 0; i < n; i++) { var q = {}; for (var j = 0; j < sp.length; j++) q[sp[j]] = J.w[j][i]; q.z = orte[q.z]; o.push(q); } return o; }
  function einlesen(J) { D = J; L = J.orte; O = {}; L.forEach(function (o) { O[o.id] = o; }); FERIEN = {}; FREI = {}; FAK = {}; STRECKE = {}; FAHRT = {};
    Object.keys(J.ferien || {}).forEach(function (b) { J.ferien[b].forEach(function (f) { var a = nr(f[0]), e = nr(f[1]), F = e - a >= 3 ? FERIEN : FREI; for (var t = a; t <= e; t++) (F[t] || (F[t] = {}))[b] = f[2]; }); });      // ein einzelner freier Tag (Brueckentag) sind keine Ferien
  }
  function hotels(J) { STRAND = J.strand || []; H = tabelle(J, L); H.forEach(function (q) { q.art = "h"; q.id = String(q.d); q.haus = q.a === 5 || q.a === 6 || q.a === 3 ? 1 : 0; }); HO = H.filter(function (q) { return q.a !== 5 && q.a !== 6; }); HA = H.filter(function (q) { return q.haus; }); gruppen(H); }
  function autos(J) { AU = J && J.z || {}; FAHRT = {}; }
  function airbnbs(J) { B = tabelle(J, L); B.forEach(function (q) { q.art = "b"; q.id = String(q.d); }); gruppen(B); }
  function fluege(ab, J) { FL[ab] = J || {}; }
  function finde(art, id) { var l = art === "b" ? B : H; for (var i = 0; i < l.length; i++) if (l[i].id === String(id)) return l[i]; return null; }
  function gruppen(l) {                                                                    // Preisplatz unter aehnlichen Unterkuenften im gleichen Ort: 0 = billigste, 1 = teuerste
    var g = {}; l.forEach(function (q) { if (!q.p) return; var k = q.z.id + (q.art === "h" ? (q.a === 5 || q.a === 6 ? "w" : "") + (q.f & AI) + (q.r >= 4.5 ? "a" : q.r >= 4 ? "b" : "c") : q.a + "-" + Math.min(4, q.pe >> 1)); (g[k] || (g[k] = [])).push(q); });
    Object.keys(g).forEach(function (k) { var a = g[k].sort(function (x, y) { return x.p - y.p; }); if (a.length >= 8) { var ps = a.map(function (q) { return q.p; }); a.forEach(function (q, i) { q.pl = i / (a.length - 1); q.ps = ps; }); } });
  }

  // ================================================================ Ferien, Saison, Flug, Wetter
  var BL = { NW: ["Nordrhein-Westfalen", 18.1], BY: ["Bayern", 13.4], BW: ["Baden-Württemberg", 11.3], NI: ["Niedersachsen", 8.1], HE: ["Hessen", 6.4], RP: ["Rheinland-Pfalz", 4.2], SN: ["Sachsen", 4.1], BE: ["Berlin", 3.8], SH: ["Schleswig-Holstein", 3], BB: ["Brandenburg", 2.6], ST: ["Sachsen-Anhalt", 2.2], TH: ["Thüringen", 2.1], HH: ["Hamburg", 1.9], MV: ["Mecklenburg-Vorpommern", 1.6], SL: ["dem Saarland", 1], HB: ["Bremen", .7] };          // Name und Einwohner in Millionen
  var BLA = Object.keys(BL).reduce(function (s, l) { return s + BL[l][1]; }, 0);
  function ferien(t) { var f = FERIEN[t]; return f ? Object.keys(f).length : 0; }
  function anteil(t, F) { var f = (F || FERIEN)[t]; return f ? Object.keys(f).reduce(function (s, l) { return s + (BL[l] ? BL[l][1] : 0); }, 0) / BLA : 0; }        // wie viele Leute in Deutschland gerade Schulferien haben, 0 bis 1. Bayern macht mehr aus als Bremen
  function ferienIn(a, b) {                                                               // n = meiste Laender am selben Tag, anteil = groesster Anteil der Leute, wo = "Bayern und Sachsen" oder "9 Bundesländern"
    var m = 0, an = 0, n = {}, u = {}; for (var t = a; t <= b; t++) { m = Math.max(m, ferien(t)); an = Math.max(an, anteil(t)); if (FERIEN[t]) Object.keys(FERIEN[t]).forEach(function (l) { n[FERIEN[t][l]] = 1; u[l] = 1; }); }
    var na = Object.keys(n), w = Object.keys(BL).filter(function (l) { return u[l]; }).map(function (l) { return BL[l][0]; }); return { n: m, anteil: an, name: na.length > 1 ? "Schulferien" : na[0] || "", wo: w.length > 3 ? w.length + " Bundesländern" : w.length > 1 ? w.slice(0, -1).join(", ") + " und " + w[w.length - 1] : w[0] || "" };
  }
  function brueckentag(a, b) { for (var t = a; t <= b; t++) if (anteil(t, FREI) >= .2) return t; return 0; }
  function mitte(f, t) {                                                                  // Faktor am Tag t, weich zwischen den Monatsmitten. null = da hat fast alles zu
    var d = new Date(t * 864e5), m = d.getUTCMonth(), lang = new Date(Date.UTC(d.getUTCFullYear(), m + 1, 0)).getUTCDate(), x = (d.getUTCDate() - .5) / lang - .5, n = (m + (x < 0 ? 11 : 1)) % 12, a = f[m], b = f[n]; if (a === null) return null; return b === null ? a : a + (b - a) * Math.abs(x);
  }
  var FAK = {};
  function saison(o, von, naechte) {                                                      // mittlerer Preisfaktor des Ortes fuer diese Naechte
    var c = FAK[o.id] || (FAK[o.id] = {}), s = 0, i, t, v; for (i = 0; i < naechte; i++) { t = von + i; v = c[t]; if (v === undefined) { v = mitte(o.s, t); if (v !== null && o.auto) v *= spitze(t, o); c[t] = v; } if (v === null) return null; s += v; } return s / naechte;
  }
  function ostern(j) { var a = j % 19, b = Math.floor(j / 100), c = j % 100, d = Math.floor(b / 4), e = b % 4, f = Math.floor((b + 8) / 25), g = Math.floor((b - f + 1) / 3), h = (19 * a + b - d - g + 15) % 30, i = Math.floor(c / 4), k = c % 4, l = (32 + 2 * e + 2 * i - h - k) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451), n = h + l - 7 * m + 114; return Math.round(Date.UTC(j, Math.floor(n / 31) - 1, n % 31 + 1) / 864e5); }          // Ostersonntag als Tagesnummer
  function spitze(t, o) {                                                                 // Naechte, die fast ueberall in Europa mehr kosten: Ostern und die Tage um Neujahr. Die Monatsmessung sieht sie nicht
    var d = new Date(t * 864e5), x = t - ostern(d.getUTCFullYear()), m = d.getUTCMonth(), g = d.getUTCDate(); return x >= -3 && x <= 0 ? 1.2 : m === 11 && g >= 25 || m === 0 && g < 3 ? (o.berg ? 1.35 : 1.15) : 1;
  }
  // ================================================================ Mit dem Auto: Kilometer und Zeit kommen fertig aus der Karte (bot/reisen.py), sonst wird geschaetzt
  function startNr(M) { var l = D.start || []; for (var i = 0; i < l.length; i++) if (l[i][0] === M.start) return i; return 0; }
  function startName(M) { var s = (D.start || [])[startNr(M)]; return s ? s[1] : ""; }
  function fahrt(o, M) {                                                                  // {km, h, echt, faehre} oder null, wenn man dort nicht mit dem Auto hinkommt
    if (!o.auto || !D.start || !D.start.length) return null; var i = startNr(M), k = o.id + "|" + i, f = FAHRT[k]; if (f) return f; var a = AU[o.id], s = D.start[i], e; if (a && a[0][i] !== null && a[0][i] !== undefined && a[1][i] !== null) f = { km: a[0][i], h: a[1][i] / 60, echt: 1 }; else { e = km(s[2], s[3], o.p[0], o.p[1]) * 1.33; f = { km: Math.max(5, Math.round(e / 10) * 10), h: e / 86 + .3 + (o.auto === 2 ? 2 : 0), echt: 0 }; } f.faehre = o.auto === 2; return FAHRT[k] = f;
  }
  function autoKosten(o, M) { var f = fahrt(o, M), n = M.autos || Math.max(1, Math.ceil(M.pers / 5)); if (!f) return null; var s = Math.round(f.km * 2 * .075 * 1.75 * n / 5) * 5; return { f: f, autos: n, sprit: s, pp: Math.round(s / M.pers) }; }          // 7,5 Liter auf 100 km, 1,75 Euro je Liter, fuenf Leute je Auto
  var MAUTW = { DE: "Keine Maut, keine Vignette.", AT: "Für Österreich brauchst du eine Vignette, 10 Tage kosten etwa 13 €.", CH: "Für die Schweiz brauchst du die Jahresvignette, sie kostet 40 Franken.", LI: "Durch die Schweiz brauchst du die Jahresvignette für 40 Franken, über Österreich eine Vignette für etwa 13 €.", IT: "Über Österreich: Vignette für etwa 13 € und Brennerautobahn für etwa 13 € je Fahrt. In Italien kostet die Autobahn grob 8 € je 100 km.", FR: "In Frankreich kostet die Autobahn grob 9 € je 100 km.", ES: "Durch Frankreich kostet die Autobahn grob 9 € je 100 km, in Spanien sind viele Strecken frei.", PT: "Durch Frankreich, Spanien und Portugal kommt einiges an Maut zusammen.", HR: "Du brauchst Vignetten für Österreich und Slowenien. In Kroatien kostet die Autobahn grob 7 € je 100 km.", SI: "Du brauchst Vignetten für Österreich und Slowenien, dazu kostet der Karawankentunnel extra.", CZ: "Für die Autobahnen in Tschechien brauchst du eine E-Vignette, die kauft man online.", SK: "Du brauchst eine E-Vignette für die Slowakei und je nach Strecke eine für Tschechien oder Österreich.", HU: "Du brauchst eine Vignette für Österreich und eine E-Vignette für Ungarn.", PL: "Staatliche Autobahnen in Polen sind für Autos frei, einzelne private Strecken kosten Maut.", DK: "In Dänemark kosten nur die großen Brücken Maut.", SE: "Nach Schweden kommen Brücken oder eine Fähre dazu, beides kostet extra.", NL: "In den Niederlanden gibt es keine Autobahnmaut.", BE: "In Belgien gibt es keine Autobahnmaut.", LU: "In Luxemburg gibt es keine Autobahnmaut." }; MAUTW.MC = MAUTW.FR; MAUTW.SM = MAUTW.IT;
  function maut(o, M) {
    var s = (D.start || [])[startNr(M)], raus = s && /^(wien|linz|salzburg|graz|innsbruck|zuerich|basel|bern)$/.test(s[0]), t; if (o.berg && !raus && typeof NBBerge !== "undefined") t = NBBerge.rechnen.maut(o, "")[1]; else if (raus && o.l !== "DE") t = "Maut und Vignetten hängen von deiner Strecke ab, rechne sie vorher im Routenplaner aus."; else t = o.id === "elsass" ? "Bis ins Elsass brauchst du keine Vignette und meist keine Maut." : MAUTW[o.l] || "Auf dem Weg brauchst du mehrere Vignetten und zahlst Maut, rechne das vorher im Routenplaner aus.";
    return t + (o.id === "sylt" ? " Der Autozug auf die Insel kostet extra." : o.auto === 2 ? " Die Fähre kommt noch dazu, im Sommer früh buchen." : "");
  }
  function mautEuro(o, M) { var s = (D.start || [])[startNr(M)]; if (!o.berg || typeof NBBerge === "undefined" || !s || /^(wien|linz|salzburg|graz|innsbruck|zuerich|basel|bern)$/.test(s[0])) return null; var m = NBBerge.rechnen.maut(o, "")[0]; return m === null ? null : m * (M.autos || Math.max(1, Math.ceil(M.pers / 5))); }          // Maut hin und zurueck fuer alle Autos, wo sie bekannt ist
  function ohne(M) { return !!M.ohneflug || M.an === "a"; }                               // Preis nur fuer die Unterkunft
  var STRECKE = {};
  var KORR = { PUJ: 1.3, ZNZ: 1.26, DPS: .88 };                                           // Schaetzung gegen echte Preise ab Frankfurt fuer Mai 2027 gehalten (26.12.2026, neun Strecken): sechs passten, diese drei nicht
  function strecke(o, ab) { var k = o.id + ab, s = STRECKE[k]; if (s) return s; var a = D.ab[ab].p, z = D.flughafen[o.f[0]], e = km(a[0], a[1], z.p[0], z.p[1]); return STRECKE[k] = { km: e, h: e / 830 + .6, ziel: o.f[0], name: z.n, basis: (e < 3500 ? 45 + .062 * e : 262 + .065 * (e - 3500)) * (KORR[o.f[0]] || 1) }; }
  function flug(o, ab, von, bis) {                                                        // {p, echt, a, b (Flugtage), um, lo, hi}
    var s = strecke(o, ab), n = bis - von, k = n <= 5 ? 0 : n <= 10 ? 1 : 2, x = FL[ab] && FL[ab][s.ziel], m = x && x[iso(von).slice(0, 7)], e = m && (m[k] || m[1] || m[2] || m[0]);
    if (e) return { p: e[0], echt: 1, a: e[1], b: e[2], um: e[3], lo: e[0], hi: e[0], s: s };
    var f = Math.max(anteil(von), anteil(bis)), fr = Math.max(anteil(von, FREI), anteil(bis, FREI)), w = monat(von), p = s.basis * (f >= .33 ? 1.35 : f >= .12 || fr >= .2 ? 1.15 : w === 10 || w < 2 ? .92 : 1); return { p: Math.round(p), echt: 0, lo: Math.round(p * .75 / 10) * 10, hi: Math.round(p * 1.3 / 10) * 10, s: s };
  }
  function weg(o, M) { if (M.an !== "a") return strecke(o, M.ab).h; var f = fahrt(o, M); return f ? f.h : 99; }          // Stunden bis zum Ziel, je nach Anreise
  function wetter(o, von, bis) { if (!o.w) return null; var r = [0, 0, 0, 0, 0], n = 0, meer = !!o.w[4]; for (var t = von; t <= bis; t += 1) { var m = monat(t); for (var i = 0; i < 5; i++) if (o.w[i]) r[i] += o.w[i][m]; n++; } return { tag: r[0] / n, nacht: r[1] / n, sonne: r[2] / n, regen: r[3] / n, meer: meer ? r[4] / n : null }; }

  // ================================================================ Suche
  var STD = { wer: "h", an: "f", start: "muenchen", fahr: 0, insel: 0, wo: "", bud: [BMIN, 1200], tage: [6, 9], ab: "MUC", pers: 2, stern: 0, kost: "", meer: 0, note: 0, warm: 0, flug: 0, sand: 0, erw: 0, land: [], stil: [], raum: "", sz: 0, ex: 0, ohneflug: 0, orte: [], region: "", text: "", we: 0 };
  function standard(heute) { var d = new Date(heute * 864e5), m = d.getUTCMonth(), j = d.getUTCFullYear(), a, b; if (m >= 10 || m <= 2) { if (m >= 10) j++; a = Date.UTC(j, 4, 1); b = Date.UTC(j, 5, 30); } else { a = Date.UTC(j, m + 2, 1); b = Date.UTC(j, m + 4, 0); } var s = JSON.parse(JSON.stringify(STD)); s.von = new Date(a).toISOString().slice(0, 10); s.bis = new Date(b).toISOString().slice(0, 10); return s; }
  function zimmer(M) { return Math.min(8, Math.max(1, Math.floor(M.pers / 2), M.sz || 0)); }                  // zu dritt nimmt man ein Zimmer mit Zustellbett. Wer mehr Zimmer will, stellt sie ein
  function nurHaus(q) { return q.a === 5 || q.a === 6; }
  function einheiten(M) { return Math.max(1, Math.ceil(M.pers / 4)); }                     // Ferienwohnungen und Haeuser: hoechstens vier Leute je Wohnung. Bei fuenf achtet die Preisquelle nicht mehr auf Tage und Personen und nennt immer denselben Preis (gemessen 27.12.2026)
  function zListe(q, M) { var z = zimmer(M), e = einheiten(M); return !q.haus || M.wer !== "b" && !nurHaus(q) ? [z] : M.pers <= 4 && !(M.sz > 2) ? [e] : e === z ? [z] : [z, e]; }          // mit wie vielen Zimmern oder Wohnungen gefragt wird
  function belegung(q, M) {                                                               // geschaetzt: Ein Doppelzimmer zaehlt 1. Allein ist es kaum billiger, nur bei All-inclusive deutlich. Eine Wohnung fuer vier kostet im Schnitt das 1,6-Fache (gemessen an Haeusern in Suedtirol)
    var p = M.pers, ai = q.f & 1, u; if (q.haus && (M.wer === "b" || nurHaus(q))) { u = einheiten(M); return p < 2 ? 1 : u * (1 + .3 * Math.max(0, p / u - 2)); } return p === 1 ? (ai ? .78 : .95) : Math.max(zimmer(M) * (p < 2 * zimmer(M) ? .92 : 1), Math.floor(p / 2) + (p % 2 ? (ai ? .45 : .35) : 0));
  }
  function lpKey(q, von, n, M, z) { return q.d + "|" + von + "|" + n + "|" + M.pers + "|" + z; }
  var GROSSE = /^(Booking|Expedia|Hotels|Agoda|Trip|Priceline|Hotel direkt)$/;
  function glaubhaft(l, z) {                                                              // der kleinste Preis, dem man trauen kann. Massstab sind die grossen Seiten: Liegt ein kleiner Anbieter weit darunter, fehlt meist die Verpflegung
    if (!l || !l.length) return null; if (z > 1) { var gr = l.filter(function (x) { return GROSSE.test(x[1]) && x[1] !== "Hotel direkt"; }), ma = gr.length ? gr : l, un = gr.length || l.length > 1 ? ma[ma.length >> 1][0] * .8 : 0; for (var k = 0; k < l.length; k++) if (l[k][0] >= un) return l[k]; return l[l.length - 1]; }          // mehrere Zimmer: Einzelne Seiten melden den Preis fuer nur eins, darum strenger
    var g = l.filter(function (x) { return GROSSE.test(x[1]); }), viele = g.length > 1, m = (viele ? g : l), ab = m[m.length >> 1][0] * (viele ? .62 : l.length > 2 ? .75 : 0); for (var i = 0; i < l.length; i++) if (l[i][0] >= ab) return l[i]; return l[0];
  }
  function preisNacht(q, von, n, M) {                                                     // {p: je Nacht fuer alle zusammen, live, l: Liste der Buchungsseiten} oder null
    if (q.art === "b") return q.p && q.pe >= M.pers ? { p: q.p, live: 0 } : null;
    var zl = zListe(q, M), da = 0, best = null; zl.forEach(function (z) { var x = LP[lpKey(q, von, n, M, z)], g; if (!x) return; da++; g = glaubhaft(x.l, z); if (g && (!best || g[0] * z < best.p)) best = { p: g[0] * z, live: 1, l: x.l, wo: g[1], t: x.t, z: z }; }); if (best) return best; if (da === zl.length) return { p: null, voll: 1, live: 1, l: [] };
    if (!q.p) return null; var f = saison(q.z, von, n); return f === null ? null : { p: Math.round(q.p * f * belegung(q, M)), live: 0 };
  }
  function reise(q, von, n, M) {                                                          // alles zu einer Unterkunft fuer feste Tage
    var u = preisNacht(q, von, n, M); if (!u || !u.p) return u && u.voll ? { q: q, von: von, bis: von + n, n: n, voll: 1, u: u } : null; var f = ohne(M) ? { p: 0, aus: 1, echt: 1, s: strecke(q.z, M.ab) } : flug(q.z, M.ab, von, von + n), jep = u.p * n / M.pers; return { q: q, von: von, bis: von + n, n: n, u: u, f: f, hotel: Math.round(jep), pp: Math.round(jep + f.p) };
  }
  function gesamt(r, M) { return Math.round(r.u.p * r.n) + (r.f && r.f.p || 0) * M.pers; }                    // was alle zusammen zahlen
  function termine(o, M, fest) {                                                          // je Zahl der Naechte der beste Start im Zeitraum: der billigste aus Flug und Saison, bei Gleichstand das bessere Wetter
    var a = nr(M.von), b = nr(M.bis), n1 = Math.max(1, M.tage[0]), n2 = Math.max(n1, M.tage[1]), aus = []; if (b - a < n1) return [[a, Math.max(1, b - a)]]; n2 = Math.min(n2, b - a);
    var schritt = b - a - n1 > 45 && !M.we ? 2 : 1, mp = (fest || o.mp || 70) * belegung({ f: 0 }, M) / M.pers;
    for (var n = n2; n >= n1; n--) { var best = null, wert = 1e9; for (var s = a; s <= b - n; s += schritt) { if (M.we) { var d = new Date(s * 864e5).getUTCDay(); if (d < 4 && d || !d || (d + n) % 7 > 1) continue; } var f = saison(o, s, n); if (f === null) continue; var w = wetter(o, s, s + n), k = (ohne(M) ? 0 : flug(o, M.ab, s, s + n).p) + mp * f * n + (w ? wetterStrafe(w, o) * 3.5 : 0); if (k < wert - .5) { wert = k; best = s; } } if (best !== null) aus.push([best, n]); }
    return aus;
  }
  function gilt(t, von, bis, art) {                                                       // Texte wie "Im August sehr voll@8" oder "...@h,11-3" gelten nur in diesen Monaten und nur bei Hotels. Rueckgabe: Text oder ""
    var i = t.indexOf("@"); if (i < 0) return t; var k = t.slice(i + 1).split(","), z = false, m = false, x; k.forEach(function (q) { if (q === "h") { if (art === "b") z = true; return; } m = true; var a = q.split("-"), v = +a[0] - 1, b = +(a[1] || a[0]) - 1; for (x = von; x <= bis; x += 5) { var y = monat(x); if (v <= b ? y >= v && y <= b : y >= v || y <= b) m = 2; } }); return z || m === true ? "" : t.slice(0, i);
  }
  function ohneTag(t) { return t.split("@")[0]; }
  function wetterStrafe(w, o) {
    var s = 0; if (o.mi) { if (w.tag < 17) s += (17 - w.tag) * 3.2; if (w.tag > 30) s += (w.tag - 30) * 6; return s + Math.max(0, w.regen - 10) * 2.2; }          // Staedte, Berge und kuehle Kuesten: Dort will man herumlaufen und nicht baden
    if (w.tag < 24) s += (24 - w.tag) * 5; if (w.tag > 34) s += (w.tag - 34) * 6; if (w.meer && !o.stadt && w.meer < 22) s += (22 - w.meer) * 5; s += Math.max(0, w.regen - 6) * 2.5; return s;
  }
  var SELTEN = " NG CM GA AO ST SL ET DJ UG RW MW ZM SZ LS MZ BJ TG GH CI BD PK TL BN TJ KG KW BH DZ XK MD PY SR BO HN SV NI GU KM MG ";          // schoene Laender, aber selten Urlaubsziel und oft muehsam: stehen erst vorn, wenn man danach fragt
  function selten(o) { return SELTEN.indexOf(" " + o.l + " ") >= 0; }
  function gewollt(o, M) { return M.orte.indexOf(o.id) >= 0 || M.land.indexOf(o.l) >= 0 && M.land.length < 6 || !!M.region && o.r === M.region; }          // Ort oder Land steht ausdruecklich in den Filtern
  function ortPasst(o, M) {                                                               // null = passt, sonst der Grund
    if (M.nicht && (M.nicht.indexOf(o.id) >= 0 || M.nicht.indexOf(o.l) >= 0)) return "nicht"; if (M.orte.length && M.orte.indexOf(o.id) < 0) return "ort"; if (M.land.length && M.land.indexOf(o.l) < 0) return "land"; if (M.region && o.r !== M.region) return "land"; if (M.stil.length && !M.stil.every(function (s) { return o.art.indexOf(s) >= 0; })) return "stil"; if (M.insel && !o.insel) return "insel"; var hin = D.laender[o.l].hin; if (hin && hin[0] === 3 && !gewollt(o, M)) return "warnung";
    if (M.an === "a") { var f = fahrt(o, M); return !f ? "auto" : f.h < .75 && M.orte.indexOf(o.id) < 0 ? "nah" : M.fahr && f.h > M.fahr + .25 || !M.fahr && f.h > 15 && !gewollt(o, M) ? "fahrt" : null; }
    var s = strecke(o, M.ab); if (!M.ohneflug && nahbei(o, M)) return "nah"; if (M.flug && s.h > M.flug + .25) return "flug"; return null;
  }
  function nahbei(o, M) { var s = strecke(o, M.ab); return s.km < 280 || !gewollt(o, M) && o.auto === 1 && (o.berg || o.mi && s.km < 450); }          // so nah am Flughafen, dass niemand dorthin fliegt
  function entf(q) {                                                                      // [Meter, "Strand" oder "Meer"]. Liegt das Meer viel naeher als der naechste eingetragene Strand, zaehlt das Meer
    var t = q.t === undefined ? null : q.t, m = q.m === undefined ? null : q.m; return t !== null && (t <= 90 || m === null || t <= m + 250) ? [t, "Strand"] : m !== null ? [m, "Meer"] : null;
  }
  // Sterne schaetzen, wo die offene Karte keine kennt. Die Gewichte sind an 958 Hotels mit bekannten Sternen gelernt (26.12.2026): "ab 4" stimmt in 86 von 100 Faellen, "5" in 75 von 100
  var ST_L = /ritz|four seasons|regis|waldorf|mandarin|kempinski|rixos|regnum|maxx|gloria|cornelia|titanic|barut|voyage|iberostar selection|grand|palace|luxur|premium|deluxe|de luxe|royal|imperial|hyatt|jumeirah|anantara|banyan|sofitel|fairmont|intercontinental|conrad|raffles|one&only|steigenberger|marriott|hilton|sheraton|westin|meridien|radisson blu|swiss|collection|excelsior|m(ö|o)venpick|pullman|w hotel|ikos|lopesan|gran /i, ST_M = /ibis|novotel|mercure|holiday inn|best western|ramada|tui blue|riu|h10|barcel|melia|nh |leonardo|doubletree|hampton|courtyard|sol |globales|labranda|blau|thb|hsm|roc |smy|sunrise|be live|pestana|vila gal/i, ST_K = /hostel|pension|pansiyon|apart|studio|villa|guest|b&b|rooms|casa |residence|homes|hostal|inn\b/i,
    W4 = [.84, .34, -.4, 0, .17, .04, .3, -.07, .97, .73, .64, -.2, .91, .45, -.24, .62, .51, -.12, -.3, -.35, -.47, .24, -.64], W5 = [-2.05, .49, -.21, 0, -.08, -.25, .41, -.05, .55, 1.21, 1.29, -.18, 1.52, -.04, .22, .39, .11, .03, -.26, -.63, -.68, .44, -.17];
  function vermutet(q) {                                                                  // [Wahrscheinlichkeit fuer mindestens 4 Sterne, fuer 5 Sterne]
    if (q.vs && q.vp === q.p) return q.vs; var l = q.z.l, e = function (b) { return b ? 1 : 0; }, x = [1, e(q.a === 1), e(q.a === 2), e(q.a === 3), e(q.a === 4), e(q.f & AI), e(q.f & FR), e(q.f & ERW), Math.log(q.c || 1) / Math.LN10 - 2.5, (q.r - 4.3) * 2, q.p && q.z.mp ? Math.max(-1.5, Math.min(1.5, Math.log(q.p / q.z.mp))) : 0, e(!q.p), e(ST_L.test(q.n)), e(ST_M.test(q.n)), e(ST_K.test(q.n)), e(/spa\b|thalasso|wellness/i.test(q.n)), e(/resort|beach/i.test(q.n)), e(l === "TR"), e(l === "GR"), e(l === "ES"), e(l === "IT"), e(l === "EG"), e(q.z.stadt)], p = function (w) { return 1 / (1 + Math.exp(-w.reduce(function (s, v, i) { return s + v * x[i]; }, 0))); }; q.vp = q.p; return q.vs = [p(W4), p(W5)];
  }
  function sterneText(q) { if (q.s) return q.s + (q.s === 1 ? " Stern" : " Sterne"); var v = vermutet(q); return "Sterne nicht bekannt" + (v[1] >= .6 ? ", vermutlich 5" : v[0] >= .8 ? ", vermutlich 4 oder 5" : ""); }
  function kaum(q, n) {                                                                   // Sterne unbekannt: was wahrscheinlich keine 4 oder 5 Sterne hat, faellt weg (Pension, viel billiger als andere im Ort oder laut Schaetzung)
    if (n < 4) return false; if (q.a === 4 || /pension|pansiyon|hostel|guest ?house|\bapart(ments?)?\b|\bstudios?\b/i.test(q.n) && !/hotel|resort/i.test(q.n) || q.p && q.z.mp && q.p < q.z.mp * (n === 5 ? .8 : .5)) return true; var v = vermutet(q); return n === 5 ? v[1] < .22 : v[0] < .55;
  }
  function sandig(o) { return /[Ss]and/.test([o.i].concat(o.g).join(" ")) && !/[Kk]ies/.test(o.d.join(" ")); }          // solange die Strandkarte eines Ortes fehlt, zaehlt seine Beschreibung
  function passt(q, M) {                                                                  // Filter einer Unterkunft: null = passt, sonst der Grund. "sterne?" = Sterne unbekannt, "extra?" = nicht bekannt, ob Sauna und Co. dabei sind
    var offen = 0; if (M.ex) { var da = hat(q, M.ex); if (da === 0) return "ex"; if (da === null) offen = 1; }
    if (q.art === "h" && M.wer === "b") { /* Haeuser und Wohnungen: Schlafzimmer stehen nicht in den Daten, das sagt die Seite dazu */ } else if (q.art === "h") {
      if (M.kost === "ai" && !(q.f & AI)) return "kost"; if (M.kost === "ohne" && q.f & AI) return "kost"; if (M.kost === "fr" && !(q.f & (FR | AI))) return "kost";
      if (M.erw && !(q.f & ERW)) return "erw"; if (M.stern && q.s && q.s < M.stern) return "stern";
    } else { if (q.pe < M.pers) return "pers"; if (M.raum === "ganz" && q.a) return "raum"; if (M.sz && q.sz < M.sz) return "sz"; if (q.mn > M.tage[1]) return "naechte"; }
    if (M.note && q.r < M.note) return "note"; var e = entf(q); if (M.meer && (!e || e[0] > M.meer || q.z.stadt && q.t !== null && q.t !== undefined && q.t > M.meer)) return "meer"; if (q.art === "h" && M.wer === "b") return offen ? "extra?" : null; if (M.sand && !(q.sa === 1 && q.t !== null && q.t < 800) && q.art === "h" && (q.z.kt || !sandig(q.z))) return "sand";
    return M.stern && q.art === "h" && !q.s ? kaum(q, M.stern) ? "stern" : offen ? "extra?" : "sterne?" : offen ? "extra?" : null;
  }
  function suche(M, hoechstens) {
    var l = M.wer === "b" ? B.concat(HA) : HO, orte = {}, z = { alle: l.length, ort: 0, filter: 0, geld: 0, billiger: 0, teurer: 0, warm: 0, ohnepreis: 0, orte: 0 }, T = [], offen = [], gruende = {};
    L.forEach(function (o) { var g = ortPasst(o, M); if (g) return; var t = termine(o, M).filter(function (x) { if (!M.warm) return true; var w = wetter(o, x[0], x[0] + x[1]); return w && w.tag >= M.warm; }); if (t.length) { orte[o.id] = t; z.orte++; } else z.warm++; });
    l.forEach(function (q) {
      var t = orte[q.z.id]; if (!t) return; z.ort++; var g = passt(q, M), unklar = g === "sterne?" ? 1 : g === "extra?" ? 2 : 0; if (g && !unklar) { gruende[g] = (gruende[g] || 0) + 1; return; } z.filter++;
      var r = null, bill = null, teu = null, irgend = false;
      for (var i = 0; i < t.length && !r; i++) { if (q.art === "b" && t[i][1] < q.mn) continue; var x = reise(q, t[i][0], t[i][1], M); if (!x || !x.pp) continue; irgend = true; if (M.nacht ? x.u.p > M.nacht * (q.art === "b" ? 1 : zimmer(M)) : x.pp > M.bud[1]) teu = x; else if (!M.nacht && M.bud[0] > BMIN && x.pp < M.bud[0]) bill = bill || x; else r = x; }
      if (!irgend) { if (!q.p && q.art === "h") { z.ohnepreis++; if (nurHaus(q)) z.haeuser = (z.haeuser || 0) + 1; offen.push({ q: q, von: t[0][0], n: t[0][1], bis: t[0][0] + t[0][1], unklar: unklar }); } return; }
      if (!r) { if (bill) { z.billiger++; bill.zu = "billig"; } else z.teurer++; return; }
      r.unklar = unklar; r.pkt = punkte(r, M); z.geld++; T.push(r);
    });
    T.sort(function (a, b) { return b.pkt - a.pkt; }); var klar = T.filter(function (r) { return !r.unklar; }), un = T.filter(function (r) { return r.unklar; }), wie = function (r) { return r.pkt + (M.stern > 3 ? 40 * vermutet(r.q)[M.stern === 5 ? 1 : 0] : 0) + (r.unklar === 2 && womoeglich(r.q) ? 30 : 0); }; if (M.stern > 3 || M.ex) un.sort(function (a, b) { return wie(b) - wie(a); });          // Sterne unbekannt: erst nach allen, bei denen sie stimmen
    offen.forEach(function (r) { r.pkt = punkte(r, M); }); offen.sort(function (a, b) { return !!a.unklar - !!b.unklar || (a.q.p === 0) - (b.q.p === 0) || (a.unklar && (M.stern > 3 || M.ex) ? wie(b) - wie(a) : b.pkt - a.pkt); }); if (offen.length > 1) offen = mische(offen, M);          // passt, aber der Preis fehlt noch: die besten zuerst, sie werden live gefragt
    return { l: klar.length ? mische(klar, M).concat(un.length ? mische(un, M) : []) : mische(un, M), z: z, offen: offen, gruende: gruende, n: T.length, u: un.length };
  }
  function mische(T, M) {                                                                 // vorn sollen verschiedene Orte stehen, sonst kaemen zehn Hotels aus einem Ort
    if (M.orte.length === 1) return T; var je = {}, vorn = [], rest = [], nurEin = M.land.length === 1 || !!M.region || M.orte.length > 1; T.forEach(function (r) { var o = r.q.z, a = je[o.id] || 0, b = je["l" + o.l] || 0; if (vorn.length < 24 && a < (nurEin ? 4 : 2) && (nurEin || b < 5)) { je[o.id] = a + 1; je["l" + o.l] = b + 1; vorn.push(r); } else rest.push(r); }); return vorn.concat(rest);
  }

  // ================================================================ Punkte von 0 bis 100
  function platz(r, M) {                                                                  // Preisplatz dieser Reise, 0 = billigste. Ist der Preis live geprueft, zaehlt der und nicht der gespeicherte
    var q = r.q, f; if (q.pl === undefined || q.art === "b" || !r.u || !r.u.live || !r.u.p || !(f = saison(q.z, r.von, r.n))) return q.pl; var p = r.u.p / f / belegung(q, M), n = 0; while (n < q.ps.length && q.ps[n] < p) n++; return Math.min(1, n / (q.ps.length - 1));
  }
  function bayes(q) { var k = q.art === "b" ? 25 : 150, m = q.art === "b" ? 4.7 : 4.15; return (q.r * q.c + m * k) / (q.c + k); }
  function naehe(q) { var e = entf(q); e = e && e[0] + (e[1] === "Meer" ? 60 : 0); if (q.z.stadt || q.z.binnen) return .6; if (e === null) return .3; return e <= 100 ? 1 : e <= 300 ? 1 - (e - 100) / 200 * .12 : e <= 800 ? .88 - (e - 300) / 500 * .3 : e <= 2500 ? .58 - (e - 800) / 1700 * .4 : .1; }
  function teile(r, M) {
    var q = r.q, o = q.z, w = wetter(o, r.von, r.bis), n = bayes(q), a = q.art === "b" ? (n - 4.4) / .55 : (n - 3.6) / 1.25, wt = !w ? .55 : Math.max(0, 1 - wetterStrafe(w, o) / 55), h = weg(o, M), au = M.an === "a", hin = D.laender[o.l].hin, pl = platz(r, M), s = pl === undefined ? .5 : 1 - pl;
    return [["Bewertung der Gäste", 38 * Math.max(0, Math.min(1, a)), 38], ["Nähe zum Meer", 20 * naehe(q), 20], ["Preis gegen ähnliche im Ort", 17 * s, 17], ["Wetter in dieser Zeit", 17 * wt, 17], [au ? "Fahrzeit" : "Flugzeit", 8 * Math.max(0, 1 - Math.max(0, h - (au ? 3 : 2)) / 10), 8], ["Hinweise und Lücken", -(hin && hin[0] === 3 ? 40 : hin && hin[0] === 2 ? 4 : 0) - (selten(o) && !gewollt(o, M) ? 14 : 0) - (r.unklar ? 5 : 0) - (q.c < 40 && q.art === "h" ? 4 : 0), 0]];
  }
  function punkte(r, M) { return Math.max(1, Math.min(99, Math.round(teile(r, M).reduce(function (a, x) { return a + x[1]; }, 0)))); }

  // ================================================================ Dafuer und dagegen
  function notiz(t, M, h) { return M.an === "a" ? !/Flug|Flüge/.test(t) && !(h > 7 && /mit dem Auto erreichbar/.test(t)) : !/^Auch mit dem Auto|mit dem Auto erreichbar$/.test(t); }          // wer faehrt, will nichts ueber Fluege lesen, und umgekehrt
  function gruende(r, M) {
    var q = r.q, o = q.z, p = [], c = [], P = function (g, t) { p.push([g, t]); }, C = function (g, t) { c.push([g, t]); }, w = wetter(o, r.von, r.bis), mo = MON[monat(r.von + (r.n >> 1))], hin = D.laender[o.l].hin, f = ferienIn(r.von, r.bis), h = weg(o, M), b = q.art === "b", ha = !b && M.wer === "b";
    var note = zahl(q.r, b ? 2 : 1) + " von 5", st = " bei " + mz(q.c, "Bewertung", "Bewertungen");
    if (b ? q.r >= 4.85 && q.c >= 15 : q.r >= 4.6 && q.c >= 80) P(9, "Sehr gut bewertet: " + note + st); else if (b ? q.r >= 4.65 : q.r >= 4.3) P(6, "Gut bewertet: " + note + st); else if (q.r < (b ? 4.5 : 3.9)) C(8, "Nur " + note + st);
    if (q.c < (b ? 15 : 50)) C(5, "Erst " + mz(q.c, "Bewertung", "Bewertungen") + ", das sagt noch wenig");
    if (!o.stadt && !o.binnen) {
      var t = q.t, d = entf(q), e = d ? d[0] : 1e9, am = d && d[1] === "Strand"; if (am && e <= 90) P(9, "Direkt am Strand"); else if (am && e <= 350) P(7, "Nur " + weite(e) + " bis zum Strand"); else if (e <= 120) P(6, "Nur " + weite(e) + " bis zum Meer"); else if (e <= 450) P(4, "Etwa " + weite(e) + " bis zum " + d[1]);
      if (e > 1500 && e < 1e9) C(8, "Weit weg vom Meer: " + weite(e)); else if (e > 600 && e < 1e9) C(5, weite(e) + " bis zum " + d[1]); if (q.sa === 1 && t !== null && t < 600) P(3, "Der nächste Strand hat Sand"); if (q.sa === 2 && t !== null && t < 1200) C(4, "Der nächste Strand hat Kies oder Steine");
    }
    if (!b) {
      if (ha || nurHaus(q)) { P(4, q.a === 5 ? "Bauernhof mit Ferienwohnungen" : q.a === 6 ? "Villa oder Ferienhaus" : "Ferienwohnungen im selben Haus"); if (r.u.z > 1) C(3.5, "Preis gilt für " + (r.u.z === zimmer(M) ? r.u.z + " Zimmer oder Wohnungen" : r.u.z + " Wohnungen") + " im selben Haus"); }
      else if (q.f & AI) P(M.kost === "ai" ? 8 : 5, "All-inclusive möglich"); else if (q.f & FR) P(2, "Frühstück möglich"); if (q.s >= 4) P(q.s === 5 ? 5 : 3, q.s + " Sterne"); if (q.s && q.s < 3) C(4, "Nur " + mz(q.s, "Stern", "Sterne")); if (r.unklar === 1 || r.unklar && M.stern && !q.s) C(6, "Sterne sind " + (/vermutlich/.test(sterneText(q)) ? "nur geschätzt" : "nicht bekannt") + ", bitte beim Buchen prüfen");
      if (q.f & ERW) P(M.erw ? 7 : 2, "Nur für Erwachsene"); if (q.f & FAM) P(2, "Auf Familien eingestellt"); if (q.a === 4) C(2, "Kleine Pension, meist wenig Extras");
      if (r.u.live && r.u.l.length > 2) { var lo = r.u.l[0][0], hi = r.u.l[r.u.l.length - 1][0]; if (hi > lo * 1.3) C(3, "Preise liegen weit auseinander: " + euro(lo) + " bis " + euro(hi) + " je Nacht, also genau vergleichen"); else P(3, mz(r.u.l.length, "Buchungsseite", "Buchungsseiten") + " verglichen, Preise liegen nah beieinander"); }
      if (!r.u.live) C(3, (ha || nurHaus(q) ? "Preis" : "Hotelpreis") + " ist geschätzt, der echte kann abweichen");
      if (M.ex) { var fe = M.ex & ~hatE(q), wa = exNamen(M.ex & (q.e || 0)); if (wa.length) P(8.5, wa.slice(0, 3).join(", ").replace(/, ([^,]*)$/, " und $1") + " laut eigener Website"); if (fe) C(6.5, obDabei(fe).replace(/^o/, "O") + ", wissen wir nicht. Frag beim Haus nach"); }
      else if (q.e & 4096) P(3.4, "Sauna" + (q.e & 1 ? " und Pool" : "")); else if (q.e & 1) P(3.2, "Pool");
    } else {
      if (q.e & 4096) P(M.ex & 4096 ? 8.5 : 4.5, "Sauna"); if (q.e & 512) P(3.5, "Whirlpool");
      if (q.a) C(6, "Nur ein Zimmer, der Rest der Wohnung wird geteilt"); else P(4, M.pers > 1 ? "Ganze Unterkunft für euch allein" : "Ganze Unterkunft für dich allein"); if (q.e & 1) P(5, "Pool"); if (q.e & 64) P(6, "Zugang direkt zum Strand"); if (q.e & 1024) P(4, "Meerblick"); if (q.e & 8) P(3, "Küche, du kannst selbst kochen"); if (q.sh) P(3, "Erfahrener Gastgeber (Superhost)"); if (q.e & 16) P(1, "Waschmaschine"); if (q.e & 32) P(2, "Kostenloser Parkplatz");
      if (w && w.tag > 28) { if (q.e & 2) P(4, "Klimaanlage"); else C(6, "Keine Klimaanlage angegeben, dabei wird es " + grad(w.tag) + " warm"); } C(3, "Preis ist vom " + (o.bs ? MON[+o.bs.slice(5, 7) - 1] + " " + o.bs.slice(0, 4) : "Herbst") + ", Reinigung und Gebühren kommen dazu"); C(2, "Kein Frühstück, keine Rezeption");
    }
    var pl = platz(r, M); if (pl !== undefined) { if (pl <= .25) P(7, "Günstiger als 3 von 4 ähnlichen " + (b || ha && !nurHaus(q) ? "Unterkünften" : nurHaus(q) ? "Häusern" : "Hotels") + " im Ort"); else if (pl >= .75) C(5, "Teurer als 3 von 4 ähnlichen " + (b || ha && !nurHaus(q) ? "Unterkünften" : nurHaus(q) ? "Häusern" : "Hotels") + " im Ort"); }
    if (M.bud[1] - r.pp >= 150 && r.pp < M.bud[1] * .85) P(3, "Bleibt " + euro(M.bud[1] - r.pp) + " unter deinem Höchstpreis");
    wetterGruende(o, w, mo, P, C);
    if (o.berg && o.zeit) { var im = monat(r.von + (r.n >> 1)) + 1; if (im >= o.zeit[0] && im <= o.zeit[1]) P(5, "Im " + mo + " gute Wanderzeit"); else C(4.5, im < 5 || im > 10 ? "Im " + mo + " liegt oben meist Schnee, viele Bergwege sind zu" : "Beste Wanderzeit ist " + MON[o.zeit[0] - 1] + " bis " + MON[o.zeit[1] - 1]); }
    if (M.an === "a") { if (h <= 5) P(4, "Mit dem Auto nur etwa " + stunden(h)); else if (h > 9) C(5, "Lange Fahrt, etwa " + stunden(h) + " ohne Pausen"); if (o.auto === 2) C(4, "Fähre oder Autozug kostet extra, früh buchen"); }
    else if (!M.ohneflug) { if (h <= 3.3) P(4, "Kurzer Flug, etwa " + stunden(h)); else if (h > 6) C(6, "Langer Flug, etwa " + stunden(h) + (h > 8.5 ? ", meist mit Umsteigen" : "")); if (r.f && r.f.echt && r.f.um > 0) C(3, "Der günstigste Flug hat " + mz(r.f.um, "Umstieg", "Umstiege")); }
    if (f.anteil >= .2) C(f.anteil >= .6 ? 6 : 4, "In " + f.wo + " sind " + f.name + ", dann ist es voller und teurer"); else if ((f = brueckentag(r.von, r.bis))) C(2.5, "Um den " + tag(f) + " machen viele ein langes Wochenende, dann ist es voller"); hinweis(hin, C);
    o.g.forEach(function (t, i) { t = gilt(t, r.von, r.bis, q.art); if (t && notiz(t, M, h)) P(3.5 - i * .6, t); }); o.d.forEach(function (t, i) { t = gilt(t, r.von, r.bis, q.art); if (t && notiz(t, M, h)) C(4.5 - i * .7, t); }); var s = function (x, y) { return y[0] - x[0]; }; return { pro: p.sort(s).map(function (x) { return x[1]; }), con: c.sort(s).map(function (x) { return x[1]; }) };
  }
  function stunden(h) { var x = Math.round(h * 2) / 2; if (x < 1) return "eine halbe Stunde"; if (x === 1) return "eine Stunde"; return (x % 1 ? zahl(Math.floor(x)) + "½" : zahl(x)) + NB + "Stunden"; }
  function hinweis(hin, C) { if (hin && hin[0] === 3) C(30, "Das Auswärtige Amt warnt vor Reisen in dieses Land"); else if (hin && hin[0] === 2) C(9, "Teilreisewarnung: Das Auswärtige Amt rät von Teilen des Landes ab"); }
  function wetterGruende(o, w, mo, P, C) {
    var wi = o.berg && /^(Dezember|Januar|Februar|März)$/.test(mo); if (!w) return; if (w.tag >= 23 && w.tag <= 33.5) P(6, "Im " + mo + " meist " + grad(w.tag) + (w.sonne >= 7 ? " und " + Math.round(w.sonne) + " Sonnenstunden am Tag" : "")); else if (o.mi && w.tag >= 15 && w.tag < 23) P(4, "Im " + mo + " angenehme " + grad(w.tag)); else if (w.tag < (o.mi ? 15 : 20)) C(wi ? 3 : o.mi ? 5 : 8, wi ? "Im " + mo + " kalt, am Tag etwa " + grad(w.tag) : "Im " + mo + " nur etwa " + grad(w.tag)); else if (w.tag > 33.5) C(6, "Im " + mo + " sehr heiß, im Schnitt " + grad(w.tag));
    if (w.meer && !o.stadt && !(o.mi && w.meer < 21.5)) { if (w.meer >= 23) P(5, "Das Meer ist mit " + grad(w.meer) + " schön warm"); else if (w.meer < 20) C(6, "Das Meer hat nur " + grad(w.meer)); else if (w.meer < 21.5) C(4, "Das Meer ist mit " + grad(w.meer) + " noch frisch"); } if (w.regen >= 9) C(wi ? 3 : 7, "Im " + mo + (wi ? " schneit oder regnet" : " regnet") + " es an etwa " + Math.round(w.regen) + " Tagen"); else if (w.regen <= 2) P(3, "Im " + mo + " regnet es fast nie");
  }
  function ortGruende(o, von, bis, M) { var p = [], c = [], P = function (g, t) { p.push([g, t]); }, C = function (g, t) { c.push([g, t]); }, h = weg(o, M), s = function (x, y) { return y[0] - x[0]; }; o.g.forEach(function (t, i) { t = gilt(t, von, bis, M.wer); if (t && notiz(t, M, h)) P(8 - i, t); }); o.d.forEach(function (t, i) { t = gilt(t, von, bis, M.wer); if (t && notiz(t, M, h)) C(8 - i, t); }); wetterGruende(o, wetter(o, von, bis), MON[monat((von + bis) >> 1)], P, C); if (M.an === "a") { if (h <= 5) P(4, "Mit dem Auto nur etwa " + stunden(h)); else if (h > 9 && h < 90) C(5, "Lange Fahrt, etwa " + stunden(h) + " ohne Pausen"); if (o.auto === 2) C(4, "Fähre oder Autozug kostet extra"); } else if (h <= 3.3) P(4, "Kurzer Flug, etwa " + stunden(h)); else if (h > 6) C(5, "Langer Flug, etwa " + stunden(h)); if (o.s[monat((von + bis) >> 1)] === null) C(9, "In dieser Zeit haben die meisten Hotels zu"); hinweis(D.laender[o.l].hin, C); return { pro: p.sort(s).map(function (x) { return x[1]; }), con: c.sort(s).map(function (x) { return x[1]; }) }; }
  function ortWert(o, von, bis, M) { var w = wetter(o, von, bis), f = ohne(M) ? { p: 0, aus: 1, echt: 1, s: strecke(o, M.ab) } : flug(o, M.ab, von, bis), s = saison(o, von, Math.max(1, bis - von)); return { o: o, w: w, f: f, h: weg(o, M), nacht: o.mp && s ? Math.round(o.mp * s) : null, wert: w ? 100 - wetterStrafe(w, o) - weg(o, M) * 1.5 - (o.stadt ? 8 : 0) - (selten(o) ? 14 : 0) : 0 }; }

  // ================================================================ Live-Preise eintragen
  function live(d, von, n, M, l, t, z) { if ((z || 1) > 1) l = (l || []).filter(function (x) { return x[1] !== "StayForLong"; });          // teilt bei mehreren Zimmern den Preis fuer eins
    l = (l || []).map(function (x) { return [x[0], /^official/i.test(x[1]) ? "Hotel direkt" : x[1]]; }); LP[lpKey({ d: d }, von, n, M, z || zimmer(M))] = { l: l, t: t }; }
  function hatLive(q, von, n, M, z) { return z ? !!LP[lpKey(q, von, n, M, z)] : zListe(q, M).every(function (y) { return !!LP[lpKey(q, von, n, M, y)]; }); }

  // ================================================================ Links zu anderen Seiten, Filter schon eingetragen
  function u(t) { return encodeURIComponent(t); }
  function wort(o) { var n = o.n.split(" und ")[0].split(" (")[0].split(", ")[0], l = D.laender[o.l].n; return n + (o.berg ? ", " + o.r.split(" und ")[0] : n === l || l.indexOf(n) >= 0 ? "" : ", " + l); }
  function b64(b) { return btoa(String.fromCharCode.apply(null, b)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); }
  function ghotels(text, von, bis) {                                                      // Google Hotels mit Anreise, Abreise und Euro. Die Tage stehen verpackt im Feld ts, so baut Google die Adresse selbst
    var F = function (nr, b) { return [nr << 3 | 2, b.length].concat(b); }, T = function (d) { var t = iso(d).split("-"), j = +t[0]; return [8, j & 127 | 128, j >> 7, 16, +t[1], 24, +t[2]]; }, n = Math.min(99, bis - von);
    return "https://www.google.com/travel/search?q=" + u(text) + "&ts=" + b64([8, 1].concat(F(3, F(1, F(3, [])).concat(F(2, F(2, F(1, T(von)).concat(F(2, T(bis)), [24, n])).concat(F(6, [16, 1]))))), F(5, F(1, F(7, [69, 85, 82]))))) + "&hl=de&gl=de&curr=EUR";
  }
  var BOOKING = { 0: "hotelfacility=433", 1: "roomfacility=11", 2: "hotelfacility=107", 3: "roomfacility=999", 4: "roomfacility=34", 5: "hotelfacility=2", 6: "ht_beach=1", 7: "roomfacility=17", 8: "hotelfacility=4", 9: "hotelfacility=63", 10: "roomfacility=108", 12: "hotelfacility=10", 13: "roomfacility=71", 14: "hotelfacility=182" };
  var AIRBNB = { 0: 7, 1: 5, 2: 4, 3: 8, 4: 33, 5: 9, 9: 25, 11: 47, 12: 223, 13: 27, 14: 97 }, FEWO = { 0: "amenities_facilities_group=pool", 3: "common_spaces_group=kitchen", 8: "house_rules_group=pets_allowed", 9: "amenities_facilities_group=hot_tub" };
  function bitListe(ex, T) { return Object.keys(T).filter(function (i) { return ex & 1 << i; }).map(function (i) { return T[i]; }); }
  function exBooking(ex) { return bitListe(ex, BOOKING); }                                // ["hotelfacility=10", …]
  function exAirbnb(ex) { return bitListe(ex, AIRBNB).map(function (n) { return "&amenities%5B%5D=" + n; }).join("") + (ex & 256 ? "&pets=1" : ""); }
  function exFewo(ex) { return bitListe(ex, FEWO).map(function (n) { return "&" + n; }).join(""); }
  function exText(ex) { return ex ? ", mit " + exNamen(ex).slice(0, 2).join(" und ") : ""; }
  function linksHotel(q, r, M) {
    var a = iso(r.von), b = iso(r.bis), w = wort(q.z).split(", "), n = q.n + (q.n.toLowerCase().indexOf(w[0].toLowerCase()) < 0 ? ", " + w[0] : "") + (w[1] ? ", " + w[1] : ""), z = r.u && r.u.z || (q.haus && M.wer === "b" ? einheiten(M) : zimmer(M));
    return (q.web ? [["Website des Hauses", "https://" + q.web, "direkt fragen, oft der beste Preis"]] : []).concat([["Tripadvisor", "https://www.tripadvisor.de/Hotel_Review-" + (q.u || "g" + q.g + "-d" + q.d) + ".html", "alle Angebote auf einen Blick"], ["Booking.com", "https://www.booking.com/searchresults.de.html?ss=" + u(n) + "&checkin=" + a + "&checkout=" + b + "&group_adults=" + M.pers + "&no_rooms=" + z + "&group_children=0&selected_currency=EUR", "mit deinen Tagen"],
      ["Google Hotels", ghotels(n, r.von, r.bis), "Preise vieler Seiten für deine Tage"], ["HolidayCheck", "https://www.google.com/search?q=" + u("holidaycheck " + n), "Meinungen auf Deutsch, über die Google-Suche"]]);
  }
  function linksBnb(q, r, M) { return [["Airbnb", "https://www.airbnb.de/rooms/" + q.d + "?check_in=" + iso(r.von) + "&check_out=" + iso(r.bis) + "&adults=" + M.pers, "mit deinen Tagen, Endpreis und freie Tage"]]; }
  function gfluege(ab, nach, von, bis, n) {                                               // Adresse, wie Google Fluege sie selbst baut: Strecke, Tage und Personen stehen verpackt im Feld tfs
    var S = function (t) { return t.split("").map(function (c) { return c.charCodeAt(0); }); }, L = function (tag, b) { return [tag, b.length].concat(b); }, F = function (a) { return [8, 1].concat(L(18, S(a))); }, W = function (d, a, b) { return L(26, L(18, S(d)).concat(L(106, F(a)), L(114, F(b)))); }, b = [8, 28, 16, 2].concat(W(von, ab, nach), W(bis, nach, ab)), i;
    for (i = 0; i < n; i++) b.push(64, 1); b.push(72, 1, 112, 1, 130, 1, 11, 8, 255, 255, 255, 255, 255, 255, 255, 255, 255, 1, 152, 1, 1); return "https://www.google.com/travel/flights/search?tfs=" + b64(b) + "&hl=de&gl=de&curr=EUR";
  }
  function linksFlug(o, M, von, bis) {
    var a = iso(von), b = iso(bis), z = strecke(o, M.ab).ziel, k = function (x) { return x.slice(2).replace(/-/g, ""); };
    return [["Google Flüge", gfluege(M.ab, z, a, b, M.pers), "echte Preise für deine Tage"], ["Skyscanner", "https://www.skyscanner.de/transport/fluge/" + M.ab.toLowerCase() + "/" + z.toLowerCase() + "/" + k(a) + "/" + k(b) + "/?adultsv2=" + M.pers, "mit deinen Tagen"], ["Kayak", "https://www.kayak.de/flights/" + M.ab + "-" + z + "/" + a + "/" + b + "/" + M.pers + "adults?sort=price_a", "mit deinen Tagen"]];
  }
  function linksAuto(o, M) { var s = D.start[startNr(M)], u_ = "https://www.google.com/maps/dir/?api=1&origin=" + u(s[1]) + "&destination=" + o.p[0] + "," + o.p[1]; return [["Route bei Google Maps", u_ + "&travelmode=driving", "mit Verkehr und genauer Zeit"], ["Mit Bahn und Bus", u_ + "&travelmode=transit", "falls ihr das Auto stehen lasst"]]; }
  function linksHaus(o, M, von, bis) {                                                    // ganze Haeuser direkt bei den Buchungsseiten: Tage, Personen, Schlafzimmer und Hoechstpreis sind eingetragen
    var a = iso(von), b = iso(bis), n = wort(o), sz = M.sz || Math.max(1, Math.ceil(M.pers / 2)), max = Math.max(20, Math.round((M.nacht || (M.bud[1] - (ohne(M) ? 0 : flug(o, M.ab, von, bis).p)) * M.pers / Math.max(1, bis - von)))), was = "ab " + mz(sz, "Schlafzimmer", "Schlafzimmern") + ", bis " + euro(max) + " pro Nacht" + exText(M.ex & ~3072), nurFewo = M.ex & ~265 & ~512;
    return [["Airbnb", "https://www.airbnb.de/s/" + u(n.replace(/, /g, "--").replace(/ /g, "-")) + "/homes?checkin=" + a + "&checkout=" + b + "&adults=" + M.pers + "&min_bedrooms=" + sz + "&price_max=" + max + "&room_types%5B%5D=Entire%20home%2Fapt" + exAirbnb(M.ex), was], ["Booking.com", "https://www.booking.com/searchresults.de.html?ss=" + u(n) + "&checkin=" + a + "&checkout=" + b + "&group_adults=" + M.pers + "&no_rooms=1&group_children=0&selected_currency=EUR&nflt=ht_id%3D213%3Bht_id%3D220%3Bht_id%3D201%3Bentire_place_bedroom_count%3D" + sz + exBooking(M.ex).map(function (x) { return "%3B" + u(x); }).join(""), "Villen, Ferienhäuser, Wohnungen ab " + mz(sz, "Schlafzimmer", "Schlafzimmern") + exText(M.ex & ~2048)], ["FeWo-direkt", "https://www.fewo-direkt.de/search?destination=" + u(n + (o.berg ? ", " + D.laender[o.l].n : "")) + "&startDate=" + a + "&endDate=" + b + "&adults=" + M.pers + "&bedroom_count_gt=" + sz + exFewo(M.ex), "Ferienhäuser von privat" + (nurFewo ? ". " + exNamen(nurFewo).slice(0, 2).join(" und ") + " kann man dort nicht einstellen" : "")]];
  }
  function linksOrt(o, M, von, bis) {
    var a = iso(von), b = iso(bis), n = wort(o), f = [], s = M.stern || 0; for (var i = s; i && i <= 5; i++) f.push("class%3D" + i); if (M.kost === "ai") f.push("mealplan%3D4"); if (M.kost === "fr") f.push("mealplan%3D1"); if (M.meer) f.push("ht_beach%3D1"); exBooking(M.ex).forEach(function (x) { x = u(x); if (f.indexOf(x) < 0) f.push(x); });
    var bn = Math.max(1, bis - von), p2 = Math.round(Math.max(20, (M.bud[1] - (ohne(M) ? 0 : flug(o, M.ab, von, bis).p)) * M.pers / bn));
    return { hotel: [["Booking.com", "https://www.booking.com/searchresults.de.html?ss=" + u(n) + "&checkin=" + a + "&checkout=" + b + "&group_adults=" + M.pers + "&no_rooms=" + zimmer(M) + "&group_children=0&selected_currency=EUR" + (f.length ? "&nflt=" + f.join("%3B") : ""), "Tage, Sterne und Verpflegung sind schon eingestellt" + exText(M.ex & ~2048)], ["Google Hotels", ghotels("Hotels " + n + (M.ex & 4096 ? " mit Sauna" : M.ex & 1 ? " mit Pool" : "") + (s ? " " + s + " Sterne" : "") + (M.kost === "ai" ? " all inclusive" : ""), von, bis), "vergleicht viele Seiten für deine Tage"]],
      bnb: [["Airbnb", "https://www.airbnb.de/s/" + u(n.replace(/, /g, "--").replace(/ /g, "-")) + "/homes?checkin=" + a + "&checkout=" + b + "&adults=" + M.pers + "&price_max=" + p2 + (M.raum === "ganz" ? "&room_types%5B%5D=Entire%20home%2Fapt" : "") + (M.sz ? "&min_bedrooms=" + M.sz : "") + exAirbnb(M.ex), "Tage, Personen und Höchstpreis sind schon eingestellt" + exText(M.ex & ~3072)]] };
  }
  function linksPauschal() { return [["CHECK24", "https://urlaub.check24.de/", "vergleicht über 90 Reiseveranstalter"], ["HolidayCheck", "https://www.holidaycheck.de/", "Meinungen und Pauschalreisen"], ["TUI", "https://www.tui.com/", "eigener Veranstalter"], ["ab-in-den-urlaub", "https://www.ab-in-den-urlaub.de/", "Pauschalreisen im Vergleich"], ["weg.de", "https://www.weg.de/", "Pauschalreisen im Vergleich"]]; }

  return {
    regionen: regionen, gesamt: gesamt, maut: maut, mautEuro: mautEuro, BMIN: BMIN, autos: autos, fahrt: fahrt, autoKosten: autoKosten, startName: startName, ohne: ohne, weg: weg, nurHaus: nurHaus, einheiten: einheiten, zListe: zListe, linksAuto: linksAuto, linksHaus: linksHaus, ostern: ostern, gewollt: gewollt, HA: function () { return HA; },
    MON: MON, EX: EX, EXH: EXH, EXB: EXB, hatE: hatE, dinge: dinge, obDabei: obDabei, undListe: undListe, hat: hat, exNamen: exNamen, exBooking: exBooking, exAirbnb: exAirbnb, exFewo: exFewo, womoeglich: womoeglich, entf: entf, belegung: belegung, inOrt: inOrt, mitLand: mitLand, ohneTag: ohneTag, gilt: gilt, passtPreis: preisNacht, ARTEN: ARTEN, STD: STD, AI: AI, FR: FR, ERW: ERW, FAM: FAM, SPA: SPA, einlesen: einlesen, hotels: hotels, airbnbs: airbnbs, fluege: fluege, finde: finde, nr: nr, iso: iso, monat: monat, zahl: zahl, euro: euro, tag: tag, spanne: spanne, weite: weite, grad: grad, stunden: stunden, mz: mz, km: km,
    ferien: ferien, anteil: anteil, ferienIn: ferienIn, saison: saison, strecke: strecke, nahbei: nahbei, flug: flug, wetter: wetter, wetterStrafe: wetterStrafe, standard: standard, zimmer: zimmer, glaubhaft: glaubhaft, vermutet: vermutet, sterneText: sterneText, reise: reise, termine: termine, ortPasst: ortPasst, passt: passt, suche: suche, teile: teile, punkte: punkte, bayes: bayes, gruende: gruende, ortGruende: ortGruende, ortWert: ortWert, live: live, hatLive: hatLive,
    linksHotel: linksHotel, linksBnb: linksBnb, linksFlug: linksFlug, linksOrt: linksOrt, linksPauschal: linksPauschal, wort: wort, D: function () { return D; }, H: function () { return H; }, B: function () { return B; }, O: function () { return O; }, L: function () { return L; }, strand: function (q) { return q.sn >= 0 ? STRAND[q.sn] : ""; }
  };
})();
if (typeof module !== "undefined") module.exports = RZ;
