/* NecroBull: Tafel zum obersten Stock. Eigenen Bot bauen und ins Rennen schicken, das Buero einrichten, zum Mini-Spiel gehen.
   Gerechnet wird in eigener.js, gebaut in buero.js. Gemerkt wird auf dem Geraet (nb_buero, nb_bots) und, wenn jemand eingeloggt ist, in seinem Konto (bot/ki_dienst/konto.js). */
var NBBuero = (function () {
  "use strict";
  var A = null, NB = "\u00a0", K = {}, laedt = {}, W = null, ich = "", BL = [], ALLE = [], ENT = null, reiter = "tisch", sende = 0, da3d = false, blatt = null, OFF = {};
  var STANDARD = { m: "btc", a: "trend", n: 50, x: 10, sl: 8, tp: 0, h: 0, e: 100, sh: 0 }, FARBE = Buero.FARBEN, HAUPT = 'class="haupt klein2"';
  var LUPE = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3.500" y="3.500" width="17" height="17" rx="4"/><circle cx="8.500" cy="8.500" r="1.500"/><circle cx="15.500" cy="8.500" r="1.500"/><circle cx="8.500" cy="15.500" r="1.500"/><circle cx="15.500" cy="15.500" r="1.500"/><circle cx="12" cy="12" r="1.500"/></svg>';

  // ================================================================ Gemerktes. i = zu welchem Konto es gehoert: Wechselt die Person am Geraet, fangen beide mit ihrem eigenen Buero an
  function wer() { var i = window.NBKonto && NBKonto.ich(); return i ? i.id : ""; }
  function kann() { return !!(window.NBKonto && NBKonto.ich() && NBKonto.kann() >= 3); }
  function lies(k) { try { var x = JSON.parse(localStorage.getItem(k)); return x && (x.i || "") === ich ? x : null; } catch (e) { return null; } }
  function merke(k, o) { o.i = ich; try { localStorage.setItem(k, JSON.stringify(o)); } catch (e) { } }
  function bots() { return BL; }
  function merkeBots() { merke("nb_bots", { l: BL }); }
  function vorlade() { ich = wer(); var b = lies("nb_buero"), l = lies("nb_bots"); W = { v: Buero.sauber(b && b.v), t: b && b.t || 0 }; BL = l && Array.isArray(l.l) ? l.l.filter(function (x) { return x && x.r && x.n; }) : []; }
  function abgleich() {                                                                   // einmal beim Oeffnen der Seite und nach dem Einloggen: das Neuere gewinnt
    if (!kann()) return; NBKonto.ruf("/konto", { tu: "buero" }).then(function (r) { if (r.fehler) return; if (r.v && r.t > W.t) { W = { v: Buero.sauber(r.v), t: r.t }; merke("nb_buero", { v: W.v, t: W.t }); farbe(); if (Buero.da()) Buero.setz(W.v); malWahl(); } else if (W.t && (!r.v || W.t > r.t)) schickBuero(); });
    BL.forEach(function (b) { if (b.o) schickBot(b, true); }); holeBots();
  }
  function schickBuero() { clearTimeout(sende); sende = setTimeout(function () { if (kann()) NBKonto.ruf("/konto", { tu: "buero", v: W.v }); }, 1400); }
  function holeBots() {
    if (!kann()) return Promise.resolve(); return NBKonto.ruf("/konto", { tu: "bots" }).then(function (r) {
      if (r.fehler) return; ALLE = r.l; var meine = r.l.filter(function (b) { return b.i === ich; }).map(function (b) { var alt = BL.filter(function (x) { return x.nr === b.nr; })[0]; return { nr: b.nr, n: b.n, f: b.f, r: b.r, t: b.t, s: alt && alt.s }; }); BL = meine.concat(BL.filter(function (x) { return x.o && !meine.some(function (m) { return m.nr === x.nr; }); })).sort(function (a, b) { return a.nr - b.nr; }); merkeBots(); schirm(); if (blatt === "" || blatt && blatt !== "neu" && !ENT) neu();
    });
  }
  function schickBot(b, still) { return NBKonto.ruf("/konto", { tu: "bot", nr: b.nr, n: b.n, f: b.f, r: b.r }).then(function (r) { if (r.fehler) { if (!still) NBKonto.zettel(NBKonto.sagt(r)); return r; } delete b.o; b.t = r.t; merkeBots(); return r; }); }
  function farbe() { var e = A.ET.buero, f = FARBE[W.v.farbe], n = name(); if (e.farbe !== f || e.name !== n) { e.name = n; A.faerbe(e, f); if (Buero.da()) Haus.faerbe("buero", f, n); } }          // auch der Name an der Wand

  // ================================================================ Kurse: 4-Stunden-Kerzen der letzten zweieinhalb Jahre, eine Datei je Muenze
  function kerzen(m) {
    if (K[m] && Date.now() - K[m].geholt < 6e5) return Promise.resolve(frischPreis(m)); if (laedt[m]) return laedt[m];
    return laedt[m] = fetch(location.pathname.replace(/[^\/]*$/, "") + "kurse4-" + m + ".json?t=" + Math.floor(Date.now() / 3e5), { cache: "no-store" }).then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (j) { laedt[m] = null; K[m] = NBBot.kerzen(j); K[m].geholt = Date.now(); return frischPreis(m); }, function () { laedt[m] = null; if (K[m]) return K[m]; throw new Error("keine Kurse"); });
  }
  function frischPreis(m) { if (m === A.muenze() && A.live.px && A.live.t) NBBot.live(K[m], A.live.px, A.live.t); return K[m]; }
  function rennen(b) { return kerzen(b.r.m).then(function (k) { var E = NBBot.rennen(k, b.r, b.t / 1000); b.s = { eq: Math.round(E.eq * 100) / 100, pc: Math.round(E.pc * 100) / 100, ts: Date.now(), k: duenn(E.k, 40), d: E.offen ? E.offen.d : 0 }; return E; }); }
  function duenn(k, n) { if (k.length <= n) return k.map(rund); var o = [], i; for (i = 0; i < n; i++) o.push(rund(k[Math.round(i * (k.length - 1) / (n - 1))])); return o; }
  function rund(v) { return Math.round(v * 10) / 10; }
  function schirm() {                                                                     // der erste eigene Bot steht im Buero neben seinem Bildschirm
    var b = BL[0]; if (!b) { if (Buero.da()) Buero.bot(null, -1); return; } rennen(b).then(function (E) { merkeBots(); if (Buero.da()) Buero.bot({ n: b.n, eq: A.usd(E.eq, 2), pz: A.pz(E.pc), pc: E.pc, k: b.s.k }, b.f); }, function () { if (Buero.da()) Buero.bot({ n: b.n, eq: "Kurse kommen gleich", pz: "", pc: 0, k: null }, b.f); });
  }

  // ================================================================ Bausteine der Tafel
  function gesicht(f, n) { return NBKonto.gesicht(f, n, n); }
  function bildchen(k, n) { var i = Buero.ART.indexOf(k) - 2; return '<i class="bu-b" style="' + (k === "farbe" ? "background:" + FARBE[n] : k === "boden" ? "--x:" + n + ";--y:0" : "--x:" + n + ";--y:" + (i + 1)) + '"></i>'; }
  function reiterHtml() { return '<div class="wahl bu-reiter" role="group" aria-label="Was willst du ändern?">' + ["tisch", "ecke", "spiel", "wand", "tier", "deko", "farbe", "boden"].map(function (k) { return '<button type="button" data-bu="r:' + k + '" aria-pressed="' + (k === reiter) + '">' + Buero.WAHL[k].n + "</button>"; }).join("") + "</div>"; }
  function wahlHtml() { return '<div class="bu-wahl' + (reiter === "farbe" ? " farben" : "") + '" role="group" aria-label="' + Buero.WAHL[reiter].n + '">' + Buero.WAHL[reiter].o.map(function (n, i) { return '<button type="button" data-bu="w:' + i + '" aria-pressed="' + (W.v[reiter] === i) + '">' + bildchen(reiter, i) + "<span>" + n + "</span></button>"; }).join("") + "</div>"; }
  function malWahl() { var e = A.$("#bu-einrichten"); if (e && blatt === "") e.innerHTML = reiterHtml() + wahlHtml(); }
  function zeile(b, zu, wessen) {
    var s = b.s, off = s && s.d; return '<li><a class="rang bu-zeile" href="#buero/' + zu + '">' + gesicht(b.f, b.n) + '<span class="t"><b>' + A.esc(b.n) + "</b><span>" + (wessen ? "von " + A.esc(wessen) + ", " : "") + NBBot.MUENZE[b.r.m] + ", " + (!s ? "seit " + A.datum(b.t / 1000) : off ? (off > 0 ? "hat gerade gekauft" : "wettet auf fallende Kurse") : "wartet") + "</span></span>" + (s && s.k && s.k.length > 1 ? A.funke(84, 30, s.k, s.pc > .004 ? "#43e08b" : s.pc < -.004 ? "#ff7a7c" : "#8d99c4") : '<svg class="funke"></svg>') + '<span class="z">' + (s ? A.usd(s.eq) + '<span class="' + A.farbig(s.pc, 1) + '">' + A.pz(s.pc) + "</span>" : "") + "</span></a></li>";
  }
  function rekord() { var x = null; try { x = JSON.parse(localStorage.getItem("nb_spiel")); } catch (e) { } return x && x.i === ich || x && !ich ? x.p || 0 : 0; }

  // ================================================================ Seite: das Buero selbst
  function start() {
    var fremd = ALLE.filter(function (b) { return b.i !== ich; }), r = rekord();
    return '<section><h3>' + (BL.length > 1 ? "Deine Bots" : "Dein Bot") + "</h3>" + (BL.length ? '<ul class="liste">' + BL.map(function (b) { return zeile(b, "bot/" + b.nr); }).join("") + "</ul>" + (BL.length < 3 ? '<a class="mehrzeigen" href="#buero/neu">Noch einen bauen</a>' : "") : '<p class="leise">Du stellst die Regeln ein und siehst sofort, was mit echten Kursen der letzten zwei Jahre herausgekommen wäre. Danach tritt er mit 1.000' + NB + '$ Spielgeld gegen die anderen an.</p><p class="bu-los"><a ' + HAUPT + ' href="#buero/neu">Bot bauen</a></p>') + "</section>" +
      '<section><h3>Einrichten</h3><div id="bu-einrichten">' + reiterHtml() + wahlHtml() + "</div></section>" +
      '<section><h3>Pause machen</h3><a class="bu-spiel" href="spiel.html"><span class="bu-plakat" aria-hidden="true"></span><span class="t"><b>Bullenlauf</b><span>' + (r ? "Dein Rekord: " + A.zahl(r) + " Punkte" : "Spring über fallende Kurse und sammle Münzen.") + "</span></span></a></section>" +
      (fremd.length ? '<section><h3>Bots von anderen</h3><ul class="liste">' + fremd.slice(0, 20).map(function (b) { return zeile(b, "von/" + b.i + "/" + b.nr, b.w); }).join("") + "</ul></section>" : "") +
      '<p class="klein bu-klein">Alles hier ist Spielgeld. ' + (kann() ? "Dein Büro sieht nur du." : "Gespeichert wird auf diesem Gerät.") + "</p>";
  }
  function nachStart() { BL.concat(ALLE.filter(function (b) { return b.i !== ich; }).slice(0, 20)).forEach(function (b) { if (b.s && Date.now() - b.s.ts < 12e4) return; rennen(b).then(function () { if (blatt === "") spaeter(); }, function () { }); }); }
  var spaet = 0; function spaeter() { clearTimeout(spaet); spaet = setTimeout(function () { merkeBots(); if (blatt === "") neu(); }, 120); }

  // ================================================================ Seite: Bot bauen
  function freieNr() { for (var i = 1; i < 4; i++) if (!BL.some(function (b) { return b.nr === i; })) return i; return 3; }
  function entwurf(b) { ENT = b ? { nr: b.nr, n: b.n, f: b.f, r: Object.assign({}, b.r), alt: b } : { nr: freieNr(), n: "", f: 9, r: Object.assign({}, STANDARD, { m: A.muenze() }) }; try { var z = !b && JSON.parse(sessionStorage.getItem("nb_entwurf")); if (z && z.r && !z.alt) ENT = z; } catch (e) { } }
  function merkEntwurf() { if (ENT && !ENT.alt) try { sessionStorage.setItem("nb_entwurf", JSON.stringify(ENT)); } catch (e) { } }
  function regler(k, name, min, max, wert, text) { return '<label class="bb-r"><span>' + name + '</span><output data-out="' + k + '">' + text + '</output><input type="range" data-bb="' + k + '" min="' + min + '" max="' + max + '" step="1" value="' + wert + '" style="--p:' + ((wert - min) / (max - min)).toFixed(4) + '" aria-valuetext="' + text + '"></label>'; }
  function txt(k, r) { var v = r[k]; return k === "n" ? v + (v === 1 ? " Tag" : " Tage") : k === "x" ? v + NB + "%" : k === "sl" ? v ? "bei " + v + NB + "% Verlust" : "aus" : k === "tp" ? v ? "bei " + v + NB + "% Gewinn" : "aus" : k === "h" ? v ? "nach " + v + (v === 1 ? " Tag" : " Tagen") : "aus" : k === "e" ? v + NB + "% vom Konto" : ""; }
  function segment(k, l, v) { return '<div class="wahl" role="group">' + l.map(function (q) { return '<button type="button" data-bs="' + k + ":" + q[0] + '" aria-pressed="' + (q[0] === v) + '">' + q[1] + "</button>"; }).join("") + "</div>"; }
  function regeln() {
    var r = ENT.r, g = NBBot.GRENZEN[r.a], N = { trend: "Durchschnitt von", hoch: "Höher als in den letzten", tief: "Höchster Stand der letzten" };
    return "<section><h3>Womit handelt er?</h3>" + segment("m", [["btc", "Bitcoin"], ["eth", "Ethereum"], ["sol", "Solana"]], r.m) + "</section>" +
      "<section><h3>Wann kauft er?</h3>" + segment("a", [["trend", NBBot.ART.trend], ["hoch", NBBot.ART.hoch], ["tief", NBBot.ART.tief]], r.a) + '<p class="bb-satz" data-satz="kauf">' + NBBot.kauf(r) + "</p>" + regler("n", N[r.a], g.n[0], g.n[1], r.n, txt("n", r)) + (g.x ? regler("x", "So viel billiger", g.x[0], g.x[1], r.x, txt("x", r)) : "") + "</section>" +
      '<section><h3>Wann verkauft er?</h3><p class="bb-satz" data-satz="verkauf">' + NBBot.verkauf(r) + "</p>" + regler("sl", "Notbremse", 0, 30, r.sl, txt("sl", r)) + regler("tp", "Gewinn mitnehmen", 0, 60, r.tp, txt("tp", r)) + regler("h", "Spätestens", 0, 60, r.h, txt("h", r)) + "</section>" +
      "<section><h3>Wie mutig ist er?</h3>" + regler("e", "Einsatz", 10, 100, r.e, txt("e", r)) + '<button type="button" class="bb-schalter" role="switch" data-bs="sh:' + (r.sh ? 0 : 1) + '" aria-checked="' + !!r.sh + '"><span><b>Auch auf fallende Kurse wetten</b>Dreht der Kurs, macht er das Gegenteil und verdient, wenn es weiter fällt.</span><i></i></button></section>';
  }
  function bauen() {
    var b = ENT.alt; return '<div class="bb-fest" id="bb-fest" aria-live="polite"><p class="leise">Einen Moment, die Kurse laden.</p></div><section class="bb-wer"><button type="button" class="bb-fig" data-bu="figuren" aria-expanded="false" aria-label="Figur aussuchen">' + gesicht(ENT.f, "Bot") + '</button><label><span>Wie heißt er?</span><input type="text" id="bb-name" maxlength="20" autocomplete="off" autocorrect="off" spellcheck="false" enterkeyhint="done" placeholder="Name" value="' + A.esc(ENT.n) + '"></label><button type="button" class="mehrzeigen bb-los" data-bu="wuerfel">' + LUPE + 'Würfeln</button><div id="bb-figuren" hidden></div></section><div id="bb-regeln">' + regeln() + '</div><section id="bb-ergebnis"><h3>So wäre er gelaufen</h3><div id="bb-kurve" class="bild"></div><div id="bb-zahlen"></div></section>' +
      '<section class="bb-ab"><p class="nk-fehler" id="bb-fehler" role="alert"></p><button type="button" ' + HAUPT + ' data-bu="los">' + (b ? "Mit neuen Regeln starten" : "Ins Rennen schicken") + '</button><p class="klein">' + (b ? "Neue Regeln heißen neuer Start: Er fängt wieder mit 1.000" + NB + "$ an." : kann() ? "Wer eingeloggt ist, sieht deinen Bot mit deinem Benutzernamen. Du kannst ihn jederzeit herausnehmen." : "Er läuft auf diesem Gerät.") + " Kein echtes Geld, keine Anlageberatung.</p></section>";
  }
  var rNr = 0; function rechnen() {                                                       // nach jedem Regler: hoechstens einmal je Bild
    if (!ENT) return; var nr = ++rNr, r = ENT.r; kerzen(r.m).then(function (k) { if (nr !== rNr || !ENT) return; requestAnimationFrame(function () { if (nr === rNr && ENT) ergebnis(NBBot.test(k, r), k); }); }, function () { var f = A.$("#bb-fest"); if (nr === rNr && f) f.innerHTML = '<p class="leise">Die Kurse für ' + NBBot.MUENZE[r.m] + " werden gerade gesammelt. Schau in einer halben Stunde noch einmal vorbei. Einstellen und losschicken kannst du ihn schon.</p>"; });
  }
  function ergebnis(E, k) {
    var f = A.$("#bb-fest"), z = A.$("#bb-zahlen"), c = A.$("#bb-kurve"); if (!f || !z) return; var h = 100 * (E.halten / 1000 - 1), jahre = E.tage > 700 ? "zwei Jahren" : Math.round(E.tage / 30) + " Monaten", mk = NBBot.MUENZE[ENT.r.m];
    f.innerHTML = '<p><span>Aus 1.000' + NB + "$ wären in " + jahre + '</span><b class="' + A.farbig(E.pc, 0) + '">' + A.usd(E.eq) + "</b><span>geworden. " + mk + " nur halten: " + A.usd(E.halten) + ".</span></p>" + A.funke(120, 44, duenn(E.k, 60), E.pc >= 0 ? "#43e08b" : "#ff7a7c");
    var n = Math.min(160, E.k.length), P = [], H = [], i, j; for (i = 0; i < n; i++) { j = Math.round(i * (E.k.length - 1) / (n - 1)); P.push([NBBot.zeit(k, E.ab + j + 1), E.k[j]]); H.push([P[i][0], 1000 * k.c[E.ab + j] / k.c[E.ab]]); }
    A.kurve(c, { r: [{ n: A.esc(ENT.n || "Dein Bot"), f: "#ffc531", p: P }, { n: "Nur " + mk + " halten", f: "#a9b6e4", p: H }], h: 210, start: 1000, y: function (v) { return A.zahl(v); }, wert: function (v) { return A.usd(v); }, text: "Verlauf deines Bots gegen " + mk + " halten" });
    z.innerHTML = '<dl class="zahlen vier"><div><dt>Trades</dt><dd>' + (E.tr.length + (E.offen ? 1 : 0)) + "</dd></div><div><dt>davon mit Gewinn</dt><dd>" + (E.wr === null ? "noch keiner" : A.pct(E.wr, 0)) + "</dd></div><div><dt>größter Rückgang</dt><dd>" + A.pct(E.dd, 0) + "</dd></div><div><dt>Gebühren</dt><dd>" + A.usd(E.geb) + "</dd></div></dl>" + NBBot.urteil(E).map(function (t) { return '<p class="bb-urteil">' + t + "</p>"; }).join("") + '<p class="klein">Gerechnet mit echten Kursen, Gebühren sind abgezogen. Gute Ergebnisse von früher sagen wenig über später.</p>';
  }
  function nachBauen() { rechnen(); }
  function stell(k, v) {
    var r = ENT.r, g; if (k === "sh") r.sh = +v; else r[k] = v; if (k === "a") { g = NBBot.GRENZEN[v]; r.n = { trend: 50, hoch: 20, tief: 7 }[v]; if (v === "tief" && !r.tp && !r.h) { r.tp = 8; } } merkEntwurf(); var e = A.$("#bb-regeln"), fo = document.activeElement && document.activeElement.getAttribute("data-bs"); e.innerHTML = regeln(); if (fo) { var n = A.$('[data-bs^="' + k + ":" + (k === "sh" ? "" : v) + '"]', e); if (n) n.focus({ preventScroll: true }); } rechnen();
  }
  function los() {
    var i = A.$("#bb-name"), n = i.value.replace(/\s+/g, " ").trim(), f = A.$("#bb-fehler"), alt = ENT.alt; f.textContent = ""; if (!/^[A-Za-zÀ-ÖØ-öø-ÿ0-9](?:[A-Za-zÀ-ÖØ-öø-ÿ0-9 ._-]{0,18}[A-Za-zÀ-ÖØ-öø-ÿ0-9])$/.test(n)) { f.textContent = n ? "Der Name braucht 2 bis 20 Zeichen, ohne Sonderzeichen." : "Dein Bot braucht noch einen Namen."; i.focus(); return; }
    var b = { nr: ENT.nr, n: n, f: ENT.f, r: Object.assign({}, ENT.r), t: alt && NBBot.gleich(alt.r, ENT.r) ? alt.t : Date.now(), o: 1 }; BL = BL.filter(function (x) { return x.nr !== b.nr; }).concat(b).sort(function (x, y) { return x.nr - y.nr; }); merkeBots(); try { sessionStorage.removeItem("nb_entwurf"); } catch (e) { } ENT = null;
    var fertig = function () { schirm(); A.gehe("buero/bot/" + b.nr); NBKonto.zettel(alt ? b.n + " ist neu gestartet." : b.n + " ist im Rennen."); if (Buero.da()) Buero.geh("schirm"); }; if (kann()) schickBot(b).then(function (r) { if (r.fehler === "nameform") { BL = BL.filter(function (x) { return x !== b; }).concat(alt ? [alt] : []); merkeBots(); entwurf(alt); ENT.n = b.n; ENT.r = b.r; ENT.f = b.f; return; } fertig(); holeBots(); }); else fertig();
  }

  // ================================================================ Seite: ein Bot im Rennen
  function finde(b) { var h = b.split("/"); return h[0] === "bot" ? BL.filter(function (x) { return x.nr === +h[1]; })[0] : h[0] === "von" ? ALLE.filter(function (x) { return x.i === h[1] && x.nr === +h[2]; })[0] : null; }
  function wertBei(k, t) { var i = 0; while (i < k.length && k[i][0] <= t) i++; if (!i) return k[0][1]; if (i >= k.length) return k[k.length - 1][1]; var a = k[i - 1], b = k[i]; return a[1] + (b[1] - a[1]) * (t - a[0]) / (b[0] - a[0] || 1); }
  function detail(b) { return '<div id="bd"><p class="leise">Einen Moment, die Kurse laden.</p></div>'; }
  function nachDetail(b, meiner) {
    var m = b.r.m, t0 = b.t / 1000; Promise.all([kerzen(m), m === A.muenze() ? A.D() : A.holeDaten(m).catch(function () { return null; })]).then(function (q) {
      var e = A.$("#bd"), k = q[0], D = q[1]; if (!e) return; var E = NBBot.rennen(k, b.r, t0), mk = NBBot.MUENZE[m], h = 100 * (E.halten / 1000 - 1), o = E.offen, P = [[t0, 1000]], H = [[t0, 1000]], i, n = E.k.length, nx = NBBot.naechste(Date.now() / 1000), pr = function (v) { return A.usd(v, v < 1 ? 4 : v < 1000 ? 2 : 0); };
      for (i = 0; i < n; i++) { var t = Math.min(NBBot.zeit(k, E.ab + i + 1), Date.now() / 1000); if (t <= P[P.length - 1][0]) continue; P.push([t, E.k[i]]); H.push([t, 1000 * k.c[E.ab + i] / k.c[E.ab]]); }
      var R = [{ n: b.n, w: E.pc, ich: 1 }, { n: "Nur " + mk + " halten", w: h, halten: 1 }]; if (D) D.bots.forEach(function (x) { if (x.g !== "kontrolle") R.push({ n: x.n, w: 100 * ((D === A.D() ? A.konto(x) : x.eq) / wertBei(x.k, t0) - 1) }); }); ALLE.forEach(function (x) { if (x !== b && !(x.i === (b.i || ich) && x.nr === b.nr) && x.r.m === m && x.t <= b.t) { var F = NBBot.rennen(k, x.r, x.t / 1000), j = Math.max(0, E.ab - F.ab); R.push({ n: x.n, w: 100 * (F.eq / F.k[Math.min(j, F.k.length - 1)] - 1), wer: x.i === ich ? "auch deiner" : "von " + x.w }); } }); var frisch = E.wartet || !E.tr.length && !o; R.sort(function (x, y) { return frisch && x.ich !== y.ich ? (y.ich || 0) - (x.ich || 0) : y.w - x.w; });
      var z = R.filter(function (x) { return !x.halten; }), platz = z.findIndex(function (x) { return x.ich; }) + 1;
      e.innerHTML = '<section class="bd-kopf"><p class="bd-geld"><b>' + A.usd(E.eq, 2) + '</b><span class="' + A.farbig(E.pc, 2) + '">' + A.pz(E.pc, 2) + "</span></p><p class='leise'>" + (E.wartet ? "Gestartet mit 1.000" + NB + "$. Um " + A.uhr(nx) + " entscheidet er zum ersten Mal." : "Seit " + A.datum(t0) + ", " + A.uhr(t0) + ". " + mk + " nur halten: " + A.pz(h, 2) + ".") + "</p>" + (P.length > 2 ? '<div class="bild" id="bd-kurve"></div>' : "") + "</section>" +
        "<section><h3>Was macht er gerade?</h3><p>" + (o ? (o.d > 0 ? "Er hat am " + A.datum(o.t) + " bei " + pr(o.ein) + " gekauft" : "Er setzt seit " + A.datum(o.t) + " bei " + pr(o.ein) + " auf fallende Kurse") + " und liegt mit diesem Trade " + (o.p >= 0 ? A.usd(o.p, 2) + " im Plus." : A.usd(Math.abs(o.p), 2) + " im Minus.") + (o.sl ? " Die Notbremse sitzt bei " + pr(o.sl) + "." : "") + (o.tp ? " Bei " + pr(o.tp) + " nimmt er den Gewinn mit." : "") : "Er wartet auf sein Signal.") + " Alle vier Stunden schaut er neu hin, das nächste Mal um " + A.uhr(nx) + ".</p></section>" +
        "<section><h3>" + (frisch ? "Das Rennen" : "Platz " + platz + " von " + z.length) + '</h3><p class="leise">' + (frisch ? "Alle starten hier mit 1.000" + NB + "$, sobald dein Bot dabei ist." : "Alle Bots für " + mk + ", gemessen ab dem Start von " + A.esc(b.n) + ".") + '</p><ol class="bd-rang">' + z.concat(R.filter(function (x) { return x.halten; })).map(function (x, i) { return '<li' + (x.ich ? ' class="ich"' : x.halten ? ' class="ver"' : "") + "><span>" + (x.halten ? "" : i + 1) + "</span><b>" + A.esc(x.n) + (x.wer ? "<small>" + A.esc(x.wer) + "</small>" : "") + '</b><i class="' + A.farbig(x.w, 1) + '">' + A.pz(x.w) + "</i></li>"; }).join("") + "</ol></section>" +
        "<section><h3>So handelt er</h3>" + NBBot.worte(b.r).map(function (t) { return "<p>" + t + "</p>"; }).join("") + (function () { var T = NBBot.test(k, b.r); return '<p class="leise">Mit diesen Regeln wären aus 1.000' + NB + "$ in den letzten zwei Jahren " + A.usd(T.eq) + " geworden.</p>"; })() + (meiner ? '<p class="bu-los"><a class="mehrzeigen" href="#buero/aendern/' + b.nr + '">Regeln ändern</a><button type="button" class="mehrzeigen" data-bu="raus:' + b.nr + '">Aus dem Rennen nehmen</button></p>' : '<p class="bu-los"><button type="button" class="mehrzeigen" data-bu="kopie">Regeln übernehmen</button>' + (NBKonto.chef && NBKonto.chef() ? '<button type="button" class="mehrzeigen" data-bu="fort">Für alle entfernen</button>' : "") + "</p>") + "</section>" +
        (E.tr.length ? "<section><h3>Trades</h3><ul class='liste bd-trades'>" + E.tr.slice().reverse().slice(0, 30).map(function (x) { return "<li><span><b>" + (x.d > 0 ? "Gekauft bei " : "Auf fallend gesetzt bei ") + pr(x.ein) + "</b><span>" + { stop: "Notbremse", ziel: "Gewinn mitgenommen", zeit: "Zeit war um", signal: "Signal gedreht" }[x.g] + " bei " + pr(x.aus) + ", " + A.tag(x.ta) + '</span></span><span class="' + A.farbig(x.p) + '">' + A.plus(x.p, 2) + "</span></li>"; }).join("") + "</ul></section>" : "") + "<p class='klein bu-klein'>Spielgeld. Der Bot kauft nirgends etwas, keine Anlageberatung.</p>";
      if (P.length > 2) A.kurve(A.$("#bd-kurve"), { r: [{ n: A.esc(b.n), f: "#ffc531", p: P }, { n: "Nur " + mk + " halten", f: "#a9b6e4", p: H }], h: 200, start: 1000, y: function (v) { return A.zahl(v); }, wert: function (v) { return A.usd(v, 2); }, std: 1, text: "Konto von " + A.esc(b.n) }); b.s = { eq: Math.round(E.eq * 100) / 100, pc: Math.round(E.pc * 100) / 100, ts: Date.now(), k: duenn(E.k, 40), d: o ? o.d : 0 }; merkeBots();
    }, function () { var e = A.$("#bd"); if (e) e.innerHTML = "<p>Die Kurse für " + NBBot.MUENZE[m] + " werden gerade gesammelt. Dein Bot ist schon gestartet, in einer halben Stunde siehst du hier seinen Stand.</p>"; });
  }

  // ================================================================ Band und Inhalt. b = "" | neu | aendern/2 | bot/1 | von/<Konto>/1
  function neu() { if (blatt === null) return; var R = A.$("#rolle"), y = R.scrollTop; male(blatt, true); R.scrollTop = y; }
  function male(b, still) {
    b = b || ""; var B = A.$("#band"), I = A.$("#inhalt"), e = A.ET.buero, x = null, h = b.split("/"); if (h[0] === "neu" || h[0] === "aendern") { if (!still || !ENT) { x = h[0] === "aendern" ? finde("bot/" + h[1]) : null; if (h[0] === "aendern" && !x) b = ""; else entwurf(x); } } else { ENT = null; if (b) { x = finde(b); if (!x) b = blatt === b ? b : ""; } }
    if (!still) blick(ENT || b && h[0] === "bot" ? "schirm" : null); A.$("#tafel").classList.toggle("zimmer", b === "");
    blatt = b; var titel = b === "" ? name() : h[0] === "neu" ? "Bot bauen" : h[0] === "aendern" ? "Regeln ändern" : x ? x.n : "Bot", satz = b === "" ? "Hier bist du der Chef." : ENT ? "Schieb die Regler, das Ergebnis rechnet sofort mit." : x ? (h[0] === "von" ? "Ein Bot von " + A.esc(x.w) + " für " : "Dein Bot für ") + NBBot.MUENZE[x.r.m] + "." : "";
    B.innerHTML = '<span class="ziffer" aria-hidden="true">8</span>' + (b ? '<a class="zurueck" href="#buero">Zurück ins Büro</a>' : "") + '<h2 id="titel" tabindex="-1">' + A.esc(titel) + '</h2><p class="satz">' + satz + "</p>" + (b === "" ? '<p class="neben">Tippe im Zimmer etwas an oder such dir hier etwas aus.</p>' : "");
    I.innerHTML = b === "" ? start() : ENT ? bauen() : detail(x); if (b === "") nachStart(); else if (ENT) nachBauen(); else if (x) nachDetail(x, h[0] === "bot");
  }
  var nahe = null; function blick(k, fahr) {                                              // die Kamera faehrt dorthin, wo sich gerade etwas aendert. null = das ganze Zimmer
    if (k === "farbe" || k === "boden") k = null; if (k === nahe && k !== "tier" || !Haus.nah) return; nahe = k; if (k && Buero.da()) Haus.nah(Buero.ort(k), A.breit() ? 5 : 4.1); else Haus.nah(null); if (fahr) A.kamera();
  }
  function name() { var i = window.NBKonto && NBKonto.ich(); return i ? "Büro von " + i.name : "Dein Büro"; }
  function klick(ev) {
    var t = ev.target.closest && ev.target.closest("[data-bu],[data-bs],[data-fig]"); if (!t || !A.$("#inhalt").contains(t)) return; var q, k; if (t.hasAttribute("data-fig") && ENT) { ENT.f = +t.getAttribute("data-fig"); A.$(".bb-fig").innerHTML = gesicht(ENT.f, "Bot"); A.$("#bb-figuren").hidden = true; A.$(".bb-fig").setAttribute("aria-expanded", "false"); merkEntwurf(); return; }
    if (t.hasAttribute("data-bs")) { q = t.getAttribute("data-bs").split(":"); stell(q[0], q[1]); return; } q = (t.getAttribute("data-bu") || "").split(":"); k = q[0];
    if (k === "r") { reiter = q[1]; malWahl(); k = A.$('[data-bu="r:' + reiter + '"]'); if (k) k.focus({ preventScroll: true }); blick(reiter, true); if (Buero.da() && /^(tisch|ecke|spiel)$/.test(reiter)) Buero.geh(reiter); }
    else if (k === "w") { W.v[reiter] = +q[1]; W.t = Date.now(); merke("nb_buero", { v: W.v, t: W.t }); if (reiter === "farbe") farbe(); malWahl(); if (Buero.da()) Buero.setz(W.v, true); blick(reiter, true); schickBuero(); k = A.$('[data-bu="w:' + q[1] + '"]'); if (k) k.focus({ preventScroll: true }); }
    else if (k === "wuerfel") { ENT.r = NBBot.wuerfel(ENT.r.m); merkEntwurf(); A.$("#bb-regeln").innerHTML = regeln(); rechnen(); } else if (k === "figuren") { var f = A.$("#bb-figuren"); if (!f.innerHTML) f.innerHTML = NBKonto.figuren(ENT.f); f.hidden = !f.hidden; t.setAttribute("aria-expanded", !f.hidden); } else if (k === "los") los();
    else if (k === "raus") { if (!t.sicher) { t.sicher = 1; t.textContent = "Wirklich herausnehmen?"; setTimeout(function () { if (t.isConnected) { t.sicher = 0; t.textContent = "Aus dem Rennen nehmen"; } }, 4000); return; } var nr = +q[1]; BL = BL.filter(function (b) { return b.nr !== nr; }); merkeBots(); if (kann()) NBKonto.ruf("/konto", { tu: "botweg", nr: nr }).then(holeBots); schirm(); A.gehe("buero"); NBKonto.zettel("Er ist nicht mehr dabei."); }
    else if (k === "kopie") { var x = finde(blatt); if (x) { try { sessionStorage.setItem("nb_entwurf", JSON.stringify({ nr: freieNr(), n: "", f: 9, r: x.r })); } catch (e) { } A.gehe("buero/neu"); } } else if (k === "fort") { var y = finde(blatt); if (y) NBKonto.ruf("/konto", { tu: "botweg", nr: y.nr, i: y.i }).then(function () { ALLE = ALLE.filter(function (z) { return z !== y; }); A.gehe("buero"); }); }
  }
  function schieb(ev) {
    var t = ev.target, k = t.getAttribute && t.getAttribute("data-bb"); if (t.id === "bb-name" && ENT) { ENT.n = t.value; merkEntwurf(); return; } if (!k || !ENT) return; ENT.r[k] = +t.value; if (ENT.r.a === "tief" && !ENT.r.tp && !ENT.r.h && (k === "tp" || k === "h")) { /* dann verkauft er am Durchschnitt, das sagt der Satz */ } var s = txt(k, ENT.r); t.style.setProperty("--p", ((t.value - t.min) / (t.max - t.min)).toFixed(4)); t.setAttribute("aria-valuetext", s); A.$('[data-out="' + k + '"]').textContent = s; ["kauf", "verkauf"].forEach(function (n) { A.$('[data-satz="' + n + '"]').innerHTML = NBBot[n](ENT.r); }); merkEntwurf(); rechnen();
  }

  // ================================================================ Anschluss an app.js
  function start3d() { var i = NBKonto.ich(); da3d = Buero.start({ wahl: W.v, figur: i ? i.f : 0 }); schirm(); }
  function tipp(x, y) { var w = Buero.bei(x, y); if (!w) return false; if (w === "auto") { location.href = "spiel.html"; return true; } if (w === "schirm") { A.gehe(BL[0] ? "buero/bot/" + BL[0].nr : "buero/neu"); return true; } if (w === "ich") { Buero.winke(); return true; } if (Buero.WAHL[w]) { reiter = w; if (blatt === "") { malWahl(); blick(reiter, true); var e = A.$("#bu-einrichten"); if (e && !A.breit()) e.scrollIntoView({ block: "nearest", behavior: "smooth" }); } else A.gehe("buero"); return true; } return false; }
  return {
    init: function (o) { A = o; vorlade(); farbe(); document.addEventListener("click", klick); document.addEventListener("input", schieb); addEventListener("nbkonto", function () { var i = NBKonto.ich(); if (Buero.da()) Buero.figur(i ? i.f : 0); if (wer() !== ich) { ALLE = []; vorlade(); farbe(); if (Buero.da()) Buero.setz(W.v); schirm(); abgleich(); } if (blatt !== null && !ENT) neu(); }); abgleich(); },
    male: male, zu: function () { blatt = null; ENT = null; blick(null); A.$("#tafel").classList.remove("zimmer"); }, start3d: start3d, tipp: tipp, unter: function (x, y) { return Buero.da() && Buero.bei(x, y); }, titel: function () { return A.$("#titel") ? A.$("#titel").textContent : name(); },
    gueltig: function (h) { return /^(neu|aendern\/[1-3]|bot\/[1-3]|von\/[\w-]{6,20}\/[1-3])$/.test(h); },
    auskunft: function (s, schl) {                                                        // Antwort fuer "KI fragen": wie der eigene Bot steht. s = Frage in Kleinbuchstaben, schl macht dasselbe mit einem Namen
      var l = BL.filter(function (b) { var n = schl(b.n); return n.trim().length > 2 && s.indexOf(n) >= 0; }), mein = / (mein|meine|meinen|meinem|meiner|eigener|eigenen) (?:\w+ )?(bot|bots) /.test(s); if (!l.length && !(mein && / (steht|stehen|laeuft|laufen|geht|macht|machen|gut|schlecht|verdient|verdienen|verloren|gerade|wartet|platz|stand|gekauft|verkauft) /.test(s))) return ""; if (!BL.length) return "Du hast noch keinen eigenen Bot. Im 8. Stock baust du einen: Regeln einstellen, ansehen, was mit echten Kursen herausgekommen wäre, und losschicken."; if (!l.length) l = BL;
      return l.map(function (b) { var x = b.s; return "Dein Bot " + b.n + " handelt " + NBBot.MUENZE[b.r.m] + (x ? " und steht bei " + A.usd(x.eq, 2) + " (" + A.pz(x.pc, 1) + "). " + (x.d > 0 ? "Gerade hat er gekauft." : x.d < 0 ? "Gerade setzt er auf fallende Kurse." : "Gerade wartet er auf sein Signal.") : ".") + " Gestartet ist er am " + A.datum(b.t / 1000) + " mit 1.000 $ Spielgeld. " + NBBot.worte(b.r)[0]; }).join("\n");
    },
    hatBot: function () { return !!BL[0]; }, zumBot: function () { return "#buero/" + (BL[0] ? "bot/" + BL[0].nr : "neu"); },
    schild: function () { var b = BL[0]; return b && b.s ? b.n + " " + A.pz(b.s.pc) : ""; }, satz: function () { var b = BL[0]; return b ? A.esc(b.n) + (b.s ? " steht bei " + A.usd(b.s.eq) + ", " + A.pz(b.s.pc) + "." : " ist im Rennen.") : "Richte es ein und bau deinen eigenen Bot."; },
    rede: function () { var b = BL[0]; return b && b.s ? "Mein Bot " + b.n + " steht bei " + A.pz(b.s.pc) + "." : "Hier kannst du deinen eigenen Bot bauen."; }, frisch: function () { if (blatt !== null && !ENT && !A.$("#inhalt").contains(document.activeElement)) { if (blatt === "") nachStart(); else { var x = finde(blatt); if (x) nachDetail(x, blatt.indexOf("bot") === 0); } } schirm(); }
  };
})();
