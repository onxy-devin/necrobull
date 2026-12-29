/* NecroBull: Bedienung und Texte. Alle Zahlen kommen fertig gerechnet aus Python (var D), hier wird nur angezeigt.
   Zwischen zwei Rechenlaeufen kommt der Kurs live von OKX (oeffentlich, ohne Schluessel). */
(function () {
  "use strict";
  var doc = document.documentElement, $ = function (s, r) { return (r || document).querySelector(s); }, alle = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var ruhig = window.matchMedia && matchMedia("(prefers-reduced-motion:reduce)").matches, breit = function () { return innerWidth >= 1000; };

  // ================================================================ Stockwerke, von unten nach oben
  var ETAGEN = [
    { id: "archiv", nr: "K", name: "Archiv", farbe: "#8d939f", dunkel: 1 }, { id: "trades", nr: "1", name: "Papertrades", farbe: "#4a6d9e" }, { id: "bots", nr: "2", name: "Bots & Konten", farbe: "#c4a562", dunkel: 1 },
    { id: "risiko", nr: "3", name: "Risiko", farbe: "#9c4650" }, { id: "chart", nr: "4", name: "Chart & Marken", farbe: "#75689c" }, { id: "news", nr: "5", name: "Nachrichten", farbe: "#b9805a", dunkel: 1 },
    { id: "termine", nr: "6", name: "Termine", farbe: "#a3708a" }, { id: "welt", nr: "7", name: "Weltlage", farbe: "#4c8f88" }, { id: "buero", nr: "8", name: "Dein Büro", farbe: "#4f74a8" }], ET = {};
  function hex(c) { var n = parseInt(c.slice(1), 16); return [n >> 16, n >> 8 & 255, n & 255]; }
  function mix(a, b, t) { a = hex(a); b = hex(b); return "#" + a.map(function (x, i) { return ("0" + Math.round(x + (b[i] - x) * t).toString(16)).slice(-2); }).join(""); }
  function stil(e) { e.fd = e.dunkel ? e.farbe : mix(e.farbe, "#000000", .2); e.tinte = e.dunkel ? "#0c1022" : "#ffffff"; e.hell = mix(e.farbe, "#ffffff", .42); e.css = "--f:" + e.farbe + ";--fd:" + e.fd + ";--tinte:" + e.tinte + ";--hell:" + e.hell + ";--grund:" + mix("#0c1330", e.farbe, .07); }
  ETAGEN.forEach(function (e) { ET[e.id] = e; stil(e); });
  var INFO = { id: "info", nr: "", name: "Über die Seite", css: "--f:#25c9d3;--fd:#14606f;--tinte:#ffffff;--hell:#8eeaf0;--grund:#0b1733" };

  // ================================================================ Bitcoin, Ethereum oder Solana: D ist immer das Datenpaket der gewaehlten Muenze, BTC das von Bitcoin
  var MUENZEN = { btc: { k: "BTC", n: "Bitcoin" }, eth: { k: "ETH", n: "Ethereum" }, sol: { k: "SOL", n: "Solana" } }, MU = "btc", BTC = D, UE = null, laedt = null, fehlt = null, wahlNr = 0;
  function MK() { return MUENZEN[MU].k; }
  function MN() { return MUENZEN[MU].n; }
  function hatTest() { return D.bots.some(function (b) { return b.lz; }); }

  // ================================================================ Zahlen und Zeiten
  var NB = "\u00a0", MINUS = "\u2212", ZONE = "Europe/Berlin";
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function zahl(v, n) { return Math.abs(v).toLocaleString("de-DE", { minimumFractionDigits: n || 0, maximumFractionDigits: n || 0 }); }
  function null_(v, n) { return Number(Math.abs(v).toFixed(n || 0)) === 0; }
  function usd(v, n) { return (v < 0 && !null_(v, n) ? MINUS : "") + zahl(v, n) + NB + "$"; }
  function vz(v, n) { return (null_(v, n) ? "" : v > 0 ? "+" : MINUS) + zahl(v, n); }
  function nk() { return D.px < 1 ? 4 : D.px < 1000 ? 2 : 0; }                       // Stellen hinter dem Komma bei Kursen
  function pr(v) { return usd(v, nk()); }                                           // ein Kurs
  function plus(v, n) { return vz(v, n) + NB + "$"; }
  function pz(v, n) { return vz(v, n === undefined ? 1 : n) + NB + "%"; }
  function pct(v, n) { return zahl(v, n === undefined ? 1 : n) + NB + "%"; }
  function farbig(v, n) { return null_(v, n === undefined ? 2 : n) ? "" : v > 0 ? "gut" : "schlecht"; }
  var FMT = {}; function dat(t, o) { var k = JSON.stringify(o); o.timeZone = ZONE; return (FMT[k] || (FMT[k] = new Intl.DateTimeFormat("de-DE", o))).format(new Date(t * 1000)); }
  function jetzt() { return Date.now() / 1000; }
  function uhr(t) { return dat(t, { hour: "2-digit", minute: "2-digit" }) + " Uhr"; }
  function tagNr(t) { var p = dat(t, { year: "numeric", month: "2-digit", day: "2-digit" }).split("."); return Math.round(Date.UTC(+p[2], +p[1] - 1, +p[0]) / 864e5); }
  function datum(t) { return dat(t, { day: "numeric", month: "short" }).replace(/\.?$/, ".").replace("Mai.", "Mai").replace(/(Juni|Juli|März)\./, "$1").replace(" ", NB); }
  function tag(t) { var d = tagNr(t) - tagNr(jetzt()); return d === 0 ? "heute" : d === -1 ? "gestern" : d === 1 ? "morgen" : datum(t); }
  function gross(s) { return s.charAt(0).toUpperCase() + s.slice(1); }
  function mz(n, eins, viele) { return n + " " + (n === 1 ? eins : viele); }
  function seit(t) { var s = Math.max(0, jetzt() - t); return s < 90 ? "gerade eben" : s < 5400 ? "vor " + Math.round(s / 60) + " Min." : s < 129600 ? "vor " + Math.round(s / 3600) + " Std." : "vor " + mz(Math.round(s / 86400), "Tag", "Tagen"); }
  function bis(t) { var s = t - jetzt(); if (s <= 0) return "jetzt"; if (s < 5400) return Math.max(1, Math.round(s / 60)) + " Min."; var d = tagNr(t) - tagNr(jetzt()); return d <= 1 && s < 129600 ? Math.round(s / 3600) + " Std." : mz(d, "Tag", "Tagen"); }

  // ================================================================ Abgeleitete Werte (immer mit dem neuesten Kurs)
  var LIVE = { px: null, t: 0, an: false, o24: null, h24: null, l24: null };
  function px() { return LIVE.px && jetzt() - LIVE.t < 120 && LIVE.t > D.kurs_ts ? LIVE.px : D.px; }
  function chg() { return LIVE.o24 && px() === LIVE.px ? 100 * (LIVE.px / LIVE.o24 - 1) : D.chg; }
  function bot(id) { return D.bots.filter(function (b) { return b.id === id; })[0]; }
  function mehrwert(b) { var P = px(); return b.off.reduce(function (s, o) { return s + o.d * (P - D.px) * o.m; }, 0); }
  function konto(b) { return b.eq + mehrwert(b); }
  function gesamt() { var s = D.bots.reduce(function (a, b) { return a + konto(b); }, 0), st = D.regel.start * D.bots.length; return { v: s, st: st, p: s - st, pc: 100 * (s / st - 1) }; }
  function halten() { return D.hold ? 100 * (D.hold * px() / D.px / D.regel.start - 1) : null; }
  function aktiv(b) { return b.nt > 0 || b.off.length > 0; }                         // hat schon gehandelt
  function istStufen(b) { return b.id === "futgrid" || b.id === "spotgrid"; }
  function offene() {                                                               // offene Trades, Stufen eines Grids zusammengefasst
    var P = px(), out = [];
    D.bots.forEach(function (b) {
      if (!b.off.length) return; var o = b.off, g = { bot: b, d: o[0].d, n: o.length, x: o[0].x, t: Math.min.apply(null, o.map(function (q) { return q.t; })), s: o[0].s, m: 0, e: 0, w: 0, p: 0 }, z = o.map(function (q) { return q.z; }).filter(Boolean);
      o.forEach(function (q) { g.m += q.m; g.e += q.e * q.m; g.p += q.p; }); g.e /= g.m; g.w = g.m * P; g.p += g.d * (P - D.px) * g.m;
      g.z = z.length ? o.reduce(function (a, q) { return a + q.z * q.m; }, 0) / g.m : null; g.zz = z.length > 1 ? z.sort(function (a, b) { return (a - b) * g.d; }) : null; g.bew = g.d ? 100 * (P / g.e - 1) * g.d : 0;
      var bei = function (k) { return o.reduce(function (a, q) { return a + q.p + q.d * (k - D.px) * q.m; }, 0); }; g.ps = g.s && g.d ? bei(g.s) : null; g.pz = g.z && g.d ? bei(g.z) : null;
      g.risiko = g.ps === null ? 0 : Math.min(0, g.ps - g.p); g.ab = g.s ? 100 * Math.abs(g.s / P - 1) : null; out.push(g);
    }); return out.sort(function (a, b) { return b.p - a.p; });
  }
  function geschlossen() { var out = []; D.bots.forEach(function (b) { b.tr.forEach(function (t) { out.push({ bot: b, t: t[0], d: t[1], e: t[2], a: t[3], ta: t[4], w: t[5], p: t[6], g: t[7], s: t[8], z: t[9], r: t[10] }); }); }); return out.sort(function (a, b) { return b.ta - a.ta; }); }
  function naechste() { var P = px(), out = []; D.bots.forEach(function (b) { b.nx.forEach(function (n) { out.push({ bot: b, d: n[0], k: n[1], art: n[2], ab: 100 * (n[1] / P - 1) }); }); }); return out.sort(function (a, b) { return Math.abs(a.ab) - Math.abs(b.ab); }); }
  function schock(p, offen) {                                                       // Ergebnis, wenn der Kurs sofort um p Prozent springt
    var Z = px() * (1 + p / 100); return (offen || offene()).reduce(function (s, g) {
      if (!g.d) return s; return s + g.bot.off.reduce(function (a, q) { var k = Z; if (q.s && (Z - q.s) * q.d <= 0) k = q.s; else if (q.z && (Z - q.z) * q.d >= 0) k = q.z; return a + q.d * (k - px()) * q.m; }, 0);
    }, 0);
  }
  function stimmen() { var l = (D.welt && D.welt.lage) || [], a = l.filter(function (x) { return x.r > 0; }), b = l.filter(function (x) { return x.r < 0; }), g = l.reduce(function (s, x) { return s + x.r * (x.id === "t200" || x.id === "t50" ? 2 : 1); }, 0); return { fuer: a, gegen: b, neutral: l.filter(function (x) { return !x.r; }), alle: l, ampel: g >= 2 ? 1 : g <= -2 ? -1 : 0 }; }
  function news() { return (D.welt && D.welt.news) || []; }
  function termine() { return ((D.welt && D.welt.termine) || []).filter(function (x) { return x.t > jetzt() - 3600; }); }
  function grosse() { return termine().filter(function (x) { return x.w; }); }
  function neu24() { return news().filter(function (n) { return jetzt() - n.t < 86400; }); }
  function sperre() { var n = jetzt(); return grosse().filter(function (x) { return n > x.t - D.regel.vor * 60 && n < x.t + D.regel.nach * 60; })[0]; }

  // ================================================================ Kleine Bausteine
  var AUF = '<svg class="pf" viewBox="0 0 12 12" aria-hidden="true"><path d="M6 1.4 11.4 10.6H.6z"/></svg>', AB = '<svg class="pf" viewBox="0 0 12 12" aria-hidden="true"><path d="M6 10.6.6 1.4h10.8z"/></svg>', KREUZ = '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M3 3 17 17M17 3 3 17"/></svg>';
  function pfeil(v) { return v > 0 ? AUF : v < 0 ? AB : ""; }
  function richtung(d) { return d > 0 ? '<span class="ri long">' + AUF + "Long</span>" : d < 0 ? '<span class="ri short">' + AB + "Short</span>" : '<span class="ri neutral">Beides</span>'; }
  function wahl(name, liste, wert) { return '<div class="wahl" role="group">' + liste.map(function (q) { return '<button type="button" data-setz="' + name + ":" + q[0] + '" aria-pressed="' + (String(wert) === String(q[0])) + '">' + q[1] + "</button>"; }).join("") + "</div>"; }
  function von(b) { return b.g === "okx" ? "OKX-Bot" : b.g === "kontrolle" ? "Kontrollgruppe" : "nach " + esc(b.von); }
  function funke(w, h, vals, farbe) {
    var mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals), sp = mx - mn || 1, d = vals.map(function (v, i) { return (i ? "L" : "M") + (1 + i / (vals.length - 1) * (w - 2)).toFixed(1) + " " + (3 + (mx - v) / sp * (h - 6)).toFixed(1); }).join("");
    return '<svg class="funke" viewBox="0 0 ' + w + " " + h + '" aria-hidden="true"><path d="' + d + '" fill="none" stroke="' + farbe + '" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/></svg>';
  }
  function satzNaechster(n) {
    var ueber = n.k > px(), wie = n.art === "sofort" ? ", sobald " + MK() + (ueber ? " über " : " unter ") + pr(n.k) + (ueber ? " steigt" : " fällt") : " bei einem " + (n.art === "Tagesschluss" ? "Tagesschluss" : "4-Stunden-Schluss") + (ueber ? " über " : " unter ") + pr(n.k);
    return (n.bot.off.length ? (n.d > 0 ? "kauft nach" : "legt Short nach") : n.d > 0 ? "geht Long" : "geht Short") + wie;
  }
  var GRUND = { "Stop": "Stop erreicht", "Ziel": "Ziel erreicht", "Gewinn gesichert": "Gewinn mit nachgezogenem Stop gesichert", "Grid-Gewinn": "Stufe mit Gewinn verkauft", "alle Modelle raus": "alle Modelle ausgestiegen", "zurück an der Mittellinie": "Kurs zurück an der Mittellinie", "Trend gebrochen": "Trend gebrochen, alles geschlossen" };

  // Pokal des Monats: Wer legt in einem Kalendermonat am meisten zu? Der Muenzwurf macht nicht mit, wer nicht gehandelt hat auch nicht. Neuester Monat zuerst
  var MONAT = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];
  function pokale() {
    var M = {}, lauf = 0; D.bots.forEach(function (b) { (b.mo || []).forEach(function (q) { lauf = Math.max(lauf, q[0]); }); }); if (!lauf) return [];
    D.bots.forEach(function (b) { if (b.g === "kontrolle") return; (b.mo || []).forEach(function (q) { var e = q[0] === lauf ? konto(b) : q[2]; if (q[1] && (q[3] || Math.abs(e - q[1]) > .004)) (M[q[0]] = M[q[0]] || []).push({ b: b, n: b.n.replace(/ \(.*/, ""), w: 100 * (e / q[1] - 1) }); }); });
    return Object.keys(M).map(Number).sort(function (a, b) { return b - a; }).map(function (k) { return { k: k, name: MONAT[k % 100 - 1], jahr: Math.floor(k / 100), offen: k === lauf, l: M[k].sort(function (a, b) { return b.w - a.w; }) }; });
  }
  function siege(id) { return pokale().filter(function (m) { return !m.offen && m.l[0].b.id === id; }); }
  function monatRest(k) { var t = dat(jetzt(), { year: "numeric", month: "numeric", day: "numeric" }).split("."), j = Math.floor(k / 100), m = k % 100; if (+t[2] * 100 + +t[1] !== k) return 0; return new Date(j, m, 0).getDate() - +t[0]; }
  var CUP = '<svg viewBox="0 0 64 72" aria-hidden="true"><path class="h" d="M15 14H6c0 13 4 20 13 22M49 14h9c0 13-4 20-13 22"/><path class="k" d="M14 8h36v14c0 13-7 21-18 21S14 35 14 22z"/><path class="g" d="M20 13h5v11c0 6 2 10 5 13-6-2-10-8-10-15z"/><path class="f" d="M28 42h8l2 12H26z"/><path class="s" d="M19 54h26v10H19z"/></svg>';
  function pokalHtml() {
    var L = pokale(), a = L[0]; if (!a) return ""; var rest = a.offen ? monatRest(a.k) : 0, fertig = L.filter(function (m) { return !m.offen; });
    return '<section id="pokale"><h3>Pokal des Monats</h3><p class="leise">Wer in einem Monat am meisten zulegt, bekommt den Pokal. Der Münzwurf macht nicht mit.</p><ul class="vitrine">' + L.map(function (m) {
      var x = m.l[0]; return '<li class="' + (m.offen ? "offen" : "gold") + '">' + CUP + "<p><b>" + m.name + (m.jahr !== a.jahr || m === a ? " " + m.jahr : "") + "</b>" + (m.offen ? "<span>" + (rest > 1 ? "Noch " + rest + " Tage" : rest === 1 ? "Noch 1 Tag" : "Der letzte Tag") + ", vorn liegt</span>" : "") + '<a href="#bots/' + x.b.id + '">' + esc(x.n) + '</a><span class="' + farbig(x.w, 1) + '">' + pz(x.w) + "</span></p></li>";
    }).join("") + "</ul>" + (a.l.length > 1 ? "<p class='klein'>" + (a.offen ? "Dahinter: " : "Danach kamen: ") + a.l.slice(1, 3).map(function (x) { return esc(x.n) + " mit " + pz(x.w); }).join(" und ") + "." + (fertig.length ? "" : " Den ersten Pokal gibt es am Ersten des nächsten Monats.") + "</p>" : "") + "</section>";
  }

  // ================================================================ Schilder im Haus und Saetze fuer den Wegweiser
  function schilder() {
    var o = offene(), t = grosse()[0], g = gesamt(), s = stimmen(), r = o.reduce(function (a, x) { return a + x.risiko; }, 0), n = neu24().length;
    return { buero: NBBuero.schild(), archiv: D.archiv.length + " alte Regeln", trades: o.length + " offen", bots: usd(g.v), risiko: "höchstens " + usd(r), chart: pr(px()), news: n ? n + " in 24 Stunden" : "nichts Neues", termine: t ? ({ jobs: "US-Jobs", cpi: "Inflation", fomc: "Fed-Zins" }[t.a] || "Termin") + " " + (sperre() ? "jetzt" : "in " + bis(t.t)) : "nichts Großes", welt: s.alle.length ? s.fuer.length + " dafür, " + s.gegen.length + " dagegen" : "keine Daten" };
  }
  function saetze() {
    var o = offene(), g = gesamt(), t = grosse()[0], s = stimmen(), nx = naechste()[0], n = news(), wn = n.filter(function (x) { return x.w; })[0] || n[0], l = o.filter(function (x) { return x.d > 0; }).length, k = o.filter(function (x) { return x.d < 0; }).length, echte = D.bots.filter(function (b) { return b.g !== "kontrolle" && aktiv(b); }).sort(function (a, b) { return konto(b) - konto(a); }), as = D.archiv.reduce(function (a, x) { return a + x[1]; }, 0), geh = o.reduce(function (a, x) { return a + (x.d ? x.w : 0); }, 0);
    var kurz = function (x) { return x.n.replace(/ \(.*\)/, ""); };
    return {
      buero: NBBuero.satz(),
      trades: l + " Long, " + k + " Short. Zusammen gerade " + plus(o.reduce(function (a, x) { return a + x.p; }, 0), 2) + ".",
      bots: (echte.length ? "Vorn: " + esc(echte[0].n) + " mit " + pz(100 * (konto(echte[0]) / 1000 - 1)) : "Noch hat kein Bot gehandelt") + ". " + MK() + " halten: " + (halten() === null ? "" : pz(halten())) + ".",
      risiko: "In offenen Trades stecken " + usd(geh) + " von " + usd(g.v) + ".",
      chart: nx ? "Nächster Auslöser bei " + pr(nx.k) + ", " + pct(Math.abs(nx.ab)) + " entfernt." : "Kurs, Trendlinien und wichtige Marken.",
      news: wn ? esc(wn.ti) : "Gerade keine wichtigen Meldungen.",
      termine: t ? esc(t.ti) + ": " + tag(t.t) + " um " + uhr(t.t) + "." : "In den nächsten Wochen steht nichts Großes an.",
      welt: s.alle.length ? (s.gegen.length ? "Dagegen: " + s.gegen.slice(0, 2).map(kurz).join(", ") + ". " : "") + (s.fuer.length ? "Dafür: " + s.fuer.slice(0, 2).map(kurz).join(", ") + "." : "") : "Gerade keine Daten.",
      archiv: "Die alten 15-Minuten-Regeln: " + usd(as) + " von " + usd(D.archiv.length * 1000) + "."
    };
  }

  // ================================================================ Umschalter Bitcoin, Ethereum, Solana
  function muenzHtml() {
    if (!UE) return ""; return Object.keys(MUENZEN).filter(function (m) { return m === "btc" || m === MU || UE[m]; }).map(function (m) { var c = m === MU ? chg() : (UE[m] || {}).chg; return '<button type="button" data-muenze="' + m + '" aria-pressed="' + (m === MU) + '"' + (m === laedt ? ' aria-busy="true"' : "") + "><b>" + MUENZEN[m].n + "</b>" + (c === null || c === undefined ? "" : '<span class="' + farbig(c, 1) + '">' + pz(c) + "</span>") + "</button>"; }).join("") + (fehlt ? '<p role="status">' + MUENZEN[fehlt].n + " lädt gerade nicht. Versuch es gleich noch einmal.</p>" : "");
  }
  function muenzFeld() { return '<div class="muenzen" role="group" aria-label="Münze wählen"' + (UE ? "" : " hidden") + ">" + muenzHtml() + "</div>"; }
  function maleMuenzen() {                                                             // die Knoepfe bleiben stehen, nur ihr Text wechselt: So geht kein Tipp verloren, wenn gerade ein neuer Kurs kommt
    var neu = document.createElement("div"); neu.innerHTML = muenzHtml(); document.body.classList.toggle("mehrere", !!UE);
    alle(".muenzen").forEach(function (el) {
      el.hidden = !UE; var a = alle("button", el), b = alle("button", neu); if (a.length !== b.length || !a.length || $("p", el) || $("p", neu) || a.some(function (x, i) { return x.getAttribute("data-muenze") !== b[i].getAttribute("data-muenze") || x.children.length !== b[i].children.length; })) { if (el.innerHTML !== neu.innerHTML) el.innerHTML = neu.innerHTML; return; }
      a.forEach(function (x, i) { var y = b[i], u = x.children[1], v = y.children[1]; x.setAttribute("aria-pressed", y.getAttribute("aria-pressed")); if (y.hasAttribute("aria-busy")) x.setAttribute("aria-busy", "true"); else x.removeAttribute("aria-busy"); if (u && (u.textContent !== v.textContent || u.className !== v.className)) { u.textContent = v.textContent; u.className = v.className; } });
    });
  }

  // ================================================================ Startansicht
  function maleStart() {
    var g = gesamt(), h = halten(), c = chg();
    var ein = $("#preis"), mf = $(".muenzen", ein); if (!mf) { ein.innerHTML = muenzFeld(); mf = ein.firstChild; } maleMuenzen();
    var ph = '<div><p class="was">' + (UE ? "" : MN()) + '</p><p class="kurs">' + pr(px()) + "</p>" + (c === null || c === undefined ? "" : '<p class="aend ' + farbig(c, 1) + '">' + pfeil(c) + pct(Math.abs(c)) + '<span class="lang"> in 24 Stunden</span><span class="kurz"> in 24 Std.</span></p>') + "</div><dl>" +
      '<a href="#bots"><dt>Alle ' + D.bots.length + " Bots</dt><dd>" + usd(g.v) + '</dd><dd class="' + farbig(g.pc, 1) + '">' + pz(g.pc) + "</dd></a>" + (h === null ? "" : '<a href="#bots"><dt>' + MK() + ' halten</dt><dd>' + usd(g.st * (1 + h / 100)) + '</dd><dd class="' + farbig(h, 1) + '">' + pz(h) + "</dd></a>") + '</dl><p class="klein">Seit ' + datum(D.reset) + " mit 1.000" + NB + "$ Spielgeld je Bot.</p>"; if (ein.stand !== ph) { ein.stand = ph; while (mf.nextSibling) ein.removeChild(mf.nextSibling); mf.insertAdjacentHTML("afterend", ph); }
    var W = wichtig(), wl = $("#wichtig"), wh = "<h2>Jetzt wichtig</h2><ul>" + W.map(function (w) { var e = ET[w.e]; return '<li><a href="#' + w.zu + '"><i class="stock" style="font-style:normal;' + e.css + '">' + e.nr + "</i><span><b>" + w.a + "</b>" + w.b + "</span></a></li>"; }).join("") + '</ul><p class="klein" style="margin-top:14px">Papierkonten, kein echtes Geld. Keine Anlageberatung.<a class="unten" href="#bots/rennen">Bot-Rennen ansehen</a><a class="unten" href="#info">Über die Seite</a></p>'; if (wl.stand !== wh) { wl.stand = wh; wl.innerHTML = wh; } passe();
  }
  function passe() { if (!breit()) return; var L = $("#links"), li = alle("#wichtig li"), platz = innerHeight - 88, i = li.length; li.forEach(function (x) { x.hidden = false; }); while (i > 1 && L.scrollHeight > platz) li[--i].hidden = true; }
  function wichtig() {
    var out = [], o = offene(), P = px(), sp = sperre(), t = grosse()[0], n = jetzt();
    if (sp) out.push({ r: 100, e: "termine", zu: "termine", a: "Bots pausieren gerade", b: esc(sp.ti) + ". Neue Trades erst wieder ab " + uhr(sp.t + D.regel.nach * 60) + "." });
    else if (t) { var s = t.t - n; out.push({ r: s < 172800 ? 90 : 34, e: "termine", zu: "termine", a: esc(t.ti) + (s < 172800 ? ": " + tag(t.t) + ", " + uhr(t.t) : " in " + bis(t.t)), b: s < 172800 ? "Von " + uhr(t.t - D.regel.vor * 60) + " bis " + uhr(t.t + D.regel.nach * 60) + " machen die Bots keine neuen Trades." : gross(datum(t.t)) + " um " + uhr(t.t) + ". Davor und danach pausieren die Bots." }); }
    var st = o.filter(function (g) { return g.s && g.d; }).sort(function (a, b) { return a.ab - b.ab; })[0];
    if (st) out.push({ r: st.ab < 3 ? 85 : 44, e: "trades", zu: "trades", a: "Nächster Stop: " + esc(st.bot.n), b: (st.d > 0 ? "Long" : "Short") + " endet bei " + pr(st.s) + ", " + pct(st.ab) + " entfernt. Ergebnis dann " + plus(st.ps, 2) + "." });
    var nx = naechste()[0]; if (nx) out.push({ r: Math.abs(nx.ab) < 1.5 ? 80 : 46, e: "chart", zu: "chart", a: "Nächster Einstieg: " + esc(nx.bot.n), b: gross(satzNaechster(nx)) + " (" + pct(Math.abs(nx.ab)) + " entfernt)." });
    var w = news().filter(function (x) { return x.w && n - x.t < 43200; }).sort(function (a, b) { return Math.abs(b.s) - Math.abs(a.s) || b.t - a.t; })[0]; if (w) out.push({ r: 60, e: "news", zu: "news", a: esc(w.ti), b: esc(w.q) + ", " + seit(w.t) });
    var L = stimmen(), id = function (q) { return L.alle.filter(function (x) { return x.id === q; })[0]; }, f = id("fng"), v = id("vix"), fu = id("fund");
    if (fu && fu.r) out.push({ r: 70, e: "welt", zu: "welt", a: "Funding auffällig: " + esc(fu.v), b: esc(fu.s) }); else if (v && v.r < 0) out.push({ r: 66, e: "welt", zu: "welt", a: "Börse nervös: VIX bei " + esc(v.v), b: esc(v.s) }); else if (f && f.r) out.push({ r: 40, e: "welt", zu: "welt", a: (f.r > 0 ? "Extreme Angst" : "Extreme Gier") + ": " + esc(f.v), b: esc(f.s.replace(/^[^.]*\.\s*/, "")) });
    var gw = haus && !ruhig && NBLeben.gewinn(geschlossen(), n); if (gw) out.push({ r: 88, e: "trades", zu: "trades\" data-party=\"1", a: "Party im 1. Stock", b: esc(gw.bot.n) + " hat " + seit(gw.ta) + " " + usd(gw.p, 2) + " gewonnen. Antippen und mitfeiern." });
    var br = D.bots.filter(function (b) { return b.br < 1; }); if (br.length) out.push({ r: 50, e: "risiko", zu: "risiko", a: mz(br.length, "Bot bremst", "Bots bremsen") + " nach Verlusten", b: "Ihre Positionen sind kleiner, bis das Konto sich erholt." });
    return out.sort(function (a, b) { return b.r - a.r; }).slice(0, 4);
  }
  function maleWegweiser() {
    var S = saetze(); $("#wegweiser").innerHTML = "<ul>" + ETAGEN.slice().reverse().map(function (e) { return '<li data-e="' + e.id + '" style="' + e.css + '"><a href="#' + e.id + '"><span class="n">' + (e.nr === "K" ? "Keller" : e.nr + ". Stock") + ": " + esc(e.name) + '</span><span class="s">' + S[e.id] + "</span></a></li>"; }).join("") + "</ul>";
  }
  function maleStand() {
    var alt = jetzt() - D.ts > 1500, el = $("#stand"), an = LIVE.an && jetzt() - LIVE.t < 120, kn = innerWidth < 600; el.className = alt ? "alt" : an ? "" : "warten";
    var tx = "<i></i>" + (alt ? kn ? seit(D.ts) : (an ? "Kurs live, Bots zuletzt " : "Bots zuletzt ") + seit(D.ts) + " gerechnet" : an ? "Kurs live" + (kn ? "" : ", Bots " + seit(D.ts) + " gerechnet") : kn ? uhr(D.kurs_ts).replace(" Uhr", "") : "Stand " + uhr(D.kurs_ts)); if (el.innerHTML !== tx) el.innerHTML = tx;
  }

  // ================================================================ Zustand der Tafeln
  var Z = { e: null, b: null, konten: "start", chart: "20", news: "alle", zu: "alle", mehr: 12, archiv: 0 };

  // ================================================================ Stockwerk 1: Papertrades
  function spur(g) {
    var G = function (k) { return (k - g.e) * g.d; }, P = px(), li = Math.min(G(g.s), 0, G(P)), re = Math.max(g.z ? G(g.z) : 0, G(P) * 1.15, Math.abs(G(g.s)) * .9, 0), X = function (k) { return Math.max(0, Math.min(100, 100 * (G(k) - li) / (re - li))); }, e = X(g.e), p = X(P);
    return '<span class="spur" style="display:block" aria-hidden="true"><i class="bahn"></i><i class="lauf ' + (p >= e ? "gut" : "schlecht") + '" style="left:' + Math.min(e, p).toFixed(1) + "%;width:" + Math.abs(p - e).toFixed(1) + '%"></i><i class="m st" style="left:' + X(g.s).toFixed(1) + '%"></i><i class="m" style="left:' + e.toFixed(1) + '%"></i>' + (g.z ? '<i class="m zi" style="left:' + X(g.z).toFixed(1) + '%"></i>' : "") + '<b style="left:' + p.toFixed(1) + '%"></b></span>';
  }
  function trade(g, zu) {
    var b = g.bot, kopf = '<span class="oben">' + richtung(g.d) + '<span class="wer">' + esc(b.n) + '</span><span class="erg ' + farbig(g.p) + '">' + plus(g.p, 2) + "</span></span>";
    if (!g.d) return '<a class="trade" href="#' + zu + "/" + b.id + '">' + kopf + '<span class="kurse">Kauf und Short sind gleich groß (' + usd(g.w) + "), der Kurs ist egal. Verdient wird nur an der Funding-Zahlung. Offen seit " + datum(g.t) + "</span></a>";
    return '<a class="trade" href="#' + zu + "/" + b.id + '">' + kopf + '<span class="kurse">Von <b>' + pr(g.e) + "</b> auf <b>" + pr(px()) + "</b>, " + pz(g.bew) + " für diesen Trade. " + usd(g.w) + " im Einsatz" + (g.n > 1 ? " in " + g.n + " Stufen" : g.x > 1 ? ", " + g.x + (b.id === "neun" ? " Modelle dabei" : "-mal gekauft") : "") + ", offen seit " + datum(g.t) + "</span>" + spur(g) +
      '<span class="enden"><span>Stop <b>' + pr(g.s) + "</b><br>dann " + plus(g.ps, 2) + "</span><span>" + (g.z ? (g.zz ? "Ziele <b>" + zahl(g.zz[0], nk()) + "</b> bis <b>" + pr(g.zz[g.zz.length - 1]) + "</b><br>dann zusammen " : "Ziel <b>" + pr(g.z) + "</b><br>dann ") + plus(g.pz, 2) : "Kein festes Ziel<br>läuft, solange der Trend hält") + "</span></span></a>";
  }
  function zeileZu(t, zu, mitBot) {
    var w = t.d ? 100 * (t.a / t.e - 1) * t.d : null;
    return '<li><a class="zeile" href="#' + zu + "/" + t.bot.id + '">' + richtung(t.d) + '<span class="t"><b>' + (mitBot ? esc(t.bot.n) : "Von " + pr(t.e) + " auf " + pr(t.a)) + "</b><span>" + (mitBot && t.d ? "Von " + pr(t.e) + " auf " + pr(t.a) + ". " : "") + gross(esc(GRUND[t.g] || t.g)) + ", " + tag(t.ta) + '</span></span><span class="z ' + farbig(t.p) + '">' + plus(t.p, 2) + (w === null ? "" : "<span>" + pz(w) + "</span>") + "</span></a></li>";
  }
  function listeZu(T, zu, mitBot, max) {
    var h = "", live = null; T.slice(0, max).forEach(function (t) { if (t.ta < D.live && live === null) { live = 1; h += '<li class="trenner">' + (h ? "Bis hierher live. " : "") + "Trades vor dem " + datum(D.live) + " sind mit echten Kursen nachgerechnet.</li>"; } h += zeileZu(t, zu, mitBot); }); return '<ul class="liste">' + h + "</ul>";
  }
  var LEBT = {
    offen: function () { var o = offene(); return o.length ? '<ul class="liste">' + o.map(function (g) { return "<li>" + trade(g, "trades") + "</li>"; }).join("") + "</ul>" : "<p>Gerade ist kein Trade offen.</p>"; },
    naechste: function () { return '<ul class="liste">' + naechste().slice(0, 6).map(function (n) { return '<li><a class="zeile" href="#trades/' + n.bot.id + '">' + richtung(n.d) + '<span class="t"><b>' + esc(n.bot.n) + "</b><span>" + gross(satzNaechster(n)) + '.</span></span><span class="z">' + pct(Math.abs(n.ab)) + "<span>entfernt</span></span></a></li>"; }).join("") + "</ul>"; },
    botoffen: function () { var o = offene().filter(function (g) { return g.bot.id === Z.b; })[0]; return o ? '<ul class="liste"><li>' + trade(o, Z.e) + "</li></ul>" : ""; },
    rang: function () { return rangliste(); },
    satz: function () { var P = TAFEL[Z.e]; return P.satz(); },
    wenn: function () { return wennListe(); }, risikozahlen: function () { return risikoZahlen(); }, leiter: function () { return leiter(); }, spanne: function () { return spanne(); }
  };
  function lebt(n) { return '<div data-lebt="' + n + '">' + LEBT[n]() + "</div>"; }

  var TAFEL = {};
  TAFEL.trades = {
    satz: function () { var o = offene(), p = o.reduce(function (a, g) { return a + g.p; }, 0); return o.length ? mz(o.length, "Trade ist", "Trades sind") + " offen, zusammen " + plus(p, 2) + "." : "Gerade ist kein Trade offen."; },
    neben: "Jeder Agent in Blau ist ein Bot mit eigenem Konto. Tippe einen Trade an, um mehr über den Bot zu sehen.",
    inhalt: function () {
      var T = geschlossen(), nt = D.bots.reduce(function (a, b) { return a + b.nt; }, 0), nw = D.bots.reduce(function (a, b) { return a + b.w; }, 0), F = T.filter(function (t) { return Z.zu === "alle" || (Z.zu === "gewinn") === (t.p > 0); });
      return "<section><h3>Offene Trades</h3><div class='legende'><span><i class='st'></i>Stop</span><span><i></i>Einstieg</span><span><i class='jz'></i>jetzt</span><span><i class='zi'></i>Ziel</span></div>" + lebt("offen") + "</section>" +
        "<section><h3>Das passiert als Nächstes</h3><p class='leise'>Auf diese Kurse warten die Bots.</p>" + lebt("naechste") + "</section>" +
        "<section><h3>Abgeschlossen</h3><p class='leise'>" + (nt ? mz(nt, "Trade", "Trades") + ", davon " + nw + " mit Gewinn (" + pct(100 * nw / nt, 0) + ")." : "Noch keine.") + "</p>" + (haus && !ruhig && NBLeben.gewinn(T) ? "<button type='button' class='mehrzeigen' data-party='1' style='margin:12px 0 4px'>Letzten Gewinn feiern: " + esc(NBLeben.gewinn(T).bot.n) + ", " + plus(NBLeben.gewinn(T).p, 2) + "</button>" : "") + wahl("zu", [["alle", "Alle"], ["gewinn", "Gewinne"], ["verlust", "Verluste"]], Z.zu) + (F.length ? listeZu(F, "trades", true, Z.mehr) : "<p style='margin-top:14px'>Hier gibt es noch nichts.</p>") + (F.length > Z.mehr ? "<button type='button' class='mehrzeigen' data-setz='mehr:" + (Z.mehr + 30) + "'>Mehr zeigen</button>" : "") + "</section>" +
        "<p class='klein' style='margin-top:26px'>Long verdient, wenn " + MK() + " steigt. Short verdient, wenn " + MK() + " fällt. Alle Beträge sind nach Gebühren.</p>";
    }
  };

  // ================================================================ Stockwerk 2: Bots und Konten
  function rangliste() {
    var h = halten(), test = Z.konten === "test", R;
    if (!test) {
      R = D.bots.map(function (b) { return { b: b, w: 100 * (konto(b) / D.regel.start - 1), still: !aktiv(b) }; }); if (h !== null) R.push({ halten: 1, w: h }); R.sort(function (a, b) { return (a.still ? 1 : 0) - (b.still ? 1 : 0) || b.w - a.w; }); var pl = 0, erster = R.filter(function (r) { return r.still; })[0];
      return '<ul class="liste">' + R.map(function (r) {
        if (r.halten) return '<li class="rang ver"><span></span><span class="t"><b>Nur ' + MK() + ' halten</b><span>zum Vergleich, ohne Bot</span></span><span></span><span class="z">' + usd(1000 * (1 + r.w / 100)) + '<span class="' + farbig(r.w, 1) + '">' + pz(r.w) + "</span></span></li>";
        var b = r.b, o = b.off.length, zst = o ? (b.off[0].d > 0 ? "Long offen" : b.off[0].d < 0 ? "Short offen" : "Arbitrage läuft") : b.nt ? "wartet" : "noch kein Trade", ko = b.g === "kontrolle"; if (!ko && !r.still) pl++;
        return (r === erster ? '<li class="trenner">Diese Bots haben noch nicht gehandelt:</li>' : "") + '<li' + (ko ? ' class="ver"' : "") + '><a class="rang" href="#bots/' + b.id + '"><span class="pl">' + (ko || r.still ? "" : pl) + '</span><span class="t"><b>' + esc(b.n) + "</b><span>" + von(b) + ", " + zst + "</span></span>" + funke(84, 30, b.k.map(function (x) { return x[1]; }).concat([konto(b)]), r.w > 0.004 ? "#43e08b" : r.w < -0.004 ? "#ff7a7c" : "#8d99c4") + '<span class="z">' + usd(konto(b)) + '<span class="' + farbig(r.w, 1) + '">' + pz(r.w) + "</span></span></a></li>";
      }).join("") + "</ul>";
    }
    R = D.bots.filter(function (b) { return b.lz; }).map(function (b) { return { b: b, w: b.lz.pa, dd: b.lz.dd, wr: b.lz.wr, k: b.lz.k }; }); if (D.hodl) R.push({ halten: 1, w: D.hodl.pa, dd: D.hodl.dd, k: D.hodl.k }); R.sort(function (a, b) { return b.w - a.w; }); pl = 0;
    return '<ul class="liste">' + R.map(function (r) {
      var log = r.k.map(function (v) { return Math.log(Math.max(1, v)); }), za = '<span class="z">' + pz(r.w) + " im Jahr<span class='leise'>Rückgang " + pct(r.dd, 0) + "</span></span>";
      if (r.halten) return '<li class="rang ver"><span></span><span class="t"><b>Nur ' + MK() + ' halten</b><span>zum Vergleich, ohne Bot</span></span>' + funke(84, 30, log, "#c4cff5") + za + "</li>"; var ko = r.b.g === "kontrolle"; if (!ko) pl++;
      return '<li' + (ko ? ' class="ver"' : "") + '><a class="rang" href="#bots/' + r.b.id + '"><span class="pl">' + (ko ? "" : pl) + '</span><span class="t"><b>' + esc(r.b.n) + "</b><span>" + von(r.b) + ", " + pct(r.wr, 0) + NB + "Treffer</span></span>" + funke(84, 30, log, "#ffc531") + za + "</a></li>";
    }).join("") + "</ul>";
  }
  function halteReihe(ab) { var k0 = null, out = []; D.k1.concat([[D.kurs_ts - 86400, 0, 0, 0, px()]]).forEach(function (x) { var t = x[0] + 86400; if (t >= ab) { out.push([t, x[4]]); } }); D.k4.forEach(function (x) { if (x[0] + 14400 >= ab) out.push([x[0] + 14400, x[4]]); }); out.sort(function (a, b) { return a[0] - b[0]; }); var st = D.hold ? D.px * D.regel.start / D.hold : out.length && out[0][1]; return out.map(function (x) { return [x[0], x[1] / st]; }); }
  function bei(reihe, t) { var v = 1; for (var i = 0; i < reihe.length && reihe[i][0] <= t; i++) v = reihe[i][1]; return v; }
  function gesamtKurve() { var K = D.bots[0].k, H = halteReihe(D.reset), n = D.bots.length, P = K.map(function (x, i) { return [x[0], D.bots.reduce(function (s, b) { return s + (b.k[Math.min(i, b.k.length - 1)] || [0, 1000])[1]; }, 0)]; }); P.push([Math.max(D.kurs_ts, P[P.length - 1][0] + 60), gesamt().v]); return [{ n: "Alle Bots", f: "#ffc531", p: P }, { n: "Nur " + MK() + " halten", f: "#a9b6e4", p: P.map(function (x) { return [x[0], n * 1000 * bei(H, x[0])]; }) }]; }

  TAFEL.bots = {
    satz: function () { var g = gesamt(); return usd(g.v) + " auf " + D.bots.length + " Konten, " + pz(g.pc) + " seit " + datum(D.reset); },
    neben: function () { var h = halten(); return "Jeder Bot hat mit 1.000" + NB + "$ Spielgeld angefangen." + (h === null ? "" : " Wer einfach " + MK() + " gehalten hat, liegt bei " + pz(h) + "."); },
    inhalt: function () {
      if (Z.konten === "test") return "<section>" + wahl("konten", [["start", "Seit " + datum(D.reset)], ["test", "10-Jahre-Test"]], Z.konten) + "<p style='margin-top:18px'>So hätten die gleichen Regeln mit echten Kursen von 2017 bis Anfang Dezember 2026 abgeschnitten, Gebühren sind abgezogen. Rückgang heißt: So tief lag das Konto zwischendurch unter seinem Höchststand.</p>" + lebt("rang") +
        "<p class='klein'>Das ist keine Garantie. Die Regeln wurden mit Blick auf diese Jahre ausgesucht, in Zukunft fällt das Ergebnis meist schwächer aus. Für Arbitrage gibt es keine langen Funding-Daten, darum fehlt sie hier.</p></section>";
      return "<section>" + (hatTest() ? wahl("konten", [["start", "Seit " + datum(D.reset)], ["test", "10-Jahre-Test"]], Z.konten) : "") + '<div class="bild" data-bild="gesamt"></div></section>' + pokalHtml() + '<section id="rennen"><h3>Bot-Rennen</h3><p class="leise">Wer weiter rechts läuft, hat mehr Geld auf dem Konto.</p><div class="bild" data-bild="rennen"></div><p class="bu-los"><a class="mehrzeigen" href="' + NBBuero.zumBot() + '">' + (NBBuero.hatBot() ? "Dein Bot im Rennen" : "Eigenen Bot bauen") + '</a></p></section><section><h3>Rangliste</h3>' + lebt("rang") + "<p class='klein'>Der Münzwurf ist die Kontrollgruppe: Bei ihm entscheidet der Zufall. Ein guter Bot muss ihn auf Dauer schlagen. Die ersten Wochen sagen noch wenig aus." + (hatTest() ? "" : " Einen langen Test über 10 Jahre gibt es bisher nur für Bitcoin.") + "</p></section>";
    }
  };
  function botDetail(b) {
    var o = b.off.length, l = b.lz, T = geschlossen().filter(function (t) { return t.bot.id === b.id; }), nx = naechste().filter(function (n) { return n.bot.id === b.id; });
    return (siege(b.id).length ? "<section class='gewonnen'>" + CUP + "<p>Pokal des Monats: " + siege(b.id).map(function (m) { return m.name + " " + m.jahr; }).join(", ") + "</p></section>" : "") + "<section><h3>" + (o ? "Offener Trade" : "Gerade kein Trade offen") + "</h3>" + (o ? lebt("botoffen") : "") + (nx.length ? "<p style='margin-top:10px'>" + nx.map(function (n) { return gross(satzNaechster(n)) + "."; }).join(" ") + "</p>" : o ? "" : "<p style='margin-top:10px'>Er wartet auf sein nächstes Signal.</p>") + "</section>" +
      '<section><h3>Konto</h3><div class="bild" data-bild="konto"></div></section>' +
      "<section><h3>So handelt er</h3><ul class='liste regeln'><li><b>Einstieg</b><span>" + esc(b.ein) + "</span></li><li><b>Ausstieg</b><span>" + esc(b.aus) + "</span></li><li><b>Risiko</b><span>" + esc(b.ri) + "</span></li></ul>" + (b.q ? "<p class='klein'><a href='" + esc(b.q) + "' target='_blank' rel='noopener noreferrer'>Quelle der Regel ansehen</a></p>" : "") + "</section>" +
      (l ? "<section><h3>10-Jahre-Test</h3><p class='leise'>Echte Kurse von 2017 bis Anfang Dezember 2026, nach Gebühren.</p><dl class='zahlen vier'><div><dt>im Jahr, im Schnitt</dt><dd class='" + farbig(l.pa, 1) + "'>" + pz(l.pa) + "</dd></div><div><dt>größter Rückgang</dt><dd>" + pct(l.dd, 0) + "</dd></div><div><dt>Trades mit Gewinn</dt><dd>" + pct(l.wr, 0) + "</dd></div><div><dt>so weit läuft der Kurs bei einem Gewinn</dt><dd>" + pct(l.gw) + "</dd></div></dl>" + jahre(l) + "<p class='klein'>Ergebnis je Jahr in Prozent. Das ist keine Garantie für die Zukunft.</p></section>" : "") +
      (T.length ? "<section><h3>Abgeschlossene Trades</h3>" + listeZu(T, Z.e, false, 40) + "</section>" : "");
  }
  function jahre(l) {
    var J = l.j.map(function (v, i) { return [D.jahre[i], v]; }), mx = Math.max(20, Math.max.apply(null, J.map(function (x) { return x[1]; }))), mn = Math.min(-8, Math.min.apply(null, J.map(function (x) { return x[1]; }))), H = 108, sp = mx - mn, n0 = 20 + mx / sp * H;
    return '<div class="jahre" role="img" aria-label="Ergebnis je Jahr: ' + J.map(function (x) { return x[0] + " " + pz(x[1], 0); }).join(", ") + '">' + J.map(function (x) { var h = Math.max(2, Math.abs(x[1]) / sp * H), g = x[1] >= 0; return '<div><div class="s"><i class="' + (g ? "gut" : "schlecht") + '" style="height:' + h.toFixed(1) + "px;top:" + (g ? n0 - h : n0).toFixed(1) + 'px"></i><span style="top:' + (g ? n0 - h - 21 : n0 + h + 1).toFixed(1) + 'px">' + vz(x[1], 0) + '</span></div><div class="j">' + x[0] + "</div></div>"; }).join("") + "</div>";
  }

  // ================================================================ Stockwerk 3: Risiko
  function wennListe() {
    var o = offene(), S = [-10, -5, 5, 10].map(function (p) { return [p, schock(p, o)]; }), mx = Math.max.apply(null, S.map(function (x) { return Math.abs(x[1]); })) || 1;
    return '<ul class="wenn">' + S.map(function (x) { var b = Math.abs(x[1]) / mx * (innerWidth < 600 ? 24 : 34), g = x[1] >= 0; return "<li><span>" + MK() + " " + pz(x[0], 0) + '</span><span class="b"><i class="' + (g ? "gut" : "schlecht") + '" style="width:' + b.toFixed(1) + '%"' + (null_(x[1]) ? " hidden" : "") + '></i><span style="' + (g ? "left" : "right") + ":calc(" + (50 + b).toFixed(1) + '% + 9px)">' + plus(x[1], 0) + "</span></span></li>"; }).join("") + "</ul>";
  }
  function risikoZahlen() {
    var o = offene(), l = 0, s = 0, g = gesamt(); o.forEach(function (x) { if (x.d > 0) l += x.w; else if (x.d < 0) s += x.w; });
    return "<dl class='zahlen'><div><dt>setzt auf steigende Kurse</dt><dd>" + usd(l) + "</dd></div><div><dt>setzt auf fallende Kurse</dt><dd>" + usd(s) + "</dd></div><div><dt>vom ganzen Geld im Markt</dt><dd>" + pct(100 * (l + s) / g.v, 0) + "</dd></div></dl>";
  }
  TAFEL.risiko = {
    satz: function () { var r = offene().reduce(function (a, x) { return a + x.risiko; }, 0), g = gesamt(); return null_(r, 0) ? "Gerade steht kein Geld im Risiko." : "Greifen alle Stops, verlieren die Konten zusammen höchstens " + usd(Math.abs(r)) + ". Das sind " + pct(100 * Math.abs(r) / g.v) + "."; },
    neben: "Gerechnet ab dem jetzigen Stand. Bei einem plötzlichen Kurssprung kann es etwas mehr werden.",
    inhalt: function () {
      var R = D.regel, o = offene(), P = px(), t = grosse()[0], f = D.funding && D.funding.rate, sp = sperre(), gr = o.filter(function (g) { return g.risiko < 0; }).sort(function (a, b) { return a.risiko - b.risiko; }), heb = D.bots.map(function (b) { return b.id === "arbitrage" ? 0 : b.off.reduce(function (a, q) { return a + q.m * P; }, 0) / konto(b); }), hm = Math.max.apply(null, heb), br = D.bots.filter(function (b) { return b.br < 1; }), unter = D.s50 && D.s200 && P < D.s50 && P < D.s200, ueber = D.s50 && D.s200 && P > D.s50 && P > D.s200, tief = D.bots.slice().sort(function (a, b) { return b.dd - a.dd; })[0];
      var Q = [["Höchstens " + zahl(R.risiko) + NB + "% Verlust pro Trade", "Der Stop steht vor dem Einstieg fest. Aus dem Abstand zum Stop ergibt sich die Größe: weiter Stop, kleine Position.", "immer an", 0],
        ["Höchstens " + zahl(R.hebel) + "-facher Hebel", "Gerade nutzt der größte Trade das " + zahl(hm, 1) + "-Fache seines Kontos.", "immer an", 0],
        ["Bremse nach Verlusten", "Fällt ein Konto " + zahl(R.bremse) + NB + "% unter seinen Höchststand, werden neue Trades 20" + NB + "% kleiner. Am tiefsten war bisher " + esc(tief.n) + " mit " + pct(tief.dd) + ".", br.length ? mz(br.length, "Bot bremst", "Bots bremsen") : "gerade nicht nötig", br.length],
        ["Halbes Risiko gegen den großen Trend", unter ? MK() + " liegt unter der 50- und der 200-Tage-Linie. Darum bekommen neue Long-Trades nur das halbe Risiko." : ueber ? MK() + " liegt über der 50- und der 200-Tage-Linie. Darum bekommen neue Short-Trades nur das halbe Risiko." : MK() + " liegt zwischen der 50- und der 200-Tage-Linie. Beide Richtungen sind erlaubt.", unter ? "gilt für Long" : ueber ? "gilt für Short" : "gerade nicht nötig", unter || ueber],
        ["Pause bei großen US-Terminen", "Von " + R.vor + " Minuten vor bis " + R.nach + " Minuten nach Inflation, Arbeitsmarkt und Fed gibt es keine neuen Trades." + (t ? " Als Nächstes: " + esc(t.ti) + ", " + tag(t.t) + " " + uhr(t.t) + "." : ""), sp ? "Pause läuft" : "gerade frei", sp],
        ["Sperre bei überhitztem Funding", "Zahlen Longs mehr als 0,05" + NB + "% für 8 Stunden, kauft kein Bot mehr. Bei " + MINUS + "0,02" + NB + "% gilt das für Short." + (f || f === 0 ? " Gerade sind es " + vz(100 * f, 4) + NB + "%." : ""), f >= R.heiss ? "Long gesperrt" : f <= R.kalt && f !== null ? "Short gesperrt" : "gerade frei", f >= R.heiss || f !== null && f <= R.kalt]];
      return "<section><h3>Was passiert, wenn " + MK() + " springt?</h3><p class='leise'>Ergebnis aller offenen Trades mit Stops und Zielen, ohne neue Trades.</p>" + lebt("wenn") + "</section><section><h3>Wie viel ist im Markt?</h3>" + lebt("risikozahlen") + "</section>" +
        "<section><h3>Sicherheitsregeln</h3><p class='leise'>Gelten für alle Trader-Bots und den Signal-Bot.</p><ul class='liste regeln'>" + Q.map(function (q) { return "<li><b>" + q[0] + "</b><em" + (q[3] ? " class='an'" : "") + ">" + q[2] + "</em><span>" + q[1] + "</span></li>"; }).join("") + "</ul><p class='klein'>Die Grid-Bots und der DCA-Bot arbeiten ohne Hebel und handeln nur in Trendrichtung. Dreht der Trend an der 50-Tage-Linie, schließen sie alles.</p></section>" +
        (gr.length ? "<section><h3>Größte Risiken gerade</h3><p class='leise'>So viel kostet es vom jetzigen Stand aus, wenn der Stop greift.</p><ul class='liste'>" + gr.slice(0, 5).map(function (g) { return '<li><a class="zeile" href="#risiko/' + g.bot.id + '">' + richtung(g.d) + '<span class="t"><b>' + esc(g.bot.n) + "</b><span>Stop bei " + pr(g.s) + ", " + pct(g.ab) + ' entfernt</span></span><span class="z schlecht">' + plus(g.risiko, 2) + "<span>" + pct(100 * Math.abs(g.risiko) / konto(g.bot)) + " vom Konto</span></span></a></li>"; }).join("") + "</ul></section>" : "");
    }
  };

  // ================================================================ Stockwerk 4: Chart und Marken
  function spanne() {
    var h = Math.max(D.h24, LIVE.h24 || 0, px()), l = Math.min(D.l24, LIVE.l24 || 1e12, px()), a = D.atr; if (!a) return "";
    return "<p style='margin-top:14px'>An einem normalen Tag bewegt sich " + MK() + " gerade um etwa <b>" + pr(a) + "</b> (" + pct(100 * a / px()) + "). In den letzten 24 Stunden waren es " + pr(h - l) + ", von " + pr(l) + " bis " + pr(h) + ".</p>";
  }
  function leiter() {
    var P = px(), M = {}, rein = function (k, tx, bt) { var key = Object.keys(M).filter(function (q) { return Math.abs(q / k - 1) < .0006; })[0] || k; (M[key] = M[key] || []).push([tx, bt]); };
    D.marken.forEach(function (m) { rein(m[1], esc(m[0]), 0); });
    naechste().forEach(function (n) { rein(n.k, esc(n.bot.n) + " " + (n.bot.off.length ? "legt nach" : n.d > 0 ? "geht Long" : "geht Short"), 1); });
    offene().forEach(function (g) { if (g.s && g.d) rein(g.s, "Stop von " + esc(g.bot.n) + " (" + (g.d > 0 ? "Long" : "Short") + ")", 1); (g.d ? g.bot.off : []).forEach(function (q) { if (q.z) rein(+q.z.toFixed(nk()), "Ziel von " + esc(g.bot.n), 1); }); });
    var K = Object.keys(M).map(Number).sort(function (a, b) { return b - a; }), ob = K.filter(function (k) { return k > P; }).slice(-7), un = K.filter(function (k) { return k <= P; }).slice(0, 7), z = function (k) { return "<li><b>" + pr(k) + "</b><span class='t'>" + M[k].map(function (q) { return q[1] ? "<span class='bot'>" + q[0] + "</span>" : q[0]; }).join(", ") + "</span><span class='ab'>" + pz(100 * (k / P - 1)) + "</span></li>"; };
    return '<ul class="liste leiter">' + ob.map(z).join("") + "<li class='jetzt'><b>" + pr(P) + "</b><span class='t'>" + MK() + " jetzt</span><span></span></li>" + un.map(z).join("") + "</ul>";
  }
  TAFEL.chart = {
    satz: function () { var c = chg(); return MK() + " steht bei " + pr(px()) + (c === null || c === undefined ? "." : ", " + pz(c) + " in 24 Stunden."); },
    neben: function () { var P = px(); return D.s50 && D.s200 ? "Der Kurs liegt " + (P > D.s50 ? "über" : "unter") + " der 50-Tage-Linie und " + (P > D.s200 ? "über" : "unter") + " der 200-Tage-Linie." : ""; },
    inhalt: function () {
      return "<section>" + wahl("chart", [["20", "20 Tage"], ["182", "6 Monate"], ["365", "1 Jahr"]], Z.chart) + '<div id="legende" class="legende"></div><div class="bild" data-bild="kerzen"></div><p class="klein" id="kerzentext"></p>' + lebt("spanne") + "</section><section><h3>Wichtige Marken</h3><p class='leise'>Hier reagieren Bots oder viele andere Trader.</p>" + lebt("leiter") + "</section>";
    }
  };

  // ================================================================ Stockwerk 5: Nachrichten
  TAFEL.news = {
    satz: function () { var N = neu24(), g = N.filter(function (n) { return n.s > 0; }).length, s = N.filter(function (n) { return n.s < 0; }).length; return N.length ? "In 24 Stunden: " + g + " eher gute und " + s + " eher schlechte Meldungen für " + MK() + "." : "In den letzten 24 Stunden kam nichts Wichtiges."; },
    neben: function () { return (MU === "btc" ? "Nur Meldungen, die mit BTC zu tun haben." : "Meldungen zu " + MN() + ", zu Bitcoin und zur Wirtschaft, denn Bitcoin zieht die anderen Münzen meistens mit.") + " Ein Tipp auf die Überschrift öffnet den Artikel beim Anbieter."; },
    inhalt: function () {
      var N = news().filter(function (n) { return Z.news === "alle" || n.w; }), d = null, h = "";
      N.forEach(function (n) { var t = tagNr(n.t); if (t !== d) { h += (d === null ? "" : "</ul>") + '<h3 class="tag">' + gross(tagNr(jetzt()) - t < 2 ? tag(n.t) : dat(n.t, { weekday: "long", day: "numeric", month: "long" })) + '</h3><ul class="liste" style="margin-top:0">'; d = t; } h += '<li class="meldung">' + (/^https?:\/\//.test(n.u) ? '<a href="' + esc(n.u) + '" target="_blank" rel="noopener noreferrer">' + esc(n.ti) + "</a>" : "<b>" + esc(n.ti) + "</b>") + "<p><span class='" + (n.s > 0 ? "gut" : n.s < 0 ? "schlecht" : "") + "'>" + (n.s > 0 ? AUF + "eher gut" : n.s < 0 ? AB + "eher schlecht" : "neutral") + "</span><span>" + esc(n.th) + "</span><span>" + esc(n.q) + ", " + (jetzt() - n.t < 43200 || tagNr(n.t) === tagNr(jetzt()) ? seit(n.t) : uhr(n.t)) + "</span></p></li>"; });
      return "<section style='padding-top:16px'>" + wahl("news", [["alle", "Alle"], ["wichtig", "Nur wichtige"]], Z.news) + (h ? h + "</ul>" : "<p style='margin-top:20px'>Gerade gibt es hier keine Meldungen.</p>") + "<p class='klein'>Ob eine Meldung gut oder schlecht klingt, schätzt ein einfacher Wortfilter. Die Bots handeln nicht nach Schlagzeilen, sie machen aber Pause bei großen Terminen.</p></section>";
    }
  };

  // ================================================================ Stockwerk 6: Termine
  TAFEL.termine = {
    satz: function () { var t = grosse()[0], s = sperre(); return s ? "Die Bots machen gerade Pause wegen " + esc(s.ti) + "." : t ? esc(t.ti) + " ist der nächste große Termin." : "In den nächsten Wochen steht kein großer Termin an."; },
    neben: function () { return "An diesen Tagen springt " + MK() + " oft. Die Zeiten gelten für Deutschland."; },
    inhalt: function () {
      var t = grosse()[0], f = D.funding, L = termine(), pause = function (x) { return "Bots pausieren von " + uhr(x.t - D.regel.vor * 60).replace(" Uhr", "") + " bis " + uhr(x.t + D.regel.nach * 60) + "."; };
      return (t ? "<section><div class='naechster'><span class='in'>" + (t.t < jetzt() ? "Jetzt" : "In " + bis(t.t)) + "</span><p><b>" + dat(t.t, { weekday: "long", day: "numeric", month: "long" }) + " um " + uhr(t.t) + "</b><br><span class='leise'>" + esc(t.tx) + "</span></p></div></section>" : "") +
        "<section><h3>Alle Termine</h3><ul class='liste'>" + L.map(function (x) { return "<li class='termin'><span class='d'>" + gross(tag(x.t)) + "<span>" + uhr(x.t) + "</span></span><span class='t'><b>" + esc(x.ti) + "</b><span>" + [x.tx ? esc(x.tx) : "", x.p ? "Erwartet: " + esc(x.p) + (x.v ? ", zuletzt " + esc(x.v) : "") + "." : "", x.w ? pause(x) : ""].filter(Boolean).join(" ") + "</span></span></li>"; }).join("") + "</ul></section>" +
        (f && f.next ? "<section><h3>Funding</h3><p style='margin-top:8px'>Die nächste Zahlung ist um " + uhr(f.next) + ". " + (f.rate >= 0 ? "Longs zahlen dann " : "Shorts zahlen dann ") + zahl(100 * f.rate, 4) + NB + "% an die " + (f.rate >= 0 ? "Shorts" : "Longs") + ". Das passiert alle " + (f.ih || 8) + " Stunden, die Bots rechnen es mit ein.</p></section>" : "");
    }
  };

  // ================================================================ Stockwerk 7: Weltlage
  function weltZeile(x) { return '<li class="welt">' + (x.r > 0 ? AUF.replace('class="pf"', 'class="pf gut"') : x.r < 0 ? AB.replace('class="pf"', 'class="pf schlecht"') : "<i class='strich'></i>") + "<span class='t'><b>" + esc(x.n) + "</b><span>" + esc(x.s) + (x.b ? " <em>Das nutzen die Bots.</em>" : "") + "</span></span>" + (x.k ? funke(84, 30, x.k, "#5fd6c8") : "<span class='leer'></span>") + "<span class='z'>" + esc(x.v) + (x.t20 !== undefined ? "<span>" + pz(x.t20) + " im Monat</span>" : "") + "</span></li>"; }
  TAFEL.welt = {
    satz: function () { var s = stimmen(); return s.alle.length ? mz(s.fuer.length, "Signal spricht", "Signale sprechen") + " für steigende Kurse, " + s.gegen.length + " dagegen." : "Gerade kommen keine Daten an."; },
    neben: "Das ist eine Einschätzung aus einfachen Regeln, keine Kaufempfehlung. Für die Ampel zählen die beiden Trends doppelt.",
    inhalt: function () {
      var s = stimmen(), w = D.welt || {}, k = w.krypto, G = function (t, l) { return l.length ? "<section><h3>" + t + "</h3><ul class='liste'>" + l.map(weltZeile).join("") + "</ul></section>" : ""; };
      return G("Spricht dafür", s.fuer) + G("Spricht dagegen", s.gegen) + G("Neutral", s.neutral) + (w.fng ? "<section><h3>Angst und Gier</h3><p class='leise'>0 ist große Angst, 100 ist große Gier. Die letzten 30 Tage.</p><div class='bild' data-bild='fng'></div></section>" : "") + (w.oi ? "<section><h3>Offene Positionen</h3><p class='leise'>So viel Geld steckt bei OKX in " + MK() + "-Futures, in Milliarden Dollar.</p><div class='bild' data-bild='oi'></div></section>" : "") +
        (k ? "<section><h3>Ganzer Kryptomarkt</h3><dl class='zahlen'><div><dt>alle Coins zusammen</dt><dd>" + zahl(k.mcap) + NB + "Mrd." + NB + "$</dd></div><div><dt>in 24 Stunden</dt><dd class='" + farbig(k.chg, 1) + "'>" + pz(k.chg) + "</dd></div>" + (k.dom ? "<div><dt>Anteil von " + MN() + "</dt><dd>" + pct(k.dom) + "</dd></div>" : "") + "</dl></section>" : "") +
        "<section><h3>Was die Bots davon nutzen</h3><p style='margin-top:8px'>Den Trend über 50 und 200 Tage, das Funding und die großen US-Termine. Die übrigen Signale sind für euch, die Bots handeln nicht danach.</p>" + (w.alt && w.alt.length ? "<p class='klein' style='margin-top:12px'>Einige Quellen antworten gerade nicht, dort steht der letzte Wert.</p>" : "") + "</section>";
    }
  };

  // ================================================================ Keller: Archiv
  TAFEL.archiv = {
    satz: function () { var s = D.archiv.reduce(function (a, x) { return a + x[1]; }, 0), g = D.archiv.filter(function (x) { return x[1] > 1000; }).length; return "Die " + D.archiv.length + " alten Regeln stehen bei " + usd(s) + ", " + g + " davon im Plus."; },
    neben: "Sie handeln nur Bitcoin, auf 15-Minuten-Kerzen, und machen viele kleine Trades. Gebühren fressen dort viel vom Gewinn. Sie laufen hier unten weiter.",
    inhalt: function () { var A = D.archiv.slice(0, Z.archiv ? 99 : 15); return "<section><h3>Rangliste</h3><ul class='liste'>" + A.map(function (x, i) { var p = x[1] / 10 - 100; return '<li class="rang" style="grid-template-columns:30px 1fr auto"><span class="pl">' + (i + 1) + '</span><span class="t"><b>' + esc(x[0]) + "</b><span>" + mz(x[2], "Trade", "Trades") + (x[2] ? ", " + pct(100 * x[3] / x[2], 0) + NB + "Treffer" : "") + '</span></span><span class="z">' + usd(x[1]) + '<span class="' + farbig(p, 1) + '">' + pz(p) + "</span></span></li>"; }).join("") + "</ul>" + (D.archiv.length > A.length ? "<button type='button' class='mehrzeigen' data-setz='archiv:1'>Alle " + D.archiv.length + " zeigen</button>" : "") + "</section>"; }
  };
  TAFEL.info = {
    satz: function () { return "Hier handeln Bots mit Spielgeld, damit man sieht, welche Strategie wirklich etwas taugt."; }, neben: "Kein echtes Geld, keine echten Orders, keine Anlageberatung.",
    inhalt: function () {
      return "<section><h3>Die Bots</h3><p style='margin-top:8px'>Die Regeln stammen aus öffentlich bekannten Strategien von Tradern und aus den fertigen Bots von OKX. Sie sind selbst nachgebaut. Die genannten Personen und Firmen haben mit dieser Seite nichts zu tun.</p></section>" +
        "<section><h3>So wird gerechnet</h3><p style='margin-top:8px'>Etwa alle 5 Minuten, mit echten Kursen von OKX. Gebühren, Funding und ein kleiner Aufschlag für schlechte Ausführung sind immer abgezogen. Trades vor dem " + datum(D.live) + " sind nachgerechnet, ab dann laufen die Bots live mit.</p></section>" +
        (UE ? "<section><h3>Bitcoin, Ethereum und Solana</h3><p style='margin-top:8px'>Die gleichen Bots handeln alle drei Münzen, jede mit eigenen Konten und je 1.000" + NB + "$ Spielgeld. Umschalten kannst du auf der Startseite und in jedem Stockwerk. Ethereum und Solana sind seit dem 27. Dezember 2026 dabei, einen langen Test gibt es bisher nur für Bitcoin.</p></section>" : "") +
        "<section><h3>Der Bulle auf dem Dach</h3><p style='margin-top:8px'>Er leuchtet grün, wenn alle Bots zusammen im Plus sind, und rot, wenn sie im Minus sind. Gerade ist er " + (D.bots.reduce(function (a, b) { return a + b.eq; }, 0) / (D.regel.start * D.bots.length) >= .99996 ? "grün" : "rot") + ".</p></section>" +
        "<section><h3>Der Tag im Haus</h3><p style='margin-top:8px'>Im Haus gilt die Uhr von München. Bis 10 Uhr kommt der Kaffeewagen, ab 12 Uhr die Pizza. Ab 19 Uhr gehen nach und nach die Lichter aus und es wird geputzt, nachts dreht der Wächter seine Runde. Nur die Bots arbeiten durch. Macht einer einen guten Trade, gibt es im 1. Stock eine Party.</p></section>" +
        "<section><h3>Dein Büro und dein Bot</h3><p style='margin-top:8px'>Im 8. Stock richtet sich jeder sein eigenes Büro ein, das sieht sonst niemand. Dein Bot rechnet in deinem Browser mit echten 4-Stunden-Kursen von OKX. Er entscheidet immer am Ende von vier Stunden. Gebühren, ein Aufschlag für schlechte Ausführung und die Haltekosten sind abgezogen. Bots und Rekorde im Bullenlauf sehen auch die anderen mit Konto, mit deinem Benutzernamen.</p></section>" +
        "<section><h3>Woher die Daten kommen</h3><p style='margin-top:8px'>Kurse, Funding und offene Positionen von OKX. Börsen und Zinsen von Yahoo Finance und der US-Notenbank. Angst und Gier von alternative.me, der Kryptomarkt von CoinGecko. Termine von bls.gov, federalreserve.gov und Forex Factory. Nachrichten von Cointelegraph, BTC-ECHO, Blocktrainer und der US-Notenbank.</p></section>" +
        (D.ki ? "<section><h3>KI fragen</h3><p style='margin-top:8px'>Die KI läuft bei Cloudflare und bekommt bei jeder Frage die aktuellen Zahlen dieser Seite. Cloudflare hebt die Fragen laut eigener Angabe nicht auf und trainiert nicht damit. Schreib trotzdem nichts Privates hinein. Es gibt ein kostenloses Tageslimit, danach geht es am nächsten Tag weiter. Sprichst du deine Frage ins Mikrofon, macht dein Browser daraus Text. Dafür schickt er die Aufnahme meistens an Apple oder Google.</p></section>" : "") +
        (window.NBHimmel ? NBHimmel.info() : "") + (window.NBAPP ? NBAPP.info() : "") + "<section><h3>Wichtig</h3><p style='margin-top:8px'>Ein guter Test und ein gutes Papierkonto sind keine Garantie für echte Gewinne. Mit echtem Geld könnt ihr alles verlieren, was ihr einsetzt.</p></section>";
    }
  };

  // ================================================================ Diagramme
  function schritte(mn, mx, n) { var r = (mx - mn) / n, p = Math.pow(10, Math.floor(Math.log(r) / Math.LN10)), s = [1, 2, 2.5, 5, 10].map(function (x) { return x * p; }).filter(function (x) { return x >= r; })[0], out = []; for (var v = Math.ceil(mn / s) * s; v <= mx + s * 1e-6; v += s) out.push(v); return out; }
  function tippen(el, w, treffe) {                                                    // Fadenkreuz mit Kaestchen, Maus und Finger
    var t = document.createElement("div"); t.className = "tipp"; el.appendChild(t); var g = $(".fk", el);
    function weg() { t.classList.remove("da"); if (g) g.style.opacity = 0; }
    function da(ev) { var r = el.getBoundingClientRect(), x = (ev.clientX - r.left) * w / r.width, q = treffe(x); if (!q) return weg(); t.innerHTML = q.h; t.classList.add("da"); if (g) { g.style.opacity = 1; g.setAttribute("transform", "translate(" + q.x.toFixed(1) + " 0)"); } var b = t.offsetWidth, l = q.x * r.width / w; t.style.transform = "translate(" + Math.max(0, Math.min(r.width - b, l > r.width / 2 ? l - b - 14 : l + 14)).toFixed(0) + "px," + (q.y || 0) + "px)"; }
    el.addEventListener("pointermove", da); el.addEventListener("pointerdown", da); el.addEventListener("pointerleave", weg); el.addEventListener("pointercancel", weg);
  }
  function kurve(el, o) {                                                             // Linien: o.r = [{n: Name, f: Farbe, p: [[Zeit, Wert]]}]
    var w = Math.max(280, el.clientWidth), h = o.h || 220, re = o.rand || 66, ob = 8, un = 26, A = [], T0 = o.r[0].p[0][0], T1 = o.r[0].p[o.r[0].p.length - 1][0]; o.r.forEach(function (r) { r.p.forEach(function (x) { A.push(x[1]); }); });
    var mn = o.min !== undefined ? o.min : Math.min.apply(null, A), mx = o.max !== undefined ? o.max : Math.max.apply(null, A), lu = (mx - mn || 1) * .06; if (o.min === undefined) { mn -= lu; mx += lu; }
    var X = function (t) { return (t - T0) / (T1 - T0 || 1) * (w - re); }, Y = function (v) { return ob + (mx - v) / (mx - mn) * (h - ob - un); }, s = schritte(mn, mx, 4), g = "", i;
    s.forEach(function (v) { g += '<path d="M0 ' + Y(v).toFixed(1) + "H" + (w - re) + '" stroke="rgba(165,182,255,' + (o.start !== undefined && Math.abs(v - o.start) < 1e-6 ? ".5" : ".15") + ')"/><text x="' + (w - re + 9) + '" y="' + (Y(v) + 5).toFixed(1) + '">' + o.y(v) + "</text>"; });
    var n = w < 460 ? 3 : 5; for (i = 0; i < n; i++) { var t = T0 + (T1 - T0) * i / (n - 1); g += '<text x="' + X(t).toFixed(1) + '" y="' + (h - 5) + '" text-anchor="' + (i === 0 ? "start" : i === n - 1 ? "end" : "middle") + '">' + (T1 - T0 > 34e6 ? dat(t, { month: "short", year: "numeric" }) : datum(t)) + "</text>"; }
    o.r.slice().reverse().forEach(function (r) { g += '<path d="' + r.p.map(function (x, i) { return (i ? "L" : "M") + X(x[0]).toFixed(1) + " " + Y(x[1]).toFixed(1); }).join("") + '" fill="none" stroke="' + r.f + '" stroke-width="2.4" stroke-linejoin="round"/>'; });
    el.innerHTML = (o.r.length > 1 ? '<div class="legende" style="margin:2px 0 10px">' + o.r.map(function (r) { return '<span><i class="li" style="background:' + r.f + '"></i>' + r.n + " " + o.wert(r.p[r.p.length - 1][1]) + "</span>"; }).join("") + "</div>" : "") + '<div style="position:relative"><svg viewBox="0 0 ' + w + " " + h + '" height="' + h + '" role="img" aria-label="' + esc(o.text) + '">' + g + '<g class="fk" opacity="1" style="opacity:0"><path d="M0 ' + ob + "V" + (h - un) + '" stroke="#fff" stroke-opacity=".6"/></g></svg></div>';
    var P = o.r[0].p; tippen(el.lastChild, w, function (x) { if (x > w - re + 12) return null; var t = T0 + Math.max(0, Math.min(1, x / (w - re))) * (T1 - T0), b = 0; P.forEach(function (q, i) { if (Math.abs(q[0] - t) < Math.abs(P[b][0] - t)) b = i; }); return { x: X(P[b][0]), h: "<b>" + dat(P[b][0], o.std ? { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" } : { day: "numeric", month: "short", year: "numeric" }) + "</b>" + o.r.map(function (r) { return "<br>" + r.n + " " + o.wert((r.p[b] || r.p[r.p.length - 1])[1]); }).join("") }; });
  }
  function kerzen(el) {
    var lang = Z.chart !== "20", K = lang ? D.k1.slice(-Number(Z.chart)) : D.k4.slice(innerWidth < 600 ? -84 : -120), dt = lang ? 86400 : 14400, w = Math.max(280, el.clientWidth), h = Math.round(Math.min(380, Math.max(270, w * .56))), re = 66, un = 26, ob = 10, P = px(), i;
    K = K.map(function (x) { return x.slice(); }); if (K.length) { var L = K[K.length - 1], tj = Math.max(D.kurs_ts, LIVE.t || 0); if (tj >= L[0] + dt && tj < L[0] + 2 * dt) K.push([L[0] + dt, L[4], Math.max(L[4], P), Math.min(L[4], P), P]); else { L[4] = P; L[2] = Math.max(L[2], P); L[3] = Math.min(L[3], P); } }
    var FT = D.k1.filter(function (x) { return x[0] + 86400 <= D.kurs_ts + 60; }), C = FT.map(function (x) { return x[4]; }), T = FT.map(function (x) { return x[0] + 86400; }), sma = function (n) { var s = 0, out = []; C.forEach(function (c, i) { s += c; if (i >= n) s -= C[i - n]; if (i >= n - 1) out.push([T[i], s / n]); }); return out; }, lin = [["50-Tage-Linie", "#ffc531", sma(50)], ["200-Tage-Linie", "#6fc3ff", sma(200)]], t0 = K[0][0], t1 = K[K.length - 1][0] + dt;
    var mn = Math.min.apply(null, K.map(function (x) { return x[3]; })), mx = Math.max.apply(null, K.map(function (x) { return x[2]; })), sp = mx - mn; lin.forEach(function (l) { l[3] = l[2].filter(function (q) { return q[0] >= t0 - 86400; }); var a = l[3].map(function (q) { return q[1]; }), lo = Math.min.apply(null, a), hi = Math.max.apply(null, a); l[4] = lang || lo < mx + sp * .12 && hi > mn - sp * .12; if (l[4] && a.length) { mn = Math.min(mn, lo); mx = Math.max(mx, hi); } }); mn -= sp * .04; mx += sp * .04;
    var X = function (t) { return (t - t0) / (t1 - t0) * (w - re); }, Y = function (v) { return ob + (mx - v) / (mx - mn) * (h - ob - un); }, bb = (w - re) / K.length, kb = Math.max(1, bb * .68), g = "", up = "", dn = "", du = "", dd = "", n = w < 460 ? 3 : 5;
    var stu = schritte(mn, mx, 5), sn = stu.length > 1 && (stu[1] - stu[0]) % 1 > 1e-9 ? nk() : 0; stu.forEach(function (v) { g += '<path d="M0 ' + Y(v).toFixed(1) + "H" + (w - re) + '" stroke="rgba(165,182,255,.14)"/>' + (Math.abs(Y(v) - Y(P)) > 16 ? '<text x="' + (w - re + 9) + '" y="' + (Y(v) + 5).toFixed(1) + '">' + zahl(v, sn) + "</text>" : ""); });
    for (i = 0; i < n; i++) { var t = t0 + (t1 - t0) * i / (n - 1); g += '<text x="' + X(t).toFixed(1) + '" y="' + (h - 5) + '" text-anchor="' + (i === 0 ? "start" : i === n - 1 ? "end" : "middle") + '">' + datum(t) + "</text>"; }
    K.forEach(function (k, i) { var x = (i + .5) * bb, a = Y(Math.max(k[1], k[4])), b = Math.max(a + 1, Y(Math.min(k[1], k[4]))), koerper = "M" + (x - kb / 2).toFixed(1) + " " + a.toFixed(1) + "h" + kb.toFixed(1) + "V" + b.toFixed(1) + "h-" + kb.toFixed(1) + "z", docht = "M" + x.toFixed(1) + " " + Y(k[2]).toFixed(1) + "V" + Y(k[3]).toFixed(1); if (k[4] >= k[1]) { up += koerper; du += docht; } else { dn += koerper; dd += docht; } });
    g += '<path d="' + du + '" stroke="#43e08b"/><path d="' + dd + '" stroke="#ff7a7c"/><path d="' + up + '" fill="#43e08b"/><path d="' + dn + '" fill="#ff5f62"/>';
    lin.forEach(function (l) { if (!l[4] || !l[3].length) return; var p = l[3].concat([[t1, l[3][l[3].length - 1][1]]]); g += '<path d="' + p.map(function (q, i) { return (i ? "L" : "M") + Math.max(0, X(q[0])).toFixed(1) + " " + Y(q[1]).toFixed(1); }).join("") + '" fill="none" stroke="' + l[1] + '" stroke-width="2.4" stroke-linejoin="round"/>'; });
    var am = ""; if (!lang) offene().forEach(function (o) { if (!o.d) return; o.bot.off.forEach(function (q) { if (q.t < t0) return; var x = X(q.t), y = Y(q.e); am += '<path d="' + (q.d > 0 ? "M" + x + " " + (y + 3) + "l7 12h-14z" : "M" + x + " " + (y - 3) + "l7 -12h-14z") + '" fill="#fff" stroke="#0c1330" stroke-width="1.5"/>'; }); });
    g += am + '<path d="M0 ' + Y(P).toFixed(1) + "H" + (w - re) + '" stroke="#fff" stroke-dasharray="4 4" stroke-opacity=".75"/><rect x="' + (w - re + 2) + '" y="' + (Y(P) - 12).toFixed(1) + '" width="' + (re - 2) + '" height="24" rx="5" fill="#fff"/><text x="' + (w - re + 9) + '" y="' + (Y(P) + 5).toFixed(1) + '" style="fill:' + hl("#0a1028", "#fff") + ';font-weight:700">' + zahl(P, nk()) + "</text>";
    el.innerHTML = '<svg viewBox="0 0 ' + w + " " + h + '" height="' + h + '" role="img" aria-label="Kerzenchart von ' + MK() + ', jetzt ' + zahl(P, nk()) + ' Dollar">' + g + '<g class="fk" style="opacity:0"><path d="M0 ' + ob + "V" + (h - un) + '" stroke="#fff" stroke-opacity=".6"/></g></svg>';
    $("#legende").innerHTML = lin.map(function (l) { var v = l[2][l[2].length - 1]; return v ? '<span><i class="li" style="background:' + l[1] + '"></i>' + l[0] + " " + pr(v[1]) + (l[4] ? "" : v[1] > P ? ", weiter oben" : ", weiter unten") + "</span>" : ""; }).join("") ;
    $("#kerzentext").textContent = "Eine Kerze ist " + (lang ? "ein Tag." : "4 Stunden.") + (am ? " Die " + hl("weißen", "dunklen") + " Dreiecke sind Einstiege der Bots." : "");
    tippen(el, w, function (x) { var i = Math.floor(x / bb); if (i < 0 || i >= K.length) return null; var k = K[i], c = 100 * (k[4] / k[1] - 1); return { x: (i + .5) * bb, h: "<b>" + dat(k[0], lang ? { weekday: "short", day: "numeric", month: "short" } : { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) + "</b><br>Hoch " + pr(k[2]) + "<br>Tief " + pr(k[3]) + "<br>Schluss " + pr(k[4]) + ' <span class="' + farbig(c, 1) + '">' + pz(c) + "</span>" }; });
  }
  // ---------------------------------------------------------------- Bot-Rennen: Alle Konten laufen Tag fuer Tag um die Wette. Weiter rechts heisst mehr Geld auf dem Konto.
  var RN = { m: "start", t: 0, an: false, tempo: 1, y: {}, lo: null, hi: null, uhr: 0, letzt: 0, el: null, pop: [], ph: {} }, RF = { trader: "#ffc531", okx: "#2dd4bf", kontrolle: "#a3aed6", halten: "#ff9040" };
  function rennDaten() {
    if (RN.d && RN.dts === D.ts && RN.dm === RN.m && RN.mu === MU) return RN.d; var test = RN.m === "test", L, T, still = [], n;
    if (test) { n = D.bots.filter(function (b) { return b.lz; })[0].lz.k.length; T = []; for (var i = 0; i < n; i++) T.push(D.jahre[0] + i / (n - 1) * (D.jahre.length - .07)); L = D.bots.filter(function (b) { return b.lz; }).map(function (b) { return { id: b.id, n: b.n.replace(/ \(.*/, ""), f: RF[b.g] || RF.trader, v: b.lz.k, g: b.g }; }); if (D.hodl) L.push({ id: "halten", n: "Nur " + MK() + " halten", f: RF.halten, v: D.hodl.k, g: "halten" }); }
    else {
      T = D.bots[0].k.map(function (x) { return x[0]; }); T.push(Math.max(D.kurs_ts, T[T.length - 1] + 60)); var H = halteReihe(D.reset); L = []; D.bots.forEach(function (b) { if (!aktiv(b)) { still.push(b.n.replace(/ \(.*/, "")); return; } var v = b.k.map(function (x) { return x[1]; }); while (v.length < T.length - 1) v.push(v[v.length - 1]); v.push(konto(b)); L.push({ id: b.id, n: b.n.replace(/ \(.*/, ""), f: RF[b.g] || RF.trader, v: v, g: b.g }); });
      if (D.hold) L.push({ id: "halten", n: "Nur " + MK() + " halten", f: RF.halten, v: T.map(function (t) { return 1000 * bei(H, t); }), g: "halten" });
    }
    var pop = test ? [] : geschlossen().filter(function (t) { return t.d; }).map(function (t) { return { t: (t.ta - T[0]) / (T[T.length - 1] - T[0]), id: t.bot.id, p: t.p }; });
    RN.dts = D.ts; RN.dm = RN.m; RN.mu = MU; return RN.d = { T: T, L: L, still: still, pop: pop, test: test };
  }
  function rennWert(d, r, t) { var x = t * (r.v.length - 1), i = Math.min(r.v.length - 2, Math.floor(x)), a; if (!d.test) { var z = d.T[0] + t * (d.T[d.T.length - 1] - d.T[0]); i = 0; while (i < d.T.length - 2 && d.T[i + 1] <= z) i++; a = (z - d.T[i]) / (d.T[i + 1] - d.T[i] || 1); } else a = x - i; return r.v[i] + (r.v[i + 1] - r.v[i]) * Math.max(0, Math.min(1, a)); }
  function rennTag(d, t) { return d.test ? String(Math.min(D.jahre[D.jahre.length - 1], Math.floor(d.T[0] + t * (d.T[d.T.length - 1] - d.T[0])))) : dat(d.T[0] + t * (d.T[d.T.length - 1] - d.T[0]), { day: "numeric", month: "long" }); }
  function rennStand(d, t) { return d.L.map(function (r) { return { r: r, w: rennWert(d, r, t) }; }).sort(function (a, b) { return b.w - a.w || d.L.indexOf(a.r) - d.L.indexOf(b.r); }); }
  function rennText(d) {
    var S = rennStand(d, RN.t), echte = S.filter(function (x) { return x.r.g !== "halten" && x.r.g !== "kontrolle"; }), h = S.filter(function (x) { return x.r.g === "halten"; })[0], z = S.filter(function (x) { return x.r.g === "kontrolle"; })[0], p = function (x) { return d.test ? usd(x.w) : pz(x.w / 10 - 100); }; if (RN.t < .004) return d.test ? "Alle starten 2017 mit 1.000" + NB + "$. So hätten die Regeln mit echten Kursen abgeschnitten." : "Alle starten am " + datum(D.reset) + " mit 1.000" + NB + "$ Spielgeld.";
    return "<b>" + (RN.t > .996 ? "Im Ziel liegt " : rennTag(d, RN.t) + ": Vorn liegt ") + esc(echte[0].r.n) + " mit " + p(echte[0]) + ".</b> Dahinter kommen " + esc(echte[1].r.n) + " (" + p(echte[1]) + ") und " + esc(echte[2].r.n) + " (" + p(echte[2]) + "). " + (h ? "Wer nur " + MK() + " hält, steht bei " + p(h) + "." : "") + (z && z.w > echte[0].w ? " Der Münzwurf liegt sogar davor, das ist reines Glück." : "") + (RN.t > .996 && d.test ? " Der Test ist keine Garantie." : "");
  }
  function hl(n, t) { return window.NB_HELL ? t : n; }                                      // Farben fuer dunkel und hell, wo das Stylesheet nicht hinkommt
  function laeuferMalen(c, x, y, f, ph, geht, links, g) {                               // kleine Figur, Fuesse stehen auf y
    c.save(); c.translate(x, y); c.scale((links ? -1 : 1) * g, g); var s = geht ? Math.sin(ph) * .62 : .12; c.lineCap = "round"; c.lineWidth = 3.4; c.strokeStyle = "#7f90d8";
    [s, -s].forEach(function (a) { c.beginPath(); c.moveTo(0, -11); c.lineTo(Math.sin(a) * 10.500, -11 + Math.cos(a) * 9.500); c.stroke(); }); c.fillStyle = f; c.beginPath(); if (c.roundRect) c.roundRect(-5, -22, 10, 13, 4.200); else c.rect(-5, -22, 10, 13); c.fill();
    c.strokeStyle = f; c.lineWidth = 2.800; [-s, s].forEach(function (a) { c.beginPath(); c.moveTo(0, -19); c.lineTo(Math.sin(a) * 7.500 + (geht ? 1.500 : 0), -19 + Math.cos(a) * 7.500); c.stroke(); }); c.fillStyle = "#f3c9a5"; c.beginPath(); c.arc(.6, -26.500, 4.600, 0, 7); c.fill(); c.fillStyle = "#3b2a20"; c.beginPath(); c.arc(.2, -27.600, 4.700, Math.PI * .95, Math.PI * 1.930); c.fill(); c.restore();
  }
  function rennMalen(dt) {
    var el = RN.el, cv = el && $("canvas", el); if (!cv) return; var d = rennDaten(), S = rennStand(d, RN.t), w = cv.clientWidth, zh = w < 460 ? 31 : 35, h = S.length * zh + 34, dp = Math.min(2, window.devicePixelRatio || 1); if (cv.width !== Math.round(w * dp) || cv.height !== Math.round(h * dp)) { cv.width = Math.round(w * dp); cv.height = Math.round(h * dp); cv.style.height = h + "px"; }
    var c = cv.getContext("2d"), li = 26, re = w < 460 ? 62 : 74, tr = d.test ? function (v) { return Math.log(Math.max(100, v)); } : function (v) { return v; }, B = S.filter(function (x) { return d.test || x.r.g !== "halten"; }).map(function (x) { return tr(x.w); }).concat([tr(1000)]), lo = Math.min.apply(null, B), hi = Math.max.apply(null, B), min = d.test ? .7 : 9; if (hi - lo < min) { var mi = (hi + lo) / 2; lo = mi - min / 2; hi = mi + min / 2; } var luft = (hi - lo) * .07; lo -= luft; hi += luft;
    var weich = dt === null || RN.lo === null ? 1 : 1 - Math.exp(-dt * 5); RN.lo = RN.lo === null ? lo : RN.lo + (lo - RN.lo) * weich; RN.hi = RN.hi === null ? hi : RN.hi + (hi - RN.hi) * weich; var X = function (v) { return li + 14 + (tr(v) - RN.lo) / (RN.hi - RN.lo) * (w - li - re - 30); }, x0 = X(1000);
    c.setTransform(dp, 0, 0, dp, 0, 0); c.clearRect(0, 0, w, h); c.textBaseline = "alphabetic";
    c.fillStyle = hl("rgba(238,242,255,.09)", "rgba(36,52,110,.1)"); c.font = "800 " + (w < 460 ? 74 : 112) + "px Tafel,sans-serif"; c.textAlign = "right"; var gr = d.test ? rennTag(d, RN.t) : rennTag(d, RN.t).replace(/^(\d+)\. (\S{3})\S*$/, "$1. $2"); c.fillText(gr, w - re - 4, h - 42);
    c.strokeStyle = hl("rgba(238,242,255,.5)", "rgba(36,52,110,.55)"); c.lineWidth = 1.500; c.setLineDash([4, 4]); c.beginPath(); c.moveTo(x0, 4); c.lineTo(x0, h - 26); c.stroke(); c.setLineDash([]); c.fillStyle = hl("#adb8de", "#525d86"); c.font = "550 13px Text,sans-serif"; c.textAlign = x0 < 60 ? "left" : x0 > w - re - 40 ? "right" : "center"; c.fillText("Start: 1.000 $", x0, h - 9);
    S.forEach(function (x, i) {
      var r = x.r, ziel = i, y = RN.y[r.id] = RN.y[r.id] === undefined || dt === null ? ziel : RN.y[r.id] + (ziel - RN.y[r.id]) * (1 - Math.exp(-dt * 6.500)), fuss = (y + 1) * zh - 5, px_ = Math.max(li + 10, Math.min(w - re - 14, X(x.w))), aus = X(x.w) > w - re - 14, v1 = rennWert(d, r, Math.max(0, RN.t - .012)), geht = RN.an && Math.abs(x.w - v1) > (d.test ? 1 : .02), links = x.w < v1 - (d.test ? 1 : .02), p = d.test ? x.w - 1000 : x.w - 1000;
      c.strokeStyle = hl("rgba(165,182,255,.16)", "rgba(36,52,110,.18)"); c.lineWidth = 1; c.beginPath(); c.moveTo(li, fuss + .5); c.lineTo(w - re, fuss + .5); c.stroke(); c.globalAlpha = .3; c.fillStyle = r.f; c.fillRect(Math.min(x0, px_), fuss - 5, Math.abs(px_ - x0), 5); c.globalAlpha = 1;
      if (geht) RN.ph[r.id] = (RN.ph[r.id] || i) + (dt || 0) * 15; laeuferMalen(c, px_, fuss, r.f, RN.ph[r.id] || i, geht, links, w < 460 ? .84 : .95);
      c.font = "650 " + (w < 460 ? 13.500 : 15) + "px Text,sans-serif"; var nb = c.measureText(r.n).width, rechts = px_ - nb - 16 < li; (RN.re = RN.re || {})[r.id] = rechts; c.textAlign = rechts ? "left" : "right"; c.lineJoin = "round"; c.strokeStyle = hl("rgba(9,14,38,.86)", "rgba(255,255,255,.92)"); c.lineWidth = 4; c.fillStyle = r.g === "halten" ? r.f : hl("#eef2ff", "#131a38"); var tx = rechts ? px_ + 13 : px_ - 13; c.strokeText(r.n, tx, fuss - 9); c.fillText(r.n, tx, fuss - 9);
      c.textAlign = "left"; c.fillStyle = hl("#adb8de", "#525d86"); c.font = "600 13px Text,sans-serif"; c.fillText(i + 1, 3, fuss - 8); c.textAlign = "right"; c.font = "650 " + (w < 460 ? 13.500 : 15) + "px Text,sans-serif"; c.fillStyle = p > 2 ? hl("#43e08b", "#0a7a41") : p < -2 ? hl("#ff7a7c", "#c0282d") : hl("#eef2ff", "#131a38"); c.fillText(d.test ? (x.w >= 9950 ? zahl(x.w / 1000, 1) + "k" : zahl(x.w)) + NB + "$" : pz(x.w / 10 - 100) + (aus ? " \u203a" : ""), w, fuss - 8);
    });
    if (RN.an && dt) d.pop.forEach(function (q) { if (q.t > RN.vor && q.t <= RN.t) RN.pop.push({ id: q.id, p: q.p, a: 0 }); });
    RN.pop = RN.pop.filter(function (q) { q.a += dt || 0; if (q.a > 1.300 || RN.y[q.id] === undefined) return false; var r = d.L.filter(function (x) { return x.id === q.id; })[0]; if (!r) return false; var px2 = Math.max(li + 10, Math.min(w - re - 14, X(rennWert(d, r, RN.t)))); c.globalAlpha = Math.min(1, 2.600 - 2 * q.a); c.font = "750 14px Text,sans-serif"; var frei = RN.re && RN.re[q.id]; c.textAlign = frei ? "right" : "left"; px2 += frei ? -13 : 13; c.strokeStyle = hl("rgba(9,14,38,.9)", "rgba(255,255,255,.95)"); c.lineWidth = 4; c.fillStyle = q.p > 0 ? hl("#43e08b", "#0a7a41") : hl("#ff7a7c", "#c0282d"); var yy = (RN.y[q.id] + 1) * zh - 12 - q.a * 9; c.strokeText(plus(q.p, 2), px2, yy); c.fillText(plus(q.p, 2), px2, yy); c.globalAlpha = 1; return true; }); RN.vor = RN.t;
  }
  function rennZeigen() {
    var el = RN.el; if (!el) return; var d = rennDaten(), s = $("input", el), k = $("[data-rennen=an]", el), t = $(".renntext", el), h = rennText(d); if (s && document.activeElement !== s || RN.an) s.value = Math.round(RN.t * 1000); s.style.setProperty("--p", (RN.t * 100).toFixed(1) + "%"); s.setAttribute("aria-valuetext", rennTag(d, RN.t)); var kn = (RN.an ? '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5 3.500h3.500v13H5zM11.500 3.500H15v13h-3.500z"/></svg>Pause' : '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5.500 3 16.500 10 5.500 17z"/></svg>' + (RN.t > .996 ? "Noch einmal" : RN.t > .004 ? "Weiter" : "Rennen starten")); if (k.innerHTML !== kn) k.innerHTML = kn; if (t.innerHTML !== h && (!RN.an || jetzt() - (RN.tt || 0) > .7)) { RN.tt = jetzt(); t.innerHTML = h; }
  }
  function rennLauf(z) {
    RN.uhr = 0; if (!RN.an || !RN.el || !document.contains(RN.el)) { RN.an = false; return; } var dt = Math.min(.08, RN.letzt ? (z - RN.letzt) / 1000 : .016); RN.letzt = z; RN.t = Math.min(1, RN.t + dt * RN.tempo / (RN.m === "test" ? 30 : 26)); if (RN.t >= 1 && !RN.ende) RN.ende = z; rennMalen(dt); rennZeigen(); if (RN.ende && z - RN.ende > 900) { RN.an = false; RN.ende = 0; rennMalen(null); rennZeigen(); return; } RN.uhr = requestAnimationFrame(rennLauf);
  }
  function rennTu(was, wert) {
    if (was === "an") { if (RN.an) RN.an = false; else { if (RN.t > .996) { RN.t = 0; RN.lo = null; RN.y = {}; } RN.an = true; RN.letzt = 0; RN.ende = 0; RN.vor = RN.t; if (!RN.uhr) RN.uhr = requestAnimationFrame(rennLauf); } }
    else if (was === "tempo") RN.tempo = +wert; else if (was === "m") { RN.m = wert; RN.t = 0; RN.an = false; RN.lo = null; RN.y = {}; RN.pop = []; } else if (was === "t") { RN.t = +wert; RN.vor = RN.t; RN.ende = 0; }
    if (was === "m" || was === "tempo") rennen(RN.el); else { if (!RN.an) rennMalen(null); rennZeigen(); }
  }
  function rennen(el) {
    RN.el = el; var d = rennDaten(), kn = function (n, l, w) { return '<div class="wahl" role="group" aria-label="' + (n === "m" ? "Zeitraum" : "Tempo") + '">' + l.map(function (q) { return '<button type="button" data-rennen="' + n + ":" + q[0] + '" aria-pressed="' + (String(w) === String(q[0])) + '">' + q[1] + "</button>"; }).join("") + "</div>"; };
    el.innerHTML = (hatTest() ? kn("m", [["start", "Seit " + datum(D.reset)], ["test", D.jahre[0] + " bis " + D.jahre[D.jahre.length - 1]]], RN.m) : "") + '<canvas role="img" aria-label="Rennen der Bots, der Stand steht darunter als Text"></canvas><div class="rennpult"><button type="button" class="rennknopf" data-rennen="an"></button><input type="range" min="0" max="1000" step="1" aria-label="Zeitpunkt im Rennen">' + kn("tempo", [[1, "1×"], [2, "2×"], [4, "4×"]], RN.tempo) + '</div><p class="renntext"></p><div class="legende rennleg">' + [["trader", "bekannte Trader"], ["okx", "Bots von OKX"], ["kontrolle", "Münzwurf"], ["halten", "nur " + MK() + " halten"]].map(function (x) { return '<span><i class="li" style="background:' + RF[x[0]] + '"></i>' + x[1] + "</span>"; }).join("") + "</div>" + (d.still.length ? "<p class='klein'>Noch nicht losgelaufen: " + esc(d.still.join(", ")) + ". Diese Bots haben noch nicht gehandelt.</p>" : "");
    if (ruhig && !RN.ruhig) { RN.ruhig = 1; RN.t = 1; } rennMalen(null); rennZeigen(); $("input", el).addEventListener("input", function () { RN.an = false; rennTu("t", this.value / 1000); });
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { if (RN.el === el && !RN.an) rennMalen(null); });
  }
  document.addEventListener("click", function (ev) { var b = ev.target.closest && ev.target.closest("[data-rennen]"); if (!b) return; var q = b.getAttribute("data-rennen").split(":"), n = q.join(":"); rennTu(q[0], q[1]); var f = RN.el && $('[data-rennen="' + n + '"]', RN.el); if (f) f.focus({ preventScroll: true }); });

  var BILD = {
    rennen: rennen,
    gesamt: function (el) { kurve(el, { r: gesamtKurve(), h: 240, start: 1000 * D.bots.length, y: function (v) { return zahl(v); }, wert: function (v) { return usd(v); }, std: 1, text: "Verlauf aller Bots zusammen gegen " + MK() + " halten" }); },
    konto: function (el) { var b = bot(Z.b), H = halteReihe(D.reset), P = b.k.map(function (x) { return [x[0], x[1]]; }); P.push([Math.max(D.kurs_ts, P[P.length - 1][0] + 60), konto(b)]); kurve(el, { r: [{ n: esc(b.n), f: "#ffc531", p: P }, { n: "Nur " + MK() + " halten", f: "#a9b6e4", p: P.map(function (x) { return [x[0], 1000 * bei(H, x[0])]; }) }], h: 220, start: 1000, y: function (v) { return zahl(v); }, wert: function (v) { return usd(v); }, std: 1, text: "Konto von " + b.n + " gegen " + MK() + " halten" }); },
    fng: function (el) { kurve(el, { r: [{ n: "Angst und Gier", f: "#2dd4bf", p: D.welt.fng }], h: 170, min: 0, max: 100, rand: 40, y: function (v) { return zahl(v); }, wert: function (v) { return zahl(v) + " von 100"; }, text: "Angst und Gier in den letzten 30 Tagen" }); },
    oi: function (el) { kurve(el, { r: [{ n: "Offene Positionen", f: "#2dd4bf", p: D.welt.oi.map(function (x) { return [x[0], x[1] / 1000]; }) }], h: 170, rand: 48, y: function (v) { return zahl(v, D.welt.oi[D.welt.oi.length - 1][1] < 3000 ? 2 : 1); }, wert: function (v) { return zahl(v, 2) + " Mrd. $"; }, text: "Offene Positionen bei OKX in den letzten Wochen" }); },
    kerzen: kerzen
  };
  function bilder() { alle("[data-bild]", $("#inhalt")).forEach(function (el) { try { BILD[el.getAttribute("data-bild")](el); } catch (e) { el.textContent = "Dieses Diagramm lässt sich gerade nicht zeichnen."; } }); }

  // ================================================================ Stockwerk 8: das eigene Buero, steht in buero_tafel.js
  TAFEL.buero = { satz: function () { return ""; }, neben: "", inhalt: function () { return ""; } };
  NBBuero.init({ $: $, esc: esc, usd: usd, pz: pz, pct: pct, plus: plus, zahl: zahl, datum: datum, uhr: uhr, tag: tag, farbig: farbig, funke: funke, kurve: kurve, gehe: gehe, breit: breit, kamera: kamera, ET: ET, live: LIVE, konto: konto, holeDaten: holeDaten, D: function () { return D; }, muenze: function () { return MU; },
    faerbe: function (e, f) { e.farbe = f; stil(e); maleWegweiser(); maleAufzug(); if (haus) richteWegweiser(); if (Z.e === e.id) $("#tafel").setAttribute("style", e.css); } });

  // ================================================================ Tafel fuellen und Navigation
  var weg = location.hash.slice(1);                                                   // aktueller Weg, auch wenn sich die Adresse nicht aendern laesst (Vorschau-Fenster)
  function gehe(h) { if (h === weg) return; weg = h; try { history.pushState("", "", h ? "#" + h : location.pathname + location.search); } catch (e) { } zeige(false); }
  function ausAdresse() { return (/[?&]m=(eth|sol)(?:&|$)/.exec(location.search) || [0, "btc"])[1]; }
  function vonAussen() { var h = location.hash.slice(1); if (ausAdresse() !== MU) wechsle(ausAdresse(), true); if (h !== weg) { weg = h; zeige(false); } }
  function aktuell() { var h = weg.split("/"), e = TAFEL[h[0]] ? h[0] : null, r = h.slice(1).join("/"); if (e === "buero") return { e: e, b: NBBuero.gueltig(r) ? r : null }; return { e: e, b: e && h[1] && bot(h[1]) ? h[1] : null }; }
  function fuelle() {
    var e = ET[Z.e] || INFO, P = TAFEL[Z.e], b = Z.b && bot(Z.b), nb = typeof P.neben === "function" ? P.neben() : P.neben, T = $("#tafel"); T.setAttribute("style", e.css); if (Z.e === "buero") return NBBuero.male(Z.b);
    $("#band").innerHTML = '<span class="ziffer" aria-hidden="true">' + e.nr + "</span>" + (b ? '<a class="zurueck" href="#' + Z.e + '">Zurück zu ' + esc(e.name) + "</a>" : "") + '<h2 id="titel" tabindex="-1">' + esc(b ? b.n : e.name) + "</h2>" + (b ? '<p class="satz">' + esc(b.kurz) + '</p><p class="neben">' + (b.g === "okx" ? "Nachgebaut nach dem fertigen Bot von OKX." : b.g === "kontrolle" ? "Ein Bot ohne Plan, als Maßstab für alle anderen." : "Nach öffentlichen Regeln von " + esc(b.von) + ".") + " Konto: " + usd(konto(b)) + ", " + pz(100 * (konto(b) / 1000 - 1)) + " seit " + datum(D.reset) + "</p>" : '<p class="satz" data-lebt="satz">' + P.satz() + '</p><p class="neben">' + nb + "</p>");
    if (UE && !/^(archiv|info|termine)$/.test(Z.e)) $("#band").insertAdjacentHTML("beforeend", muenzFeld());
    $("#inhalt").innerHTML = b ? botDetail(b) : P.inhalt(); bilder();
  }
  function maleAufzug() {
    var k = ETAGEN.map(function (e) { return '<a href="#' + e.id + '" style="' + e.css + '" aria-label="' + (e.nr === "K" ? "Keller" : e.nr + ". Stock") + ": " + esc(e.name) + '" title="' + esc(e.name) + '"' + (Z.e === e.id ? ' aria-current="true"' : "") + ">" + e.nr + "</a>"; }).join(""), zu = '<a class="zumachen" href="#" aria-label="Schließen, zurück zum Haus" title="Zurück zum Haus">' + KREUZ + "</a>";
    alle(".aufzug").forEach(function (n) { n.innerHTML = k + zu; });
  }
  var opener = null;
  function zeige(sofort) {
    var a = aktuell(), alt = Z.e, altb = Z.b, T = $("#tafel"), R = $("#rolle"), war = !!alt; Z.e = a.e; Z.b = a.b; if (alt === "buero" && a.e !== alt) NBBuero.zu();
    if (a.e) {
      if (!war) { opener = document.activeElement; if (!breit()) scrollTo(0, 0); }
      if (a.e !== alt) { Z.mehr = 12; } fuelle(); maleAufzug(); T.hidden = false; document.body.classList.add("offen"); if (a.e !== alt || a.b !== altb) R.scrollTop = war && !breit() && R.scrollTop > innerHeight * .33 ? Math.round(innerHeight * .33) : 0; $("#start").setAttribute("inert", "");
      if (a.e !== alt || a.b !== altb) { var ti = $("#titel"); if (ti && !sofort) ti.focus({ preventScroll: true }); }
      if ((weg === "bots/rennen" || weg === "bots/pokale") && $("#" + weg.slice(5))) { var wohin = weg, zumRennen = function () { var r = $("#" + wohin.slice(5)); if (r && weg === wohin) R.scrollTop += r.getBoundingClientRect().top - R.getBoundingClientRect().top - (breit() ? 24 : 96); }; zumRennen(); setTimeout(zumRennen, 60); }
    } else { T.hidden = true; document.body.classList.remove("offen"); $("#start").removeAttribute("inert"); schild(null); if (war) { maleStart(); maleWegweiser(); } if (war && opener && opener.focus && document.contains(opener)) opener.focus({ preventScroll: true }); }
    if (window.NBKI) NBKI.ort(); titel(); kamera(sofort); pausePruefen(); if (haus && a.e) schild(a.e === "trades" ? a.b : null);
  }
  function titel() { document.title = (Z.e === "buero" ? NBBuero.titel() + ", " : Z.b ? bot(Z.b).n + ", " : Z.e ? (ET[Z.e] || INFO).name + ", " : "") + (Z.e === "buero" || MU === "btc" ? "" : MN() + ", ") + "NecroBull Newszentrale"; }
  function setze(k, v) { Z[k] = k === "mehr" || k === "archiv" ? Number(v) : v; var y = $("#rolle").scrollTop; fuelle(); $("#rolle").scrollTop = y; var b = $('[data-setz="' + k + ":" + v + '"]'); if (b) b.focus({ preventScroll: true }); }

  // ================================================================ Haus (3D)
  var haus = false, vorspann = false;
  function flaeche() {
    var w = innerWidth, h = $("#haus").clientHeight; if (Z.e) { if (breit()) { var pw = $("#tafel").offsetWidth; return { x: 20, y: 60, w: w - pw - 104, h: h - 120, u: h - 6 }; } return { x: 0, y: 6, w: w, h: h * .33 - 14 }; }
    var r = $("#platz").getBoundingClientRect(); return { x: r.left, y: r.top + (breit() ? 0 : scrollY), w: r.width, h: r.height };
  }
  function kamera(sofort) { if (!haus || vorspann) return; if (Z.e === "info") Haus.geheZu(breit() ? null : "logo", flaeche(), sofort); else Haus.geheZu(ET[Z.e] ? Z.e : null, flaeche(), sofort); }
  function pausePruefen() { if (haus) Haus.pause(!!Z.e && !breit() && !$("#tafel").classList.contains("zimmer") && $("#rolle").scrollTop > innerHeight * .3 || !Z.e && !breit() && scrollY > innerHeight * .95); }
  var hatSchild = null; function schild(id) { hatSchild = id; var s = $("#schild"); if (!id) { s.hidden = true; return; } s.textContent = bot(id).n; s.hidden = false; setzeSchild(); }
  function setzeSchild() { if (!hatSchild) return; var o = Haus.ortAgent(hatSchild), s = $("#schild"); if (!o) return; s.style.transform = "translate(" + Math.max(4, o.x - s.offsetWidth / 2).toFixed(1) + "px," + Math.max(4, o.y - s.offsetHeight).toFixed(1) + "px)"; }
  function richteWegweiser() { if (Z.e || !breit() || vorspann) return; var b = $("#wegweiser").getBoundingClientRect(), top = b.top, left = b.left, eh = Haus.ort("chart").h; $("#wegweiser").className = eh < 62 ? "knapp" : eh < 79 ? "eng" : ""; alle("#wegweiser li").forEach(function (li) { var o = Haus.ort(li.getAttribute("data-e")); li.style.transform = "translateY(" + (o.y - top).toFixed(1) + "px)"; li.style.setProperty("--lx", (o.x - left).toFixed(1) + "px"); }); }
  function kalender() { var n = jetzt(), p = dat(n, { year: "numeric", month: "numeric", day: "numeric" }).split("."), m = +p[1] - 1, j = +p[2]; return { jahr: j, monat: m, name: dat(n, { month: "long", year: "numeric" }), heute: +p[0], termine: grosse().map(function (x) { return dat(x.t, { year: "numeric", month: "numeric", day: "numeric" }).split("."); }).filter(function (q) { return +q[1] - 1 === m && +q[2] === j; }).map(function (q) { return +q[0]; }) }; }
  function hausDaten() {
    var o = offene(), r = Math.abs(o.reduce(function (a, x) { return a + x.risiko; }, 0)), echte = D.bots.filter(function (b) { return b.g !== "kontrolle"; }).sort(function (a, b) { return aktiv(b) - aktiv(a) || konto(b) - konto(a); });
    return { werte: schilder(), pokale: pokale().filter(function (m) { return !m.offen; }).length, podest: echte.slice(0, 3).map(function (b) { return b.n.replace(/ \(.*/, ""); }), chart: D.k4, ticker: news().slice(0, 3).map(function (n) { return n.ti; }).join("  +++  ") || "Gerade keine neuen Meldungen", kalender: kalender(), ki: !!D.ki, bulle: 100 * (D.bots.reduce(function (a, b) { return a + b.eq; }, 0) / (D.regel.start * D.bots.length) - 1), ampel: stimmen().ampel, zeiger: Math.min(1, r / (D.bots.length * D.regel.start * D.regel.risiko / 100)), bots: D.bots.map(function (b) { return { id: b.id, r: b.off.length ? b.off[0].d : null }; }) };
  }
  function baueHaus() {
    var c = $("#haus"); try { if (!window.WebGL2RenderingContext || window.NB_OHNE3D) throw 0; } catch (e) { return ohne(); }
    try { if (!Haus.start({ canvas: c, ruhig: ruhig, etagen: ETAGEN.map(function (e) { return { id: e.id, nr: e.nr, name: e.name, wert: schilder()[e.id], farbe: e.farbe }; }), daten: hausDaten(), takt: NBLeben.takt, dazu: NBLeben.dazu, nachBild: function () { if (himmel && !hoehe0 && !Z.e && !vorspann && Haus.fahrt() >= 1) himmel.male(); if (!vorspann && mitVorspann && Haus.fahrt() > .8) textZeigen(); richteWegweiser(); setzeSchild(); } })) return ohne(); } catch (e) { if (window.console) console.error(e); return ohne(); }
    haus = true; NBLeben.start(Haus.innen(), { ruhig: ruhig, neu: function () { Haus.daten(hausDaten()); } }); try { NBBuero.start3d(); } catch (e) { if (window.console) console.error(e); }          // geht im Buero etwas schief, steht das Haus trotzdem
    if (mitVorspann && !Z.e && !document.hidden) {
      vorspann = true; Haus.geheZu("logo", { x: 0, y: 0, w: innerWidth, h: innerHeight }, true); var zu = function (kurz) { if (!vorspann) return; vorspann = false; Haus.geheZu(Z.e || null, flaeche(), false, kurz === 1 ? 700 : 2100); ["pointerdown", "keydown", "wheel"].forEach(function (n) { removeEventListener(n, eilig); }); }, eilig = function () { zu(1); }; ["pointerdown", "keydown", "wheel"].forEach(function (n) { addEventListener(n, eilig); }); setTimeout(zu, 1100);
    } else { textZeigen(); kamera(true); }
    Haus.einzel(.02, 1); document.body.classList.add("bereit"); if (ruhig) { Haus.pause(true); } Haus.lauf(); lebe(); if (Z.e === "trades" && Z.b) schild(Z.b);
  }
  // Himmel wie draussen, Wetter vor dem Haus und Figuren, die erzaehlen, was gerade los ist
  var himmel = null, rede = null, hoehe0 = 0, turm0 = null;
  function lebe() {
    if (himmel || !window.NBHimmel) return; var c = $("#haus"), h = document.createElement("div"), d = document.createElement("canvas"); c.parentNode.insertBefore(h, c); c.parentNode.insertBefore(d, c.nextSibling); var frei = function () { return !Z.e && !vorspann && Haus.fahrt() >= 1; };
    himmel = NBHimmel.hinter(h, { masse: function (w, hh) { if (frei() || !turm0) { hoehe0 = frei() ? Haus.boden() : 0; turm0 = Haus.turm(); } var t = turm0; return { hz: hoehe0 || hh * .9, licht: breit() ? [Math.max(.3, (t.x0 - 46) / w), .15] : [.71, Math.max(.1, (t.y0 - 42) / hh)], r: breit() ? 19 : 13, wolken: .42 }; } });
    NBHimmel.davor(d, { zu: function () { return !!Z.e || !breit() && scrollY > innerHeight * .8; } }); NBHimmel.wache(function () { return !Z.e && !(window.NBKI && NBKI.offen && NBKI.offen()); });
    rede = NBHimmel.reden({ nach: d, start: mitVorspann ? 5200 : 2600, start_: setTimeout(function () { partyZeit(); setInterval(partyZeit, 45000); }, mitVorspann ? 7000 : 4500), ort: function (k) { if (k !== "bulle") return Haus.figur(k); var p = Haus.bulleOrt(); return p && { x: p.x, y: p.y, seite: 1 }; }, redet: function (k) { Haus.redet(k === "bulle" ? null : k); }, saetze: redeSaetze, zu: function () { return !!Z.e || vorspann || !breit() && scrollY > innerHeight * .4; }, rahmen: function () { var f = flaeche(); return { x: f.x, w: f.w, oben: 8 }; } });
  }
  function redeSaetze() {
    var L = [], o = offene(), n = neu24(), t = grosse()[0], q = geschlossen()[0], s = stimmen(), a, gr = NBHimmel.gruss(), geld = function (v) { return usd(Math.abs(v), Math.abs(v) < 10 ? 2 : 0); };
    if (NBLeben.laeuft()) return [["b" + (a = NBLeben.gewinn(geschlossen())).bot.id, "Juhu! " + plus(a.p, 2) + " mit einem Trade!", "#trades/" + a.bot.id]]; if (gr) L.push(["bots5", gr]); NBLeben.saetze((o.filter(function (x) { return x.d; })[0] || { bot: {} }).bot.id).forEach(function (x) { L.push(x); }); if (n[0]) L.push(["news1", NBHimmel.kurz((n.filter(function (x) { return x.w; })[0] || n[0]).ti), "#news"]); a = o.filter(function (x) { return x.d; }); if (a.length && a[0].p > .5) L.push(["b" + a[0].bot.id, "Mein Trade liegt " + geld(a[0].p) + " im Plus.", "#trades/" + a[0].bot.id]);
    L.push(["chart1", MN() + " steht bei " + pr(px()) + ". In 24 Stunden " + pz(chg()) + ".", "#chart"]); if (t) L.push(["termine1", t.ti + ": " + tag(t.t) + " um " + uhr(t.t) + ".", "#termine"]); if (q && jetzt() - q.ta < 86400) L.push(["b" + q.bot.id, "Ich habe " + seit(q.ta) + " einen Trade mit " + geld(q.p) + (q.p < 0 ? " Verlust" : " Gewinn") + " beendet.", "#trades/" + q.bot.id]);
    if (a.length > 1 && a[a.length - 1].p < -.5) { var v = a[a.length - 1]; L.push(["b" + v.bot.id, "Mein Trade liegt " + geld(v.p) + " im Minus." + (v.s ? " Bei " + pr(v.s) + " steige ich aus." : ""), "#trades/" + v.bot.id]); }
    var r = a.slice().sort(function (x, y) { return y.t - x.t; })[0]; if (r && jetzt() - r.t < 86400) L.push(["b" + r.bot.id, "Ich bin " + seit(r.t) + " bei " + pr(r.e) + (r.d > 0 ? " eingestiegen und setze auf steigende Kurse." : " eingestiegen und setze auf fallende Kurse."), "#trades/" + r.bot.id]);
    if (s.alle.length) L.push(["welt1", s.fuer.length + " Zeichen sprechen gerade für " + MN() + ", " + s.gegen.length + " dagegen.", "#welt"]); var pk = pokale(), p0 = pk[0], p1 = pk[1]; if (p1 && +dat(jetzt(), { day: "numeric" }).replace(/\D/g, "") < 6) L.splice(gr ? 1 : 0, 0, ["bots5", "Der Pokal für " + p1.name + " geht an " + p1.l[0].n + "!", "#bots/pokale"]); else if (p0 && p0.offen) L.push(["bots4", "Beim Pokal für " + p0.name + " liegt gerade " + p0.l[0].n + " vorn.", "#bots/pokale"]);
    var w = NBHimmel.gerade(); if (w) L.push(["welt3", w]); L.push(["ich", NBBuero.rede(), "#buero"]); return L;
  }
  // ================================================================ Der Bulle auf dem Dach und die Party im 1. Stock (leben.js)
  function bulleTipp() { var plus_ = Haus.bulle(), r = gesamt().pc; if (plus_ === null) return; if (window.NBKlang) NBKlang.ton("schnauben"); if (rede && rede.sag) rede.sag(["bulle", (plus_ ? "Muh! Die Bots stehen bei " : "Schnaub! Die Bots stehen bei ") + pz(r) + ". Darum leuchte ich " + (plus_ ? "grün." : "rot."), "#bots"]); }
  function feiern(t, selbst) { if (!t || !haus || !NBLeben.feiere(t.bot.id)) return; if (selbst && window.NBKlang) NBKlang.ton("party"); setTimeout(function () { if (rede && rede.sag && NBLeben.laeuft()) rede.sag(["b" + t.bot.id, "Juhu! " + plus(t.p, 2) + " mit einem Trade!", "#trades/" + t.bot.id]); }, 900); }
  function partyZeit() {                                                                  // jeder gute Trade wird auf jedem Geraet einmal gefeiert
    var t = NBLeben.gewinn(geschlossen(), jetzt()), g; if (!t || !haus || ruhig || document.hidden || Z.e && Z.e !== "trades") return; try { g = JSON.parse(localStorage.getItem("nb_party") || "{}") || {}; } catch (e) { g = {}; } if ((g[MU] || 0) >= t.ta) return; g[MU] = t.ta; try { localStorage.setItem("nb_party", JSON.stringify(g)); } catch (e) { } feiern(t);
  }
  function textZeigen() { mitVorspann = false; document.body.classList.remove("vorspann"); }
  function ohne() { textZeigen(); document.body.classList.add("ohne3d"); $("#wegweiser").classList.add("nur"); }

  // ================================================================ Bedienung
  function setzeGroesse() { alle("#wichtig li").forEach(function (x) { x.hidden = false; }); passe(); if (haus) { Haus.groesse(); kamera(true); if (himmel) { hoehe0 = 0; himmel.male(); } } if (Z.e) bilder(); pausePruefen(); }
  var rt; addEventListener("resize", function () { clearTimeout(rt); rt = setTimeout(setzeGroesse, 120); });
  addEventListener("hashchange", vonAussen); addEventListener("popstate", vonAussen);
  document.addEventListener("click", function (ev) {
    if (ev.target.closest && ev.target.closest("[data-party]")) { var pt = NBLeben.gewinn(geschlossen()); if (Z.e !== "trades" || Z.b) { ev.preventDefault(); gehe("trades"); } else ev.preventDefault(); if (!breit()) { scrollTo({ top: 0, behavior: "smooth" }); $("#rolle").scrollTo({ top: 0, behavior: "smooth" }); } setTimeout(function () { feiern(pt, 1); }, 500); if (window.NBKlang) NBKlang.ton("party"); return; }
    var a = ev.target.closest && ev.target.closest("a[href^='#']"); if (a && !ev.metaKey && !ev.ctrlKey && !ev.shiftKey) { ev.preventDefault(); gehe(a.getAttribute("href").slice(1)); return; }
    var mz = ev.target.closest && ev.target.closest("[data-muenze]"); if (mz) { var mzu = mz.getAttribute("data-zu"); if (mzu) gehe(mzu); wechsle(mz.getAttribute("data-muenze")); return; }
    var s = ev.target.closest && ev.target.closest("[data-setz]"); if (s) { var q = s.getAttribute("data-setz").split(":"); setze(q[0], q[1]); return; }
    if (haus && (ev.target.id === "haus" || ev.target.id === "frei" || ev.target.id === "tafel" || ev.target.id === "start" || ev.target.id === "platz")) klickHaus(ev);
  });
  function heim() { gehe(""); }
  function klickHaus(ev) {
    var id = Haus.treffer(ev.clientX, ev.clientY); if (vorspann) return; if (id === "bulle") { bulleTipp(); return; } if (id === "dach" && !Z.e && D.ki && window.NBKI) { NBKI.auf(); return; } if (!id || id === "dach") { if (Z.e && breit() && !id) heim(); return; }
    if (id === "trades" && Z.e === "trades") { var b = Haus.agentBei(ev.clientX, ev.clientY, id); if (b) { gehe("trades/" + b); return; } }
    if (id === "buero" && Z.e === id && NBBuero.tipp(ev.clientX, ev.clientY)) return; if (id !== Z.e || Z.b) gehe(id);
  }
  addEventListener("pointermove", function (ev) {
    if (!haus || ev.pointerType === "touch") return; var z = ev.target, im = z.id === "haus" || z.id === "start" || z.id === "platz" || z.id === "frei"; if (!Z.e && breit()) Haus.maus(ev.clientX / innerWidth * 2 - 1, 1 - ev.clientY / innerHeight * 2); else Haus.maus(0, 0);
    var id = im && !vorspann ? Haus.treffer(ev.clientX, ev.clientY) : null, li = z.closest && z.closest("#wegweiser li"); var dach = id === "bulle" || id === "dach" && !Z.e && !!D.ki; if (id === "dach" || id === "bulle") id = null; if (li) id = li.getAttribute("data-e"); Haus.hover(id); $("#haus").style.cursor = document.body.style.cursor = (id || dach) && im && (Z.e !== "buero" || id !== Z.e || NBBuero.unter(ev.clientX, ev.clientY)) ? "pointer" : ""; alle("#wegweiser li").forEach(function (l) { l.firstChild.classList.toggle("an", l.getAttribute("data-e") === id); });
    if (Z.e === "trades") { var b = im && id === "trades" ? Haus.agentBei(ev.clientX, ev.clientY, "trades") : null, tr = z.closest && z.closest('#inhalt a[href^="#trades/"]'); if (tr) b = tr.getAttribute("href").split("/")[1]; b = b || Z.b; if (b !== hatSchild) schild(b); }
  }, { passive: true });
  addEventListener("keydown", function (ev) {
    if (ev.metaKey || ev.ctrlKey || ev.altKey || /INPUT|TEXTAREA|SELECT/.test((ev.target || {}).tagName || "")) return;
    if (ev.key === "Escape" && Z.e) { if (Z.b) gehe(Z.e); else heim(); } else if (/^[0-8]$/.test(ev.key)) gehe(ETAGEN[+ev.key].id);
  });
  $("#rolle").addEventListener("scroll", pausePruefen, { passive: true }); addEventListener("scroll", pausePruefen, { passive: true });

  // Umschalter: kurz abheben, dann zur Aktien-Zentrale. Auf dem Mac (Datei) liegt die Aktien-Seite nur online.
  alle("#wechsel a").forEach(function (a) {
    if (!a.hasAttribute("aria-current") && !/^https?:$/.test(location.protocol)) a.href = "https://onxy-devin.github.io/necrobull/" + a.getAttribute("href").replace("./", "");
    a.addEventListener("click", function (ev) { if (a.hasAttribute("aria-current")) { ev.preventDefault(); gehe(""); return; } if (ruhig || ev.metaKey || ev.ctrlKey || ev.shiftKey || !/^https?:$/.test(location.protocol)) return; ev.preventDefault(); document.body.classList.add("abflug"); setTimeout(function () { location.href = a.href; }, 420); });
  });
  addEventListener("pageshow", function () { document.body.classList.remove("abflug"); });
  if (/^https?:$/.test(location.protocol)) setTimeout(function () { var l = document.createElement("link"); l.rel = "prefetch"; l.href = "aktien.html"; document.head.appendChild(l); }, 6000);

  // ================================================================ Aktuell halten
  function neuMalen(mitHaus) { if (window.NBKI) NBKI.pruefe(); maleStart(); maleWegweiser(); maleStand(); if (Z.e === "buero") NBBuero.frisch(); else if (Z.e) { var R = $("#rolle"), y = R.scrollTop; if (!$("#inhalt").contains(document.activeElement)) { fuelle(); R.scrollTop = y; } } if (haus && mitHaus) { Haus.daten(hausDaten()); richteWegweiser(); } }
  // Neu laden, ohne dass man seine Stelle verliert
  var aktion = 0, geladen = jetzt(); ["pointerdown", "wheel", "keydown", "touchmove"].forEach(function (n) { addEventListener(n, function () { aktion = jetzt(); }, { passive: true }); });
  function neuLaden() { try { sessionStorage.setItem("nb_stand", JSON.stringify({ y: $("#rolle").scrollTop, z: Z, h: weg, t: jetzt() })); } catch (e) { } location.reload(); }
  function wieVorher() { try { var a = JSON.parse(sessionStorage.getItem("nb_stand") || "null"); sessionStorage.removeItem("nb_stand"); if (!a || jetzt() - a.t > 60 || a.h !== weg) return 0; ["konten", "chart", "news", "zu", "mehr", "archiv"].forEach(function (k) { if (a.z[k] !== undefined) Z[k] = a.z[k]; }); return a.y || 0; } catch (e) { return 0; } }
  function pfad(n) { return location.pathname.replace(/[^\/]*$/, "") + n + "?t=" + Math.floor(jetzt() / 60); }
  function holeDaten(m) { return fetch(pfad(m === "btc" ? "daten.json" : "daten-" + m + ".json"), { cache: "no-store" }).then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (N) { if (!N || !N.bots || welche(N) !== m) throw 0; return N; }); }
  function welche(N) { return N.muenze ? N.muenze.id : "btc"; }
  function ueberblick() { fetch(pfad("muenzen.json"), { cache: "no-store" }).then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (j) { if (!j.m || !(j.m.eth || j.m.sol)) return; var neu = !UE; UE = j.m; maleMuenzen(); if (neu) { if (Z.e) { if (!$("#inhalt").contains(document.activeElement)) fuelle(); } else maleStart(); passe(); if (window.NBKI) NBKI.ort(); } }).catch(function () { }); }
  // Umschalten: Daten der anderen Muenze holen, Live-Kurs umhaengen, alles neu malen. Das Stockwerk bleibt offen, so kann man die Bots direkt vergleichen.
  function wechsle(m, still) {
    if (!MUENZEN[m]) return; if (m === MU) { wahlNr++; laedt = null; maleMuenzen(); wartet(false); return; } var nr = ++wahlNr; laedt = m; fehlt = null; maleMuenzen();
    (m === "btc" ? Promise.resolve(BTC) : holeDaten(m)).then(function (N) { if (nr === wahlNr) setzeMuenze(m, N, still); }).catch(function () {
      if (nr !== wahlNr) return; laedt = null; fehlt = m; if (!UE) UE = {}; maleMuenzen(); wartet(false); setTimeout(function () { if (fehlt === m) { fehlt = null; maleMuenzen(); } }, 7000);
    });
  }
  function wartet(an) { document.body.classList.toggle("wartet", an); }
  function setzeMuenze(m, N, still) {
    if (MU === "btc") BTC = D; if (!N.archiv || !N.archiv.length) N.archiv = BTC.archiv; MU = m; laedt = null; D = window.D = N; LIVE.px = null; LIVE.t = 0; LIVE.an = false; LIVE.o24 = LIVE.h24 = LIVE.l24 = null; letzterPreis = 0; if (rede) rede.neu();
    var alt = ws; ws = null; versuch = 0; clearInterval(ping); if (alt) try { alt.close(); } catch (e) { } verbinde();
    RN.d = null; RN.m = "start"; RN.t = ruhig ? 1 : 0; RN.an = false; RN.lo = null; RN.y = {}; RN.pop = []; if (!hatTest()) Z.konten = "start"; Z.mehr = 12;
    if (!still) try { history.pushState("", "", location.pathname + (m === "btc" ? location.search.replace(/([?&])m=(eth|sol)(&|$)/, function (x, a, b, c) { return c ? a : ""; }) : "?m=" + m) + (weg ? "#" + weg : "")); } catch (e) { }
    var f = document.activeElement, war = f && f.getAttribute && f.getAttribute("data-muenze"), imBand = $("#band").contains(f); neuMalen(true); maleMuenzen(); titel(); wartet(false);
    if (war) { var b = $((imBand ? "#band" : "#preis") + ' [data-muenze="' + m + '"]'); if (b) b.focus({ preventScroll: true }); } if (window.NBKI) NBKI.ort(); if (m === "btc") frage();
  }
  function uebernimm(N) {
    if (!N || !N.bots || welche(N) !== MU || !(N.ts > D.ts)) return; if (MU !== "btc") N.archiv = BTC.archiv; else BTC = N;
    if (N.bau && D.bau && N.bau !== D.bau) { var l = 0; try { l = +sessionStorage.getItem("nb_neu") || 0; sessionStorage.setItem("nb_neu", jetzt()); } catch (e) { } if (jetzt() - l > 900) { neuLaden(); return; } }      // neue Fassung der Seite, hoechstens alle 15 Minuten
    D = window.D = N; neuMalen(true); setTimeout(partyZeit, 1500);
  }
  function frage() {
    if (document.hidden) return; var m = MU; ueberblick();
    holeDaten(m).then(uebernimm).catch(function () { if (m !== "btc" || MU !== "btc") return; return fetch(location.href.split("#")[0], { cache: "no-store" }).then(function (r) { return r.text(); }).then(function (t) { var i = t.indexOf("var D="), j = t.indexOf(";\n<\/script>", i); if (i > 0 && j > i) uebernimm(JSON.parse(t.slice(i + 6, j))); }).catch(function () { }); });
  }
  if (location.protocol === "http:" || location.protocol === "https:") { setInterval(frage, 60000); document.addEventListener("visibilitychange", function () { if (!document.hidden) { frage(); verbinde(); } }); } else if (/^(file|app):$/.test(location.protocol)) setInterval(function () { if (jetzt() - geladen > 300 && jetzt() - aktion > 45) neuLaden(); }, 15000);

  var ws = null, versuch = 0, ping = 0, letzterPreis = 0, WS = ["wss://ws.okx.com:8443/ws/v5/public", "wss://wseea.okx.com:8443/ws/v5/public"];
  function verbinde() {                                                                // Live-Kurs von OKX, oeffentlich und ohne Schluessel
    if (ws || document.hidden || !window.WebSocket) return; var s, inst = MK() + "-USDT"; try { s = ws = new WebSocket((window.NB_WS || WS)[versuch % (window.NB_WS || WS).length]); } catch (e) { ws = null; return; } versuch++;
    s.onopen = function () { s.send(JSON.stringify({ op: "subscribe", args: [{ channel: "tickers", instId: inst }] })); clearInterval(ping); ping = setInterval(function () { if (s.readyState === 1) { if (document.hidden || jetzt() - LIVE.t > 45 && LIVE.t) s.close(); else s.send("ping"); } }, 20000); };
    s.onmessage = function (m) { if (m.data === "pong") return; try { var j = JSON.parse(m.data), d = j.data[0], p = +d.last; if (ws !== s || j.arg && j.arg.instId !== inst) return; if (!(p > 0) || Math.abs(p / D.px - 1) > .35) return; versuch = 0; LIVE.px = p; LIVE.t = +d.ts / 1000 || jetzt(); LIVE.o24 = +d.open24h || null; LIVE.h24 = +d.high24h || null; LIVE.l24 = +d.low24h || null; if (!LIVE.an) { LIVE.an = true; takt(); } } catch (e) { } };
    s.onclose = s.onerror = function () { if (ws !== s) return; ws = null; LIVE.an = false; clearInterval(ping); if (versuch < 12) setTimeout(verbinde, Math.min(60000, 2000 * versuch * versuch)); };
  }
  var letztesSchild = 0, letztesBild = 0;
  function takt() {
    maleStand(); if (document.hidden) return; var P = px(); if (P === letzterPreis) return; letzterPreis = P;
    if (!Z.e) { var f = document.activeElement; if (!$("#links").contains(f) || f.closest(".muenzen")) maleStart(); } else alle("[data-lebt]", $("#tafel")).forEach(function (el) { if (el.contains(document.activeElement)) return; var h = LEBT[el.getAttribute("data-lebt")](); if (el.innerHTML !== h) el.innerHTML = h; });
    if (Z.e === "chart" && Date.now() - letztesBild > 5000) { var kb = $('[data-bild="kerzen"]'); if (kb && !kb.matches(":hover")) { letztesBild = Date.now(); kerzen(kb); } }
    if (haus && Date.now() - letztesSchild > (breit() ? 8000 : 20000)) { letztesSchild = Date.now(); var s = schilder(); Haus.daten({ werte: { chart: s.chart, bots: s.bots, risiko: s.risiko } }); }
  }
  setInterval(takt, 2000);

  // ================================================================ Start
  var mitVorspann = false; try { mitVorspann = !sessionStorage.getItem("nb_vorspann") && !ruhig && !aktuell().e && !!window.WebGL2RenderingContext; sessionStorage.setItem("nb_vorspann", "1"); } catch (e) { } if (mitVorspann) document.body.classList.add("vorspann"); setTimeout(textZeigen, 9000);
  Z.e = null; maleStart(); maleWegweiser(); maleStand(); maleAufzug(); if (aktuell().e) { var stelle = wieVorher(); zeige(true); if (stelle) $("#rolle").scrollTop = stelle; }
  var F = document.fonts && document.fonts.load ? Promise.all([document.fonts.load("800 20px Tafel", "Ab1"), document.fonts.load("700 20px Tafel", "Ab1"), document.fonts.load("500 16px Text", "Ab1")]) : Promise.resolve(); var los = 0, starte = function () { if (los++) return; baueHaus(); if (Z.e) bilder(); }; F.then(starte, starte); setTimeout(starte, 2500);
  var gewollt = ausAdresse(); if (/^https?:$/.test(location.protocol)) { if (gewollt !== "btc") { wartet(true); wechsle(gewollt, true); setTimeout(function () { wartet(false); }, 6000); } ueberblick(); }
  verbinde(); window.NB = { mz: function () { return { id: MU, k: MK(), n: MN() }; }, muenzen: MUENZEN, ueber: function () { return UE; }, wechsle: wechsle, daten: holeDaten, pr: pr, D: function () { return D; }, Z: Z, live: LIVE, takt: takt, uebernimm: uebernimm, offene: offene, gesamt: gesamt, bot: bot, esc: esc, ET: ET };
})();
