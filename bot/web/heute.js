/* NecroBull: Startseite "Heute". Oben die Strasse mit den drei Haeusern (himmel.js), darunter Krypto, Aktien und Reisen in drei gleich breiten Spalten, dann der Urlaub.
   Die Zahlen kommen fertig aus heute.json (bot/heute.py), das Bergwetter direkt von Open-Meteo, die Abstimmung vom Dienst.
   Watchlist, Reisekasse und Countdown liest die Seite aus diesem Browser, sie gehen nirgendwo hin. */
(function () {
  "use strict";
  var $ = function (s) { return document.querySelector(s); }, NB = "\u00a0", MON = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split(" "), TAG = "Sonntag Montag Dienstag Mittwoch Donnerstag Freitag Samstag".split(" ");
  var W = null, A = null, V = null, X = null, hNr = 0, uAuf = false, S = null, ORTE = [["meran", "Meran", 46.671, 11.16, 325], ["groeden", "Gröden", 46.574, 11.672, 1428], ["dreizinnen", "Toblach", 46.735, 12.221, 1256]];
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function zahl(v, n) { return Number(v).toLocaleString("de-DE", { minimumFractionDigits: n || 0, maximumFractionDigits: n || 0 }); }
  function pz(v, n) { n = n === undefined ? 1 : n; var r = Number(Math.abs(v).toFixed(n)); return (r === 0 ? "" : v > 0 ? "+" : "\u2212") + zahl(Math.abs(v), n) + NB + "%"; }
  function grad(v) { v = Math.round(v); return (v < 0 ? "\u2212" : "") + Math.abs(v) + "°"; }
  function kurs(v) { return zahl(v, v < 10 ? 2 : v < 1000 ? 1 : 0) + NB + "$"; }
  function lies(k) { try { return JSON.parse(localStorage.getItem(k)); } catch (e) { return null; } }
  function aend(v) { return '<em class="' + (Math.abs(v) < .05 ? "leise" : v > 0 ? "gut" : "schlecht") + '">' + pz(v) + "</em>"; }
  function mz(n, e, v) { return n + " " + (n === 1 ? e : v); }
  function jetzt() { return NBHimmel.jetzt(); }
  function setze(el, h) { if (el.stand !== h) { el.stand = h; el.innerHTML = h; } }

  // ================================================================ Eigenes aus diesem Browser
  function watchlist() {
    var g = lies("nb_aktien"), l = g && Array.isArray(g.merk) ? g.merk : []; if (!l.length || !A) return null; var ix = {}, s = {}; A.sp.forEach(function (k, i) { ix[k] = i; }); A.w[ix.s].forEach(function (x, i) { s[x] = i; });
    var r = l.map(function (m) { var i = s[m.s]; return i === undefined || A.w[ix.r5][i] === null ? null : { s: m.s, n: A.w[ix.n][i], r: 100 * A.w[ix.r5][i], nz: A.w[ix.nz][i] }; }).filter(Boolean).sort(function (a, b) { return b.r - a.r; }); if (!r.length) return null;
    var o = [["aktien.html#liste", r.length > 1 ? "Deine Watchlist: " + r[0].n + " " + pz(r[0].r) : "Deine Watchlist: " + r[0].n, r.length > 1 ? "Am stärksten in den letzten fünf Handelstagen. Am schwächsten war " + r[r.length - 1].n + " mit " + pz(r[r.length - 1].r) + "." : pz(r[0].r) + " in den letzten fünf Handelstagen.", 1]], j = jetzt() / 1000, z = r.filter(function (x) { return x.nz > j && x.nz < j + 14 * 86400; }).sort(function (a, b) { return a.nz - b.nz; })[0];
    if (z) { var d = new Date(z.nz * 1000); o.push(["aktien.html#termine", "Bald neue Zahlen: " + z.n, TAG[d.getDay()] + ", " + d.getDate() + ". " + MON[d.getMonth()] + ". Rund um den Termin schwankt der Kurs oft stark.", 1]); } o.top = r[0]; return o;
  }
  function kasse() {
    var g = lies("nb_kasse"), k = g && Array.isArray(g.l) && g.l[g.an | 0]; if (!k || !Array.isArray(k.posten) || !k.posten.length) return null; var s = k.posten.reduce(function (a, p) { return a + (p.c || 0); }, 0) / 100; return ["reisen.html#kasse", "Reisekasse: " + k.n, zahl(s, s % 1 ? 2 : 0) + NB + "€ ausgegeben, " + k.leute.length + " Leute dabei.", 1];
  }

  // ================================================================ Bergwetter in Suedtirol
  var HIM = [[0, "Sonne"], [2, "Etwas Wolken"], [3, "Wolken"], [48, "Nebel"], [57, "Nieselregen"], [67, "Regen"], [77, "Schnee"], [82, "Schauer"], [86, "Schneeschauer"], [99, "Gewitter"]];
  function himmel(c) { for (var i = 0; i < HIM.length; i++) if (c <= HIM[i][0]) return HIM[i][1]; return "Gewitter"; }
  function vorhersage(o, dazu) { var f = function (i) { return o.map(function (x) { return x[i]; }).join(","); }; return fetch("https://api.open-meteo.com/v1/forecast?latitude=" + f(2) + "&longitude=" + f(3) + "&elevation=" + f(4) + "&daily=weather_code,temperature_2m_max,precipitation_sum,sunshine_duration&timezone=Europe%2FBerlin" + dazu).then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (j) { j = Array.isArray(j) ? j : [j]; if (!j[0].daily) throw 0; return j; }); }
  function holeWetter() { return vorhersage(ORTE, "&forecast_days=7").then(function (j) { W = j; male(); }).catch(function () { }); }
  function besterTag() {                                                                  // der Tag mit wenig Niederschlag und viel Sonne, im Mittel der drei Orte
    if (!W || W.length < 3) return null; var b = null; W[0].daily.time.forEach(function (t, i) { var n = 0, s = 0; W.forEach(function (w) { n += w.daily.precipitation_sum[i] || 0; s += (w.daily.sunshine_duration[i] || 0) / 3600; }); var p = s / 3 - n / 3 * 1.5; if (!b || p > b.p + .3) b = { p: p, i: i, n: n / 3, s: s / 3 }; }); if (!b || b.n > 2) return null; var d = new Date(W[0].daily.time[b.i] + "T12:00:00"); return { t: b.i === 0 ? "heute" : b.i === 1 ? "morgen" : "am " + TAG[d.getDay()], s: Math.round(b.s), n: b.n };
  }

  // ================================================================ Drei Spalten
  function wert(link, n, v, dazu) { return '<a href="' + link + '"><span>' + n + "</span><b>" + v + "</b>" + dazu + "</a>"; }
  function spalte(id, name, link, stand, gross, werte, zeilen) {
    setze($("#h_" + id), '<h2 id="t_' + id + '"><a href="' + link + '">' + name + "<i>" + stand + "</i></a></h2>" + (gross ? '<a class="gross" href="' + gross[0] + '"><span>' + gross[1] + "</span><b>" + gross[2] + "</b>" + gross[3] + "</a>" : "") + (werte.length ? '<div class="werte">' + werte.join("") + "</div>" : "") + '<ul class="zeilen">' + zeilen.slice(0, 3).map(function (z) { return '<li><a href="' + esc(z[0]) + '"' + (z[3] ? ' class="mein"' : "") + "><b>" + esc(z[1]) + "</b><span>" + esc(z[2]) + "</span></a></li>"; }).join("") + "</ul>");
  }
  function boerse() { var t = new Date(jetzt()), d = t.getDay(), m = t.getHours() * 60 + t.getMinutes(); return d === 0 || d === 6 ? "Wochenende, Börse zu" : m >= 930 && m < 1320 ? "New York ist offen" : m >= 540 && m < 1050 ? "Frankfurt ist offen" : "Börse zu"; }
  function satz() {                                                                       // auf dem Handy ohne die Kurse, die stehen dort gleich darunter
    var o = [], kurz = innerWidth < 700, b = !kurz && D.krypto && D.krypto.m[0], t = new Date(jetzt()).getDay(), s = !kurz && D.aktien && D.aktien.m[0], g = besterTag(), k = window.NBKonto && NBKonto.ich(); if (k) o.push("Hallo " + k.name + "."); if (b) o.push("Bitcoin " + (Math.abs(b[3]) < .3 ? "bewegt sich kaum und steht bei " : (b[3] > 0 ? "steigt um " : "fällt um ") + zahl(Math.abs(b[3]), 1) + NB + "% auf ") + kurs(b[2]) + ".");
    if (t === 0 || t === 6) o.push("Die Börsen haben am Wochenende zu."); else if (s) o.push("Der " + s[1].replace(" ", NB) + " " + (Math.abs(s[3]) < .15 ? "hat sich zuletzt kaum bewegt" : (s[3] > 0 ? "stieg zuletzt um " : "fiel zuletzt um ") + zahl(Math.abs(s[3]), 1) + NB + "%") + "."); if (g) o.push("In Südtirol ist es " + g.t + " draußen am schönsten."); return o.join(" ");
  }
  function male() {
    var d = new Date(jetzt()), K = D.krypto, B = D.aktien, R = D.reisen || { z: [] }, wl = watchlist(), leer = !((lies("nb_aktien") || {}).merk || []).length, alt = $("#satz").textContent, neu = satz(), g = besterTag(); $("#datum").textContent = TAG[d.getDay()] + ", " + d.getDate() + "." + NB + MON[d.getMonth()]; if (alt !== neu) $("#satz").textContent = neu;
    var km = K ? K.m : [], bm = B ? B.m : [], f = function (m) { return "krypto.html" + (m[0] === "btc" ? "" : "?m=" + m[0]); };
    spalte("krypto", "Krypto", "krypto.html", "rund um die Uhr", km[0] && [f(km[0]), km[0][1], kurs(km[0][2]), aend(km[0][3])], km.slice(1).map(function (m) { return wert(f(m), m[1], kurs(m[2]), aend(m[3])); }), K ? K.z : [["krypto.html", "Zur Krypto-Seite", "Die Zahlen fehlen hier gerade."]]);
    spalte("aktien", "Aktien", "aktien.html", boerse(), bm[0] && ["aktien.html#markt", esc(bm[0][1]), esc(bm[0][2]), aend(bm[0][3])], bm.slice(1).map(function (m) { return wert("aktien.html#markt", esc(m[1]), esc(m[2]), aend(m[3])); }), (wl || []).concat(B ? B.z.slice(0, leer ? 2 : 3) : [["aktien.html", "Zur Aktien-Seite", "Die Zahlen fehlen hier gerade."]], leer ? [["aktien.html#liste", "Watchlist anlegen", "Dann siehst du hier jeden Tag, was deine Aktien machen."]] : []));
    var wt = ORTE.map(function (o, i) { var w = W && W[i]; var k = !w && D.urlaub && D.urlaub.o.filter(function (x) { return x[0] === o[0]; })[0]; return ["reisen.html#touren/" + o[0], o[1], w ? grad(w.daily.temperature_2m_max[0]) : k ? grad(k[5][d.getMonth()]) : "…", '<em class="leise">' + (w ? himmel(w.daily.weather_code[0]) : k ? "meist im " + MON[d.getMonth()] : "Wetter") + "</em>"]; }), rz = [kasse()].filter(Boolean);
    if (g) rz.push(["reisen.html#touren", "Raus in Südtirol: am besten " + g.t.replace(/^am /, ""), "Etwa " + mz(Math.max(1, g.s), "Stunde", "Stunden") + " Sonne" + (g.n < .3 ? " und kein Regen." : " und kaum Regen.")]); rz = rz.concat(R.z); if (rz.length < 3) rz.push(["reisen.html#berge", "Villa in Südtirol finden", "Häuser merken und in der Familie abstimmen."]); spalte("reisen", "Reisen", "reisen.html", "Bergwetter heute", wt[0], wt.slice(1).map(function (w) { return wert(w[0], w[1], w[2], w[3]); }), rz);
    setze($("#kurz"), [km[0] && [f(km[0]), "Bitcoin", kurs(km[0][2]), aend(km[0][3])], bm[0] && ["aktien.html", esc(bm[0][1]), esc(bm[0][2]), aend(bm[0][3])], wt[0]].filter(Boolean).map(function (w) { return wert(w[0], w[1], w[2], w[3]); }).join("")); maleUrlaub(); stand(); if (S && alt !== neu) S.male();
  }

  // ================================================================ Urlaub: Haus des Tages, Countdown, Abstimmung
  var EX = [[12, "Sauna"], [0, "Pool"], [9, "Whirlpool"], [13, "Kamin"], [3, "Küche"], [5, "Parkplatz"], [8, "Haustiere erlaubt"], [7, "Balkon oder Terrasse"]];
  function hausKarte() {
    var l = D.haus || [], h = l[hNr % (l.length || 1)], e = $("#u_haus"); e.hidden = !h; if (!h) return; var x = EX.filter(function (q) { return h[7] & 1 << q[0]; }).map(function (q) { return q[1]; }).slice(0, 5);
    setze(e, '<a class="foto" href="reisen.html#hotels/' + h[0] + '" tabindex="-1" aria-hidden="true"><img src="https://dynamic-media-cdn.tripadvisor.com/media/' + esc(h[5]) + '?w=1200&amp;h=-1&amp;s=1" alt="" decoding="async" referrerpolicy="no-referrer"><b>Haus des Tages</b></a><div class="text"><h3>' + esc(h[1]) + "</h3><p>" + esc(h[2]) + ", " + zahl(h[3], 1) + " von 5 bei " + mz(zahl(h[4]), "Bewertung", "Bewertungen") + "</p><p>" + x.join(", ") + "</p>" + (h[6] ? '<p class="preis">ab etwa ' + zahl(h[6]) + NB + "€ je Nacht für zwei</p>" : "") + '<div class="u-knoepfe"><a class="u-los" href="reisen.html#hotels/' + h[0] + '">Ansehen</a>' + (l.length > 1 ? '<button type="button" class="u-leer" data-u="noch">Noch eins</button>' : "") + "</div></div>");
  }
  function tz(s) { var p = String(s).split("-"); return Date.UTC(+p[0], p[1] - 1, +p[2]) / 864e5; } function iso(t) { return new Date(t * 864e5).toISOString().slice(0, 10); } function heute() { var d = new Date(jetzt()); return Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 864e5; } function am(t) { var d = new Date(t * 864e5); return d.getUTCDate() + "." + NB + MON[d.getUTCMonth()]; }
  function reiseziel(u) { var l = D.urlaub ? D.urlaub.o : []; return l.filter(function (o) { return o[0] === u.o; })[0] || l[0]; }
  function fahrzeit(o) { var g = lies("nb_reisen"), s = g && (g.M && g.M.start || g.start) || "muenchen", l = D.urlaub.s, i = l.map(function (x) { return x[0]; }).indexOf(s), m = Math.round((o[7] && o[7][i] || 0) / 5) * 5; return i < 0 || !m ? "" : ("Mit dem Auto ab " + l[i][1] + " etwa " + (m >= 60 ? Math.floor(m / 60) + NB + "Std. " : "") + (m % 60 ? m % 60 + NB + "Min." : "")).trim(); }
  function zeitKarte() {
    var u = lies("nb_urlaub"), e = $("#u_zeit"), l = D.urlaub ? D.urlaub.o : [], h = heute(), v = u && tz(u.v), b = u && (u.b ? tz(u.b) : v), da = !!(u && v && l.length); e.hidden = !l.length; if (!l.length) return; if (document.activeElement && e.contains(document.activeElement) && /^(INPUT|SELECT)$/.test(document.activeElement.tagName)) return;          // wer gerade tippt, wird nicht unterbrochen
    if (!da || uAuf || b < h) {
      var vor = lies("nb_reisen"), M = vor && (vor.M || vor), tv = da && b >= h ? u.v : M && /^\d{4}-/.test(M.von || "") && tz(M.von) > h ? M.von : "", tb = da && b >= h ? u.b || "" : tv && M && /^\d{4}-/.test(M.bis || "") ? M.bis : "", zo = da ? u.o : "meran";
      return setze(e, "<h3>" + (da && b < h ? "Schön war's. Wann fahrt ihr wieder los?" : "Wann fahrt ihr los?") + '</h3><form id="uform" novalidate><div class="u-felder"><label><span>Hin</span><input type="date" name="v" value="' + esc(tv) + '" min="' + iso(h) + '"></label><label><span>Zurück</span><input type="date" name="b" value="' + esc(tb) + '" min="' + iso(h) + '"></label><label class="ganz"><span>Wohin in Südtirol</span><select name="o">' + l.map(function (o) { return '<option value="' + o[0] + '"' + (o[0] === zo ? " selected" : "") + ">" + esc(o[1]) + "</option>"; }).join("") + '</select></label></div><p class="u-fehler" role="alert"></p><div class="u-knoepfe"><button type="submit" class="u-los">Countdown starten</button>' + (da ? '<button type="button" class="u-leer" data-u="zu">Abbrechen</button>' : "") + "</div></form>");
    }
    var o = reiseziel(u), n = v - h, t = [], i, m = {}, w = 0, s = 0, z = 0; for (i = v; i <= b; i++) { m = new Date(i * 864e5).getUTCMonth(); w += o[5][m]; s += o[6][m]; z++; }
    var kopf = n > 0 ? '<p class="u-tage"><b>' + n + "</b><span>" + (n === 1 ? "Tag" : "Tage") + " bis<br>" + esc(o[1]) + "</span></p>" : '<p class="u-tage"><b>' + Math.min(h - v + 1, b - v + 1) + "</b><span>von " + mz(b - v + 1, "Tag", "Tagen") + "<br>in " + esc(o[1]) + "</span></p>";
    t.push("<strong>" + am(v) + (b > v ? " bis " + am(b) : "") + "</strong>, " + mz(Math.max(0, b - v), "Nacht", "Nächte") + "."); t.push(X && X.k === u.v + u.b + o[0] && X.t ? X.t : "Dort sind es dann meist <strong>" + grad(w / z) + "</strong> am Tag und " + mz(Math.round(s / z), "Stunde", "Stunden") + " Sonne."); var f = n > 0 && fahrzeit(o); if (f) t.push(f);
    setze(e, kopf + t.map(function (x) { return "<p>" + x + "</p>"; }).join("") + '<div class="u-knoepfe"><a class="u-leer" href="reisen.html#berge/' + o[0] + '">Häuser und Touren</a><button type="button" class="u-leer" data-u="auf">Ändern</button></div>'); if (n <= 14 && b >= h) holeReise(u, o, v, b, h);
  }
  function holeReise(u, o, v, b, h) {                                                     // kurz vorher zaehlt die echte Vorhersage
    var k = u.v + u.b + o[0]; if (X && X.k === k && Date.now() - X.z < 36e5) return; X = { k: k, z: Date.now() }; vorhersage([o], "&start_date=" + iso(Math.max(v, h)) + "&end_date=" + iso(Math.min(b, h + 15))).then(function (j) { var d = j[0].daily, g = d.temperature_2m_max.filter(function (x) { return x !== null; }), sonne = d.weather_code.filter(function (c) { return c !== null && c <= 2; }).length, nass = d.weather_code.filter(function (c) { return c >= 51; }).length, schnee = d.weather_code.filter(function (c) { return c >= 71 && c <= 77 || c === 85 || c === 86; }).length; if (!g.length) return; X.t = "Vorhersage: <strong>" + grad(Math.min.apply(null, g)) + " bis " + grad(Math.max.apply(null, g)) + "</strong>, " + (sonne ? mz(sonne, "sonniger Tag", "sonnige Tage") : "wenig Sonne") + (schnee ? ", " + mz(schnee, "Tag", "Tage") + " mit Schnee" : nass ? ", " + mz(nass, "Tag", "Tage") + " mit Regen" : ", kein Regen") + "."; zeitKarte(); }).catch(function () { });
  }
  function gesicht(q) { return window.NBKonto && NBKonto.gesicht ? NBKonto.gesicht(q.f, q.n) : "<i>" + esc(String(q.n).charAt(0).toUpperCase()) + "</i>"; }
  function wahlKarte() {
    var e = $("#u_wahl"), k = window.NBKonto && NBKonto.ich(); if (window.NBKonto && !NBKonto.an()) { e.hidden = true; return; } if (!V || !V.h || !V.h.length) return setze(e, "<h3>" + (V ? esc(V.n) : "Welches Haus nehmen wir?") + "</h3><p>" + (V ? "In eurer Abstimmung ist noch kein Haus." : "Sammelt Häuser und schickt einen Link in die Familiengruppe. Alle geben Sterne, ganz ohne Konto.") + '</p><div class="u-knoepfe"><a class="u-los" href="reisen.html#berge">Häuser aussuchen</a></div>');
    var R = V.h.map(function (x) { var l = V.p.filter(function (q) { return q.s[x.k]; }); return { x: x, z: l.length, m: l.length ? l.reduce(function (a, q) { return a + q.s[x.k]; }, 0) / l.length : 0 }; }).sort(function (a, b) { return b.m - a.m || b.z - a.z; }), v = R[0], n = V.h.length, u = !v.x.b ? "" : v.x.t === "b" ? "https://a0.muscache.com/im/" + v.x.b.replace(/^im\//, "") + "?im_w=320" : "https://dynamic-media-cdn.tripadvisor.com/media/" + v.x.b + "?w=300&h=200&s=1", offen = 0;
    var L = V.p.map(function (q) { var z = V.h.filter(function (x) { return q.s[x.k]; }).length; if (!z) offen++; return { q: q, z: z }; }).sort(function (a, b) { return a.z - b.z; });
    setze(e, "<h3>" + esc(V.n) + '</h3><div class="u-vorn">' + (u ? '<img class="foto" src="' + esc(u) + '" alt="" decoding="async" referrerpolicy="no-referrer">' : '<i class="foto"></i>') + "<b>" + (v.z ? "Vorn liegt " : "") + esc(v.x.n) + "</b><span>" + (v.z ? zahl(v.m, 1) + " von 5 Sternen, " + mz(v.z, "Stimme", "Stimmen") : mz(n, "Haus wartet", "Häuser warten") + " auf eure Sterne") + '</span></div><ul class="u-leute">' + L.slice(0, 9).map(function (p) { return '<li class="' + (p.z ? "" : "fehlt") + '">' + gesicht(p.q) + "<b>" + esc(p.q.n) + "</b><span>" + (p.z >= n ? "fertig" : p.z ? p.z + " von " + n : "fehlt noch") + "</span></li>"; }).join("") + (L.length > 9 ? "<li><span>und " + (L.length - 9) + " mehr</span></li>" : "") + '</ul><div class="u-knoepfe"><a class="u-los" href="reisen.html#merkliste/abstimmung">Zur Abstimmung</a></div>');
  }
  function holeWahl() {                                                                   // der echte Stand vom Dienst: wer vorn liegt und wer noch fehlt
    var K = window.NBKonto, g = lies("nb_abst"), c = g && g.an; if (!K || !K.an() || !K.ich()) { V = null; wahlKarte(); return; }
    (c ? Promise.resolve(c) : K.ruf("/konto", { tu: "ich" }).then(function (r) { return r.l && r.l[0] && r.l[0].c; })).then(function (c) { if (!c) return; return K.ruf("/wahl", { tu: "lies", c: c }).then(function (r) { if (r.fehler === "weg") V = null; else if (!r.fehler) V = r; }); }).then(function () { wahlKarte(); reden(); }, function () { });
  }
  function maleUrlaub() { hausKarte(); zeitKarte(); wahlKarte(); }

  // ================================================================ Was die Figuren sagen: immer nur eine, mit echten Neuigkeiten
  var REDE = [], rNr = 0, rUhr = 0;
  function reden() {
    var K = D.krypto, B = D.aktien, b = K && K.m[0], s = B && B.m[0], g = besterTag(), wl = watchlist(), k = NBHimmel.kalender(jetzt()), t = new Date(jetzt()).getDay(), u = lies("nb_urlaub"), n = u && u.v ? tz(u.v) - heute() : 0, kr = [], ak = [], re = [], F = { silvester: "Guten Rutsch!", neujahr: "Frohes neues Jahr!", weihnachten: "Frohe Weihnachten!", ostern: "Frohe Ostern!", halloween: "Süßes oder Saures!", fasching: "Helau!", valentin: "Heute ist Valentinstag!" }[k.fest];
    if (F) kr.push([F]); if (b) kr.push([Math.abs(b[3]) < .3 ? "Bitcoin schläft heute fast" : "Bitcoin " + (b[3] > 0 ? "steigt" : "fällt") + ": " + pz(b[3]), "krypto.html"]); if (K && K.vorn) kr.push([K.vorn + " liegt gerade vorn", "krypto.html#bots"]);
    if (t === 0 || t === 6) ak.push(["Montag macht die Börse wieder auf"]); else if (s) ak.push([s[1] + ": " + pz(s[3]), "aktien.html#markt"]); if (wl && wl.top) ak.push([wl.top.n + ": " + pz(wl.top.r) + " in fünf Tagen", "aktien.html#liste"]); if (B && B.stark) ak.push([B.stark + " läuft gerade am besten", "aktien.html#markt"]);
    if (n > 0) re.push(["Noch " + mz(n, "Tag", "Tage") + " bis zum Urlaub!"]); if (g) re.push([(g.t === "heute" ? "Heute" : g.t === "morgen" ? "Morgen" : g.t.charAt(0).toUpperCase() + g.t.slice(1)) + " scheint in Südtirol die Sonne", "reisen.html#touren"]); if (D.haus && D.haus[0]) re.push(["Hab ein Haus mit Sauna gefunden", "reisen.html#hotels/" + D.haus[0][0]]); if (V && V.h && V.h.length) { var off = V.p.filter(function (q) { return !Object.keys(q.s).length; }); if (off.length) re.push([off[0].n + " hat noch nicht abgestimmt", "reisen.html#merkliste/abstimmung"]); }
    REDE = []; for (var i = 0; i < 4; i++) [["krypto", kr], ["aktien", ak], ["reisen", re]].forEach(function (q) { if (q[1].length) REDE.push([q[0]].concat(q[1][i % q[1].length])); });
  }
  function sprich() { if (!S || !REDE.length || document.hidden) return; var a = REDE[rNr % REDE.length], v = REDE[(rNr + REDE.length - 1) % REDE.length]; if (rNr && v[0] !== a[0]) S.sage(v[0], ""); S.sage(a[0], a[1], a[2]); rNr++; }

  function stand() { var a = Date.now() / 1000 - D.ts, e = $("#stand"), u = new Date(D.ts * 1000); e.className = a > 3600 ? "alt" : ""; e.innerHTML = "<i></i>" + (innerWidth < 700 ? "" : a > 72000 ? "Stand " + u.getDate() + ". " + MON[u.getMonth()] : "Stand " + ("0" + u.getHours()).slice(-2) + ":" + ("0" + u.getMinutes()).slice(-2)); }
  function hole() { return fetch("heute.json", { cache: "no-store" }).then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (j) { if (!j || !j.ts || j.ts < D.ts) return; if (j.bau !== D.bau && navigator.onLine !== false && !sessionStorage.getItem("nb_neu_" + j.bau)) { sessionStorage.setItem("nb_neu_" + j.bau, "1"); location.reload(); return; } D = j; male(); reden(); }).catch(function () { }); }
  function holeAktien() { var g = lies("nb_aktien"); if (!g || !Array.isArray(g.merk) || !g.merk.length) return; fetch("aktien.json").then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (j) { if (j && j.sp && j.w) { A = j; male(); reden(); } }).catch(function () { }); }

  document.addEventListener("click", function (e) {
    var t = e.target.closest ? e.target : e.target.parentNode, a = t.closest && t.closest('#wechsel a[aria-current]'); if (a) { e.preventDefault(); scrollTo({ top: 0, behavior: "smooth" }); return; } var u = t.closest && t.closest("[data-u]"); if (!u) return; var k = u.getAttribute("data-u");
    if (k === "noch") { hNr++; hausKarte(); var n = $("#u_haus [data-u=noch]"); if (n) n.focus({ preventScroll: true }); } else if (k === "auf") { uAuf = true; zeitKarte(); var i = $("#uform input"); if (i) i.focus({ preventScroll: true }); } else if (k === "zu") { uAuf = false; document.activeElement.blur(); zeitKarte(); }
  });
  document.addEventListener("submit", function (e) {
    if (e.target.id !== "uform") return; e.preventDefault(); var f = e.target, v = f.elements.v.value, b = f.elements.b.value, x = !v ? "Trag ein, wann ihr losfahrt." : tz(v) < heute() ? "Der Tag ist schon vorbei." : b && tz(b) < tz(v) ? "Die Rückfahrt liegt vor der Hinfahrt." : b && tz(b) - tz(v) > 60 ? "Mehr als 60 Tage gehen nicht." : ""; if (x) { f.querySelector(".u-fehler").textContent = x; return; }
    try { localStorage.setItem("nb_urlaub", JSON.stringify({ v: v, b: b || v, o: f.elements.o.value })); } catch (q) { } uAuf = false; document.activeElement.blur(); zeitKarte(); reden();
  });
  document.addEventListener("error", function (e) { var i = e.target; if (i.tagName === "IMG" && i.closest(".u-karte")) i.style.visibility = "hidden"; }, true);

  male();
  S = NBHimmel.strasse($("#strasse"), { link: 1, form: function (w, h) {
    if (w >= 860) return { form: "reihe", oben: 73, rand: 24, max: 1240, boden: .1, bergmal: 1.3, licht: [.955, .34], r: 21 }; var g = $("#gruss"), u = g.offsetTop + g.offsetHeight; return { form: "block", oben: u + 46, boden: .075, berg: 104, licht: [.88, (u + 26) / h], r: 14, wolken: .62 };
  }, nach: function (m, L) { var g = $("#gruss"), t = $("#strasse .s-tief").style; if (innerWidth >= 860) g.style.setProperty("--tx", (m.krypto.x + m.krypto.w + Math.max(26, m.u * 4)).toFixed(0) + "px"); t.height = Math.round((g.offsetTop + g.offsetHeight) * 1.5) + "px"; t.opacity = (1 - L.nacht * .75).toFixed(2); } });          // hinter der Schrift ist der Himmel tiefer blau, damit man sie auch vor hellen Wolken lesen kann
  document.body.classList.add("bereit"); reden(); holeWetter().then(reden); holeAktien(); holeWahl(); hole(); var zuletzt = Date.now(); setTimeout(sprich, 1600); setInterval(sprich, 6500);
  setInterval(function () { if (!document.hidden) { zuletzt = Date.now(); hole(); holeWahl(); } }, 120000); setInterval(function () { if (!document.hidden) holeWetter(); }, 3600000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden && Date.now() - zuletzt > 60000) { zuletzt = Date.now(); hole(); holeWetter(); holeAktien(); holeWahl(); } }); addEventListener("pageshow", function (e) { if (e.persisted) { male(); holeWahl(); } });
  addEventListener("nbkonto", function () { male(); holeWahl(); });          // gerade ein- oder ausgeloggt
})();
