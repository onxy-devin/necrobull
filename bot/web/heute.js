/* NecroBull: Startseite "Heute". Die Zahlen kommen fertig aus heute.json (bot/heute.py), das Bergwetter direkt von Open-Meteo.
   Watchlist, Abstimmung und Reisekasse liest die Seite aus diesem Browser, sie gehen nirgendwo hin. */
(function () {
  "use strict";
  var $ = function (s) { return document.querySelector(s); }, NB = "\u00a0", MON = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split(" "), TAG = "Sonntag Montag Dienstag Mittwoch Donnerstag Freitag Samstag".split(" ");
  var W = null, A = null, TOR = window.NB_HELL ? "tag" : "nacht", ORTE = [["meran", "Meran", 46.671, 11.16, 325], ["groeden", "Gröden", 46.574, 11.672, 1428], ["dreizinnen", "Toblach", 46.735, 12.221, 1256]];
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function zahl(v, n) { return Number(v).toLocaleString("de-DE", { minimumFractionDigits: n || 0, maximumFractionDigits: n || 0 }); }
  function pz(v, n) { n = n === undefined ? 1 : n; var r = Number(Math.abs(v).toFixed(n)); return (r === 0 ? "" : v > 0 ? "+" : "\u2212") + zahl(Math.abs(v), n) + NB + "%"; }
  function grad(v) { v = Math.round(v); return (v < 0 ? "\u2212" : "") + Math.abs(v) + "°"; }
  function kurs(v) { return zahl(v, v < 10 ? 2 : v < 1000 ? 1 : 0) + NB + "$"; }
  function lies(k) { try { return JSON.parse(localStorage.getItem(k)); } catch (e) { return null; } }
  function aend(v) { return '<em class="' + (Math.abs(v) < .05 ? "leise" : v > 0 ? "gut" : "schlecht") + '">' + pz(v) + "</em>"; }

  // ================================================================ Eigenes aus diesem Browser
  function watchlist() {
    var g = lies("nb_aktien"), l = g && Array.isArray(g.merk) ? g.merk : []; if (!l.length || !A) return null; var ix = {}, s = {}; A.sp.forEach(function (k, i) { ix[k] = i; }); A.w[ix.s].forEach(function (x, i) { s[x] = i; });
    var r = l.map(function (m) { var i = s[m.s]; return i === undefined || A.w[ix.r5][i] === null ? null : { s: m.s, n: A.w[ix.n][i], r: 100 * A.w[ix.r5][i], nz: A.w[ix.nz][i] }; }).filter(Boolean).sort(function (a, b) { return b.r - a.r; }); if (!r.length) return null;
    var o = [["aktien.html#liste", r.length > 1 ? "Deine Watchlist: " + r[0].n + " " + pz(r[0].r) : "Deine Watchlist: " + r[0].n, r.length > 1 ? "Am stärksten in den letzten fünf Handelstagen. Am schwächsten war " + r[r.length - 1].n + " mit " + pz(r[r.length - 1].r) + "." : pz(r[0].r) + " in den letzten fünf Handelstagen.", 1]], j = Date.now() / 1000, z = r.filter(function (x) { return x.nz > j && x.nz < j + 14 * 86400; }).sort(function (a, b) { return a.nz - b.nz; })[0];
    if (z) { var d = new Date(z.nz * 1000); o.push(["aktien.html#termine", "Bald neue Zahlen: " + z.n, TAG[d.getDay()] + ", " + d.getDate() + ". " + MON[d.getMonth()] + ". Rund um den Termin schwankt der Kurs oft stark.", 1]); } return o;
  }
  function abstimmung() {
    var g = lies("nb_wahl"), w = g && Array.isArray(g.l) && g.l[g.an | 0]; if (!w || !Array.isArray(w.h) || !w.h.length) return null; var st = (w.s || []).filter(function (s) { return Object.keys(s.p || {}).length; }), b = null;
    w.h.forEach(function (x) { var l = st.map(function (s) { return s.p[x.t + x.i] || 0; }).filter(Boolean), m = l.length ? l.reduce(function (a, c) { return a + c; }, 0) / l.length : 0; if (m && (!b || m > b.m || m === b.m && l.length > b.z)) b = { n: x.n, m: m, z: l.length }; });
    return ["reisen.html#merkliste/abstimmung", b ? "Vorn liegt " + b.n : "Abstimmung: " + w.n, b ? zahl(b.m, 1) + " von 5 Sternen, " + (st.length === 1 ? "eine Person hat" : st.length + " Personen haben") + " abgestimmt." : (w.h.length === 1 ? "Ein Haus wartet" : w.h.length + " Häuser warten") + " auf eure Sterne.", 1];
  }
  function kasse() {
    var g = lies("nb_kasse"), k = g && Array.isArray(g.l) && g.l[g.an | 0]; if (!k || !Array.isArray(k.posten) || !k.posten.length) return null; var s = k.posten.reduce(function (a, p) { return a + (p.c || 0); }, 0) / 100; return ["reisen.html#kasse", "Reisekasse: " + k.n, zahl(s, s % 1 ? 2 : 0) + NB + "€ ausgegeben, " + k.leute.length + " Leute dabei.", 1];
  }

  // ================================================================ Bergwetter in Suedtirol
  var HIM = [[0, "Sonne"], [2, "Etwas Wolken"], [3, "Wolken"], [48, "Nebel"], [57, "Nieselregen"], [67, "Regen"], [77, "Schnee"], [82, "Schauer"], [86, "Schneeschauer"], [99, "Gewitter"]];
  function himmel(c) { for (var i = 0; i < HIM.length; i++) if (c <= HIM[i][0]) return HIM[i][1]; return "Gewitter"; }
  function holeWetter() {
    var f = function (i) { return ORTE.map(function (o) { return o[i]; }).join(","); }; return fetch("https://api.open-meteo.com/v1/forecast?latitude=" + f(2) + "&longitude=" + f(3) + "&elevation=" + f(4) + "&daily=weather_code,temperature_2m_max,precipitation_sum,sunshine_duration&forecast_days=7&timezone=Europe%2FBerlin").then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (j) { j = Array.isArray(j) ? j : [j]; if (!j[0].daily) return; W = j; male(); }).catch(function () { });
  }
  function besterTag() {                                                                  // der Tag mit wenig Niederschlag und viel Sonne, im Mittel der drei Orte
    if (!W || W.length < 3) return null; var b = null; W[0].daily.time.forEach(function (t, i) { var n = 0, s = 0; W.forEach(function (w) { n += w.daily.precipitation_sum[i] || 0; s += (w.daily.sunshine_duration[i] || 0) / 3600; }); var p = s / 3 - n / 3 * 1.5; if (!b || p > b.p + .3) b = { p: p, i: i, n: n / 3, s: s / 3 }; }); if (!b || b.n > 2) return null; var d = new Date(W[0].daily.time[b.i] + "T12:00:00"); return { t: b.i === 0 ? "heute" : b.i === 1 ? "morgen" : "am " + TAG[d.getDay()], s: Math.round(b.s) };
  }

  // ================================================================ Seite malen
  function band(id, name, link, bild, werte, zeilen) {
    var el = $("#h_" + id), h = '<a class="tor" href="' + link + '"><img src="app/' + bild + "-" + TOR + '.webp" width="900" height="600" alt=""><h2 id="t_' + id + '">' + name + '</h2></a><div><div class="werte">' + werte.join("") + "</div>" + (zeilen.length ? '<ul class="zeilen">' + zeilen.map(function (z) { return '<li><a href="' + esc(z[0]) + '"' + (z[3] ? ' class="mein"' : "") + "><b>" + esc(z[1]) + "</b><span>" + esc(z[2]) + "</span></a></li>"; }).join("") + "</ul>" : "") + "</div>";
    if (el.stand !== h) { el.stand = h; el.innerHTML = h; }
  }
  function wert(link, n, v, dazu) { return '<a href="' + link + '"><span>' + n + "</span><b>" + v + "</b>" + dazu + "</a>"; }
  function satz() {
    var o = [], b = D.krypto && D.krypto.m[0], t = new Date().getDay(), s = D.aktien && D.aktien.m[0], g = besterTag(); if (b) o.push("Bitcoin " + (Math.abs(b[3]) < .3 ? "bewegt sich kaum und steht" : (b[3] > 0 ? "steigt um " : "fällt um ") + zahl(Math.abs(b[3]), 1) + NB + "% und steht") + " bei " + kurs(b[2]) + ".");
    if (t === 0 || t === 6) o.push("Die Börsen haben am Wochenende zu."); else if (s) o.push("Der " + s[1] + " " + (Math.abs(s[3]) < .15 ? "hat sich zuletzt kaum bewegt" : (s[3] > 0 ? "stieg zuletzt um " : "fiel zuletzt um ") + zahl(Math.abs(s[3]), 1) + NB + "%") + "."); if (g) o.push("In Südtirol ist es " + g.t + " draußen am schönsten" + (g.s > 1 ? ", mit etwa " + g.s + " Stunden Sonne" : "") + "."); return o.join(" ");
  }
  function male() {
    var d = new Date(), K = D.krypto, B = D.aktien, R = D.reisen || { z: [] }, wl = watchlist(); $("#datum").textContent = TAG[d.getDay()] + ", " + d.getDate() + "." + NB + MON[d.getMonth()]; $("#satz").textContent = satz();
    band("krypto", "Krypto", "krypto.html", "tor-krypto", (K ? K.m : []).map(function (m) { return wert("krypto.html" + (m[0] === "btc" ? "" : "?m=" + m[0]), m[1], kurs(m[2]), aend(m[3])); }), K ? K.z : [["krypto.html", "Zur Krypto-Seite", "Die Zahlen fehlen hier gerade."]]);
    band("aktien", "Aktien", "aktien.html", "tor-aktien", (B ? B.m : []).map(function (m) { return wert("aktien.html#markt", esc(m[1]), esc(m[2]), aend(m[3])); }), (wl || []).concat(B ? B.z : [["aktien.html", "Zur Aktien-Seite", "Die Zahlen fehlen hier gerade."]], !wl && !(lies("nb_aktien") || {}).merk ? [["aktien.html#liste", "Watchlist anlegen", "Dann siehst du hier jeden Tag, was deine Aktien machen."]] : []));
    var wt = W ? W.map(function (w, i) { return wert("reisen.html#touren/" + ORTE[i][0], ORTE[i][1], grad(w.daily.temperature_2m_max[0]), '<em class="leise">' + himmel(w.daily.weather_code[0]) + "</em>"); }) : ORTE.map(function (o) { return wert("reisen.html#touren/" + o[0], o[1], "…", '<em class="leise">Wetter</em>'); });
    var ab = abstimmung(), ka = kasse(); band("reisen", "Reisen", "reisen.html", "tor-reisen", wt, [ab, ka].filter(Boolean).concat(ab ? [] : [["reisen.html#berge", "Villa in Südtirol finden", "Häuser merken und in der Familie abstimmen."]], R.z)); stand();
  }
  function stand() { var a = Date.now() / 1000 - D.ts, e = $("#stand"), u = new Date(D.ts * 1000); e.className = a > 3600 ? "alt" : ""; e.innerHTML = "<i></i>" + (innerWidth < 700 ? "" : a > 72000 ? "Stand " + u.getDate() + ". " + MON[u.getMonth()] : "Stand " + ("0" + u.getHours()).slice(-2) + ":" + ("0" + u.getMinutes()).slice(-2)); }
  function hole() { return fetch("heute.json", { cache: "no-store" }).then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (j) { if (!j || !j.ts || j.ts < D.ts) return; if (j.bau !== D.bau && navigator.onLine !== false && !sessionStorage.getItem("nb_neu_" + j.bau)) { sessionStorage.setItem("nb_neu_" + j.bau, "1"); location.reload(); return; } D = j; male(); }).catch(function () { }); }
  function holeAktien() { var g = lies("nb_aktien"); if (!g || !Array.isArray(g.merk) || !g.merk.length) return; fetch("aktien.json").then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (j) { if (j && j.sp && j.w) { A = j; male(); } }).catch(function () { }); }

  document.addEventListener("click", function (e) { var a = e.target.closest && e.target.closest('#wechsel a[aria-current]'); if (a) { e.preventDefault(); scrollTo({ top: 0, behavior: "smooth" }); } });
  document.addEventListener("error", function (e) { if (e.target.tagName === "IMG" && e.target.closest(".tor")) e.target.style.visibility = "hidden"; }, true);
  male(); document.body.classList.add("bereit"); holeWetter(); holeAktien(); hole(); var zuletzt = Date.now();
  setInterval(function () { if (!document.hidden) { zuletzt = Date.now(); hole(); } }, 120000); setInterval(function () { if (!document.hidden) holeWetter(); }, 3600000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden && Date.now() - zuletzt > 60000) { zuletzt = Date.now(); hole(); holeWetter(); holeAktien(); } }); addEventListener("pageshow", function (e) { if (e.persisted) male(); });
})();
