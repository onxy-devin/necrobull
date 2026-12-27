/* NecroBull: Familien-Abstimmung. Haeuser sammeln, einen Link in die Familiengruppe schicken, jeder gibt 1 bis 5 Sterne, alle sehen alle Sterne.
   Die Abstimmung liegt beim Dienst (bot/ki_dienst/konto.js). Wer den Link hat, sieht nur diese Haeuser und kann Sterne geben, ein Konto braucht er dafuer nicht. Haeuser hineintun kann, wer eingeloggt ist.
   Dieselbe Ansicht laeuft an zwei Stellen: auf der Reise-Seite (Merkliste, NBWahl.start) und auf abstimmung.html, der Seite hinter dem Link (NBWahl.allein). */
var NBWahl = (function () {
  "use strict";
  var W = typeof window === "undefined" ? {} : window, K = W.NBKonto, H = null, S = { an: "", l: [] }, V = {}, G = {}, Z = {}, ART = "hbve", NB = "\u00a0", TAKT = 9000, CODE = /^[a-z2-9]{12}$/, laeuft = {}, warte = 0;
  var MON = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];
  var I = { stern: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3.500 2.600 5.400 5.900.8-4.300 4.100 1 5.900-5.200-2.800-5.200 2.800 1-5.900L3.500 9.700l5.900-.8z"/></svg>', haus: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.800 2.500 11h2.700v9.700h5.200v-6h3.200v6h5.200V11h2.700z"/></svg>', x: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M3 3 17 17M17 3 3 17"/></svg>' };
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function mz(n, e, v) { return n + " " + (n === 1 ? e : v); }
  function komma(v) { return v.toFixed(1).replace(".", ","); }

  // ================================================================ Haeuser pruefen
  function kurz(t, n) { return String(t == null ? "" : t).replace(/[\u0000-\u001f<>]/g, " ").replace(/\s+/g, " ").trim().slice(0, n); }
  function zeichen(t) { var h = 5381, g = 52711; for (var i = 0; i < t.length; i++) { h = (h * 33 ^ t.charCodeAt(i)) >>> 0; g = (g * 31 ^ t.charCodeAt(i)) >>> 0; } return h.toString(36) + g.toString(36); }
  function adresse(u) { u = String(u || "").trim(); if (u && !/^[a-z]+:/i.test(u) && /^[\w-]+(\.[\w-]+)+/.test(u)) u = "https://" + u; return /^https?:\/\/[^\s"'<>\\]+$/i.test(u) ? u.replace(/^http:/i, "https:").slice(0, 400) : ""; }
  function haus(x) {                                                                      // t: h Hotel oder Haus bei Tripadvisor, b Airbnb, v amtliches Verzeichnis, e selbst eingetragen. x: was dabei ist, g: Bewertung, w: eigene Website
    if (!x || !kurz(x.n, 80) || String(x.t).length !== 1 || ART.indexOf(x.t) < 0) return null; var o = { t: x.t, i: String(x.i || ""), n: kurz(x.n, 80), o: kurz(x.o, 70), b: /^[\w\/.:%~+=-]{3,220}$/.test(x.b || "") ? x.b : "", p: kurz(x.p, 110), x: kurz(x.x, 160), g: kurz(x.g, 60), w: adresse(x.w), u: "" };
    if (o.t === "h") { if (!/^\d{3,9}$/.test(o.i) || !/^g\d{3,9}-d\d{3,9}$/.test(x.u || "")) return null; o.u = x.u; } else if (o.t === "b") { if (!/^\d{3,20}$/.test(o.i)) return null; } else { o.u = adresse(x.u); o.i = /^[a-z0-9]{1,16}$/.test(o.i) ? o.i : zeichen(o.n + o.u + o.o); } o.k = o.t + o.i; return o;
  }
  function alt(t) {                                                                       // Link der ersten Fassung (27.12.2026): Alles stand im Link selbst. Rueckgabe: {n, von, nn, pers, h} oder null
    try { var j = JSON.parse(decodeURIComponent(escape(atob(String(t).trim().replace(/[^\w-].*$/, "").replace(/-/g, "+").replace(/_/g, "/"))))); return { n: kurz(j[1], 40), von: j[2], nn: j[3] | 0, pers: j[4] | 0, h: j[5].map(function (x) { return { t: x[0], i: x[1], n: x[2], o: x[3], b: x[4], p: x[5], u: x[6] }; }) }; } catch (e) { return null; }
  }
  function rang(v) {
    return v.h.map(function (x, i) { var l = v.p.filter(function (q) { return q.s[x.k]; }), sum = l.reduce(function (a, q) { return a + q.s[x.k]; }, 0); return { x: x, k: x.k, nr: i, l: l, z: l.length, m: l.length ? sum / l.length : 0 }; }).sort(function (a, b) { return b.m - a.m || b.z - a.z || a.nr - b.nr; });
  }
  function dabei(v) { return v.p.filter(function (q) { return Object.keys(q.s).length; }); }
  function tage(v) { if (!v.von || !v.nn) return v.pers ? mz(v.pers, "Person", "Personen") : ""; var a = new Date(v.von + "T00:00:00Z"), b = new Date(+a + v.nn * 864e5), f = function (d) { return d.getUTCDate() + ". " + MON[d.getUTCMonth()]; }; return (a.getUTCMonth() === b.getUTCMonth() ? a.getUTCDate() + "." : f(a)) + " bis " + f(b) + " " + b.getUTCFullYear() + (v.pers ? ", " + mz(v.pers, "Person", "Personen") : ""); }

  // ================================================================ Speicher und Dienst
  function lies() { try { var x = JSON.parse(localStorage.getItem("nb_abst")); if (x && Array.isArray(x.l)) S = { an: CODE.test(x.an) ? x.an : "", l: x.l.filter(function (q) { return q && CODE.test(q.c); }) }; } catch (e) { } try { G = JSON.parse(localStorage.getItem("nb_gast")) || {}; } catch (e) { G = {}; } }
  function merke() { try { localStorage.setItem("nb_abst", JSON.stringify(S)); } catch (e) { } }
  function merkeGast(c, r) { G[c] = { g: r.g, i: r.ich, n: (r.p.filter(function (q) { return q.i === r.ich; })[0] || {}).n }; try { localStorage.setItem("nb_gast", JSON.stringify(G)); } catch (e) { } }
  function vergissGast(c) { delete G[c]; try { localStorage.setItem("nb_gast", JSON.stringify(G)); } catch (e) { } }
  function ich(v) { var k = K && K.ich(), a = k && "k" + k.id, g = G[v.c] && G[v.c].i, da = function (i) { return i && v.p.some(function (q) { return q.i === i; }); }; return da(a) ? a : !k && da(g) ? g : ""; }
  function meine(v) { var i = ich(v); return v.p.filter(function (q) { return q.i === i; })[0] || null; }
  function chef(v) { var k = K && K.ich(); return !!k && v.chef === "k" + k.id; }
  function ruf(a) { var g = G[a.c]; if (g && !a.g) a.g = g.g; return K.ruf("/wahl", a); }
  function sagt(r) { return { weg: "Diese Abstimmung gibt es nicht mehr.", vieleh: "Mehr als 24 Häuser passen nicht hinein. Nimm erst eins heraus.", vielew: "Mehr als 20 Abstimmungen gehen nicht. Lösch erst eine alte.", haus: "Dieses Haus lässt sich nicht speichern.", darf: "Das darf nur, wer die Abstimmung angelegt hat.", voll: "Hier machen schon 40 Leute mit, mehr gehen nicht.", bremse: "Einen Moment, das ging zu schnell. Versuch es gleich noch einmal.", wer: "Sag erst, wie du heißt." }[r.fehler] || K.sagt(r); }
  function nimm(c, r) {                                                                   // Antwort des Dienstes uebernehmen. Rueckgabe: wer neu abgestimmt hat
    if (r.gleich || r.fehler) return []; r.c = c; var a = V[c], i, neu = []; V[c] = r; i = ich(r); if (a) r.p.forEach(function (q) { var x = a.p.filter(function (y) { return y.i === q.i; })[0]; if (q.i !== i && (!x || x.t !== q.t) && Object.keys(q.s).length) neu.push(q.n); }); zusammen(r); return neu;
  }
  function zusammen(v) {                                                                  // kurzer Stand fuer die Startseite, die Merkliste und die KI
    var x = S.l.filter(function (q) { return q.c === v.c; })[0]; if (!x) return; var R = rang(v); x.n = v.n; x.h = v.h.length; x.s = dabei(v).length; x.vorn = R[0] && R[0].z ? R[0].x.n : ""; x.m = R[0] && R[0].z ? Math.round(R[0].m * 10) / 10 : 0; merke();
  }
  function weg(c) { S.l = S.l.filter(function (q) { return q.c !== c; }); delete V[c]; if (S.an === c) S.an = S.l[0] ? S.l[0].c : ""; merke(); }
  function dazu(c, n, ch) { if (!S.l.some(function (q) { return q.c === c; })) S.l.unshift({ c: c, n: n, chef: ch ? 1 : 0 }); S.an = c; merke(); }
  function hole(c, still) {                                                               // eine Abstimmung laden oder nachsehen, ob es Neues gibt
    if (laeuft[c]) return laeuft[c]; return laeuft[c] = (V[c] ? K.ruf("/wahl", { tu: "lies", c: c, v: V[c].v }, true) : ruf({ tu: "lies", c: c })).then(function (r) { delete laeuft[c]; if (r.fehler === "weg") { weg(c); Z.fort = 1; if (H) H.neu(); return r; } var neu = nimm(c, r); if (neu.length && still) zettel("Neue Sterne von " + neu.join(", ") + "."); if (!r.gleich && !r.fehler) male(); return r; });
  }
  function liste() {                                                                      // die Abstimmungen des Kontos, auch die von anderen Geraeten
    return K.ruf("/konto", { tu: "ich" }).then(function (r) { if (r.fehler) return r; var a = S.l; S.l = r.l.map(function (q) { var x = a.filter(function (y) { return y.c === q.c; })[0] || {}; return { c: q.c, n: q.n, chef: q.chef, h: x.h, s: x.s, vorn: x.vorn, m: x.m }; }); if (!S.l.some(function (q) { return q.c === S.an; })) S.an = S.l[0] ? S.l[0].c : ""; Z.geladen = 1; merke(); return r; });
  }
  function an() { return V[S.an] || null; }
  function zettel(t) { if (H && H.zettel) H.zettel(t); else K.zettel(t); }
  function male() { var f = document.activeElement; if (Z.el) maleAllein(); else if (H) { if (f && f.getAttribute && f.getAttribute("data-w")) { if (!Z.spaeter) { Z.spaeter = 1; f.addEventListener("blur", function () { Z.spaeter = 0; setTimeout(H.neu, 150); }, { once: true }); } } else H.neu(); } }          // wer gerade tippt, wird nicht unterbrochen
  function ersetze(el, h) {                                                               // neu malen, aber geladene Bilder behalten. Sonst flackern sie bei jedem Stern
    var da = {}, n = document.createElement("div"), l = function (x) { return Array.prototype.slice.call(x.querySelectorAll(".whaus")); }; l(el).forEach(function (x) { da[x.getAttribute("data-haus")] = x.querySelector(".wbild"); }); n.innerHTML = h;
    l(n).forEach(function (x) { var a = da[x.getAttribute("data-haus")], b = x.querySelector(".wbild"), q = function (y) { var i = y && y.querySelector("img"); return i ? i.getAttribute("src") : ""; }; if (a && b && q(a) === q(b)) b.parentNode.replaceChild(a, b); }); el.innerHTML = ""; while (n.firstChild) el.appendChild(n.firstChild); bilder(el);
  }

  // ================================================================ Bausteine, auf beiden Seiten gleich
  function link(v, x) {
    var s = encodeURIComponent, l = [], bis = v.von && v.nn ? new Date(Date.parse(v.von) + v.nn * 864e5).toISOString().slice(0, 10) : "", w = function (u) { try { return new URL(u).hostname.replace(/^www\./, ""); } catch (e) { return ""; } }, wer = { "airbnb": "Airbnb", "booking": "Booking", "fewo-direkt": "FeWo-direkt", "tripadvisor": "Tripadvisor", "vrbo": "Vrbo" };
    if (x.t === "h") l.push(["Bilder und Bewertungen", "https://www.tripadvisor.de/Hotel_Review-" + x.u + ".html"]); if (x.t === "b") l.push(["Bilder bei Airbnb", "https://www.airbnb.de/rooms/" + x.i + (bis ? "?check_in=" + v.von + "&check_out=" + bis + (v.pers ? "&adults=" + Math.min(16, v.pers) : "") : "")]); if (x.t === "e" && x.u) { var d = w(x.u); l.push([wer[d.split(".")[0]] ? "Bei " + wer[d.split(".")[0]] + " ansehen" : "Angebot auf " + d, x.u]); }
    if (x.w) l.push(["Website des Hauses", x.w]); if ((x.t === "v" || x.t === "e" && !x.u) && !x.w) l.push(["Im Internet suchen", "https://www.google.com/search?q=" + s('"' + x.n + '" ' + x.o)]); if (x.t !== "e") l.push(["Karte", "https://www.google.com/maps/search/?api=1&query=" + s(x.n + ", " + x.o)]);
    return l;
  }
  function links(v, x) { return link(v, x).map(function (q) { return '<a href="' + esc(q[1]) + '" target="_blank" rel="noopener noreferrer">' + esc(q[0]) + "</a>"; }).join(""); }
  function bild(v, x) {
    var u = !x.b ? "" : x.t === "b" ? "https://a0.muscache.com/im/" + x.b.replace(/^im\//, "") + "?im_w=720" : "https://dynamic-media-cdn.tripadvisor.com/media/" + x.b + "?w=600&h=400&s=1", l = link(v, x)[0], g = '<a class="wbild' + (u ? "" : " leer") + '" href="' + esc(l[1]) + '" target="_blank" rel="noopener noreferrer" tabindex="-1" aria-hidden="true">'; return g + (u ? '<img src="' + esc(u) + '" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer">' : "") + "<i>" + I.haus + "</i></a>";
  }
  function sterne(k, w, n) { var h = ""; for (var i = 1; i <= 5; i++) h += '<button type="button" data-tu="w_p:' + i + ":" + k + '" class="' + (i <= w ? "an" : "") + '" aria-pressed="' + (i === w) + '" aria-label="' + (i === 1 ? "1 Stern" : i + " Sterne") + " für " + esc(n) + '">' + I.stern + "</button>"; return '<div class="wsterne" role="group" aria-label="Deine Sterne für ' + esc(n) + '">' + h + "</div>"; }
  function karte(v, q, vorn, darf) {
    var x = q.x, m = meine(v), w = m && m.s[x.k] || 0, d = new Date(x.a || 0); return '<li class="whaus' + (vorn ? " vorn" : "") + '" data-haus="' + esc(x.k) + '">' + bild(v, x) + '<div class="wtext"><div class="wkopf"><h4>' + esc(x.n) + "</h4>" + (q.z ? '<b class="wpkt" aria-label="' + komma(q.m) + ' von 5 Sternen">' + komma(q.m) + "</b>" : "") + "</div>" + (x.o ? "<p>" + esc(x.o) + "</p>" : "") + (x.p ? '<p class="wpreis"><b>' + esc(x.p) + "</b>" + (x.a && /€/.test(x.p) ? ", Stand " + d.getDate() + "." + (d.getMonth() + 1) + "." : "") + "</p>" : "") + (x.x ? '<p class="wdabei">' + esc(x.x) + "</p>" : "") + (x.g ? "<p>" + esc(x.g) + "</p>" : "") + '<p class="wlinks">' + links(v, x) + "</p>" + sterne(x.k, w, x.n) + '<p class="wwer">' + (q.z ? q.l.map(function (s) { return "<span>" + esc(s.n) + NB + s.s[x.k] + "</span>"; }).join("") : "Noch keine Sterne") + "</p></div>" + (darf ? '<button type="button" class="wweg" data-tu="w_weg:' + esc(x.k) + '" aria-label="' + esc(x.n) + ' herausnehmen">' + I.x + "</button>" : "") + "</li>";
  }
  function stand(v) {                                                                     // wer vorn liegt und die Balken
    var R = rang(v), st = dabei(v), mit = R.filter(function (q) { return q.z; }), klar = st.length > 1 && mit[0] && (!mit[1] || mit[0].m > mit[1].m); if (!mit.length) return "";
    return '<p class="wvorn">' + (klar ? "Vorn liegt " : "Gerade oben: ") + "<b>" + esc(mit[0].x.n) + "</b> mit " + komma(mit[0].m) + " von 5 Sternen.</p>" + (mit.length > 1 ? '<ol class="wrang">' + mit.map(function (q) { return "<li><span>" + esc(q.x.n) + '</span><i style="--x:' + (q.m / 5).toFixed(3) + '"></i><b>' + komma(q.m) + "</b></li>"; }).join("") + "</ol>" : "") + '<p class="wmit">' + (st.length === 1 ? "Bisher hat nur " + esc(st[0].n) + " abgestimmt." : "Abgestimmt haben " + st.length + " Personen: " + st.map(function (q) { return esc(q.n); }).join(", ") + ".") + "</p>";
  }
  function haeuser(v) { var R = rang(v), m = meine(v), c = chef(v), i = ich(v); return '<ul class="whaeuser">' + R.slice().sort(function (a, b) { return a.nr - b.nr; }).map(function (q) { return karte(v, q, q === R[0] && q.z, !Z.el && (c || q.x.vi === i && !!m)); }).join("") + "</ul>"; }
  function fehlt(v) { var m = meine(v), n = v.h.filter(function (x) { return !(m && m.s[x.k]); }).length; return !v.h.length ? "" : !n ? "Du hast alle Häuser bewertet." : m && n < v.h.length ? "Dir " + (n === 1 ? "fehlt noch ein Haus" : "fehlen noch " + n + " Häuser") + "." : ""; }

  // ================================================================ Sterne geben
  function stern(c, k, p) {
    var v = V[c], m = v && meine(v); if (!v) return; if (!m && !(K.ich && K.ich())) { Z.offen = { c: c, k: k, p: p }; return frageName(); } if (m && m.s[k] === p) p = 0; var war = m ? m.s[k] : 0; if (m) { if (p) m.s[k] = p; else delete m.s[k]; male(); }          // gleich zeigen, der Dienst bestaetigt danach
    return ruf({ tu: "stern", c: c, k: k, p: p }).then(function (r) { if (r.fehler) { if (m) { if (war) m.s[k] = war; else delete m.s[k]; } if (r.fehler === "weg") { weg(c); Z.fort = 1; } if (r.fehler === "wer") { vergissGast(c); Z.offen = { c: c, k: k, p: p }; male(); return frageName(); } zettel(sagt(r)); } else { nimm(c, r); if (K.ich()) dazu(c, r.n, r.chef === r.ich); zusammen(V[c]); } male(); });
  }
  function frageName() {                                                                  // nur hinter dem Link: einmal der Name, danach merkt sich das Geraet, wer man ist
    var d = document, alt_ = d.getElementById("wname"); if (alt_) alt_.remove(); var e = d.createElement("div"); e.id = "wname"; e.setAttribute("role", "dialog"); e.setAttribute("aria-modal", "true"); e.setAttribute("aria-labelledby", "wnamet");
    e.innerHTML = '<form><h2 id="wnamet">Wie heißt du?</h2><p>Alle in der Abstimmung sehen deinen Namen und deine Sterne.</p><label class="nurvorlesen" for="wnamef">Dein Name</label><input id="wnamef" type="text" maxlength="24" placeholder="Zum Beispiel Oma" autocomplete="given-name" autocapitalize="words" enterkeyhint="done"><p class="wfehler" role="alert"></p><button type="submit" class="whaupt">Sterne speichern</button><button type="button" class="wleer" data-w="zu">Abbrechen</button><p class="wklein">Du hast schon ein Konto? <button type="button" data-w="rein">Einloggen</button></p></form>';
    d.body.appendChild(e); var f = e.querySelector("input"), zu = function () { e.remove(); }, fe = e.querySelector(".wfehler"), los = e.querySelector(".whaupt"); f.focus();
    e.addEventListener("click", function (ev) { var w = ev.target.getAttribute && ev.target.getAttribute("data-w"); if (ev.target === e || w === "zu") { Z.offen = null; zu(); } else if (w === "rein") { var o = Z.offen; zu(); K.brauche(function () { if (o) stern(o.c, o.k, o.p); }, "rein"); } }); e.addEventListener("keydown", function (ev) { if (ev.key === "Escape") { ev.stopPropagation(); Z.offen = null; zu(); } });
    e.querySelector("form").addEventListener("submit", function (ev) {
      ev.preventDefault(); var n = kurz(f.value, 24), o = Z.offen; if (!n) { fe.textContent = "Schreib deinen Namen in das Feld."; f.focus(); return; } if (!o) return zu(); los.disabled = true; fe.textContent = "";
      K.ruf("/wahl", { tu: "gast", c: o.c, n: n, k: o.k, p: o.p }, true).then(function (r) { los.disabled = false; if (r.fehler) { fe.textContent = r.fehler === "name" ? n + " ist schon dabei. Bist du das auf einem anderen Gerät? Dann schreib zum Beispiel „" + n + " 2“." : r.fehler === "nameform" ? "Schreib deinen Namen in das Feld." : sagt(r); f.focus(); return; } Z.offen = null; merkeGast(o.c, r); delete r.g; nimm(o.c, r); zu(); male(); K.zettel("Danke, " + n + ". Deine Sterne sind gespeichert."); });
    });
  }

  // ================================================================ Seite hinter dem Link (abstimmung.html): nur diese Abstimmung, sonst nichts
  function allein(el) {
    lies(); Z.el = el; var c = String(location.hash).replace(/^#/, "").trim().toLowerCase(); Z.c = CODE.test(c) ? c : ""; addEventListener("hashchange", function () { location.reload(); }); addEventListener("nbkonto", function () { var c = Z.c; if (c && V[c] && K.ich() && G[c]) ruf({ tu: "dabei", c: c }).then(function (r) { if (r.fehler) return; vergissGast(c); nimm(c, r); dazu(c, r.n, r.chef === r.ich); male(); }); male(); });
    el.addEventListener("click", klick); maleAllein(); if (Z.c) hole(Z.c).then(function (r) { if (r.fehler) { Z.x = r.fehler; maleAllein(); } document.body.classList.add("bereit"); }); else document.body.classList.add("bereit"); takten(function () { return Z.c; });
  }
  function maleAllein() {
    var v = V[Z.c], el = Z.el, h = "", f = document.activeElement, k = f && el.contains(f) && f.getAttribute("data-tu"), y = scrollY; if (!Z.c || Z.fort || Z.x === "weg") h = '<section class="wleer2"><h1>Hier ist keine Abstimmung</h1><p>' + (Z.c ? "Diese Abstimmung wurde gelöscht." : "In dem Link fehlt etwas.") + " Lass dir den Link aus eurer Gruppe noch einmal schicken.</p></section>";
    else if (!v && Z.x) h = '<section class="wleer2"><h1>Gerade keine Verbindung</h1><p>' + esc(sagt({ fehler: Z.x })) + '</p><button type="button" class="whaupt" data-tu="w_neuladen">Noch einmal</button></section>'; else if (!v) h = '<section class="wleer2"><p class="wsucht">Die Abstimmung wird geladen.</p></section>';
    else {
      var m = meine(v), t = tage(v), fe = fehlt(v), kto = K.ich(); document.title = v.n + ", Familien-Abstimmung";
      h = '<header class="wtitel"><p>Familien-Abstimmung</p><h1>' + esc(v.n) + "</h1>" + (t ? "<p>" + t + "</p>" : "") + '<p class="wsatz">' + (v.h.length ? "Welches Haus nehmen wir? Gib jedem Haus 1 bis 5 Sterne." : esc(v.cn) + " hat noch kein Haus hineingetan. Schau später noch einmal vorbei.") + "</p></header>" + (dabei(v).length ? '<section class="wstand">' + stand(v) + "</section>" : "") + (m ? '<p class="wich">Du stimmst als <b>' + esc(m.n) + "</b> ab." + (fe ? " " + fe : "") + "</p>" : "") + haeuser(v) +
        '<footer class="wfuss"><div class="wtun"><button type="button" class="wleer" data-tu="w_teile">Link weiterschicken</button>' + (kto ? '<button type="button" class="wleer" data-tu="w_mit">Eigene Häuser dazutun</button>' : '<button type="button" class="wleer" data-tu="w_konto">Eigene Häuser dazutun</button>') + "</div><p>" + (kto ? "Du bist als " + esc(kto.name) + " eingeloggt." : "Zum Abstimmen brauchst du kein Konto. Eigene Häuser kannst du mit einem Konto dazutun.") + " Wer diesen Link hat, sieht diese Häuser, die Namen und die Sterne.</p></footer>";
    }
    ersetze(el, h); if (k) { var n = Array.prototype.filter.call(el.querySelectorAll("[data-tu]"), function (q) { return q.getAttribute("data-tu") === k; })[0]; if (n) n.focus({ preventScroll: true }); } if (y && scrollY !== y) scrollTo(0, y);
  }
  function bilder(el) { Array.prototype.forEach.call(el.querySelectorAll(".wbild img"), function (i) { var da = function () { if (i.naturalWidth > 40) i.classList.add("da"); }; if (i.complete) da(); else i.addEventListener("load", da); }); }
  function klick(e) { var k = e.target.closest && e.target.closest("[data-tu]"); if (!k) return; e.preventDefault(); var t = k.getAttribute("data-tu"), i = t.indexOf(":"); tu(i < 0 ? t : t.slice(0, i), i < 0 ? "" : t.slice(i + 1)); }
  function takten(wo) { setInterval(function () { var c = wo(); if (c && V[c] && !document.hidden && !document.getElementById("wname")) hole(c, true); }, TAKT); document.addEventListener("visibilitychange", function () { var c = wo(); if (!document.hidden && c && V[c]) hole(c, true); }); }

  // ================================================================ Auf der Reise-Seite: anlegen, Haeuser sammeln, Link schicken
  function seite() {
    var a = an(), h = "", kto = K.ich(); Z.da = 1; if (!K.an() && !kto) return "<section><h3>Gleich geht es los</h3><p>Die Abstimmung mit Link wird gerade eingerichtet. Schau in ein paar Minuten noch einmal vorbei.</p></section>";
    if (!kto) return '<section><h3>Log dich zuerst ein</h3><p>Dann kannst du Häuser sammeln und den Link in eure Familiengruppe schicken. Die anderen brauchen kein Konto.</p><div class="ktun"><button type="button" class="haupt" data-tu="w_konto">Einloggen oder registrieren</button></div></section>';
    if (!Z.geladen && !Z.laedt) { Z.laedt = 1; liste().then(function (r) { Z.laedt = 0; if (r.fehler) { Z.lx = r.fehler; Z.geladen = 1; } H.neu(); }); } if (S.an && !a && !laeuft[S.an] && !Z.lx) hole(S.an).then(function (r) { if (r.fehler && r.fehler !== "weg") { Z.lx = r.fehler; H.neu(); } });
    if (S.an && !a) return "<section><p" + (Z.lx ? ">" + esc(sagt({ fehler: Z.lx })) + "</p><button type='button' class='mehrzeigen' data-tu='w_nochmal'>Noch einmal versuchen</button>" : " class='sucht'>Die Abstimmung wird geladen.</p>") + "</section>"; if (!a && !Z.geladen) return "<section><p class='sucht'>Deine Abstimmungen werden geladen.</p></section>";
    if (!a || Z.neu) return '<section><h3>So stimmt ihr ab</h3><ol class="wschritte"><li>Tippe bei einem Hotel, Airbnb oder Haus auf „Zur Abstimmung“.</li><li>Schick den Link in eure Familiengruppe.</li><li>Jeder gibt Sterne, ohne Konto. Alle sehen sofort, was vorn liegt.</li></ol><div class="ktun"><a class="haupt klein2" href="#berge">Häuser in Südtirol ansehen</a>' + (a ? '<button type="button" class="mehrzeigen" data-tu="w_zurueck">Abbrechen</button>' : "") + "</div></section>" + frueher() + '<section><h3>Leere Abstimmung anlegen</h3><div class="kform kreihe"><label>Name<input type="text" data-w="nn" maxlength="40" placeholder="Ostern in Südtirol" value="' + esc(Z.nn || "") + '"></label><button type="button" class="mehrzeigen" data-tu="w_anlegen">Anlegen</button></div></section>';
    var m = meine(a), c = chef(a), t = tage(a); if (S.l.length > 1) h += '<section class="leiste">' + H.wahl("w_an", "Abstimmung", S.an, S.l.map(function (q) { return [q.c, q.n]; })) + "</section>";
    h += "<section><h3>" + esc(a.n) + "</h3>" + (t ? '<p class="leise">' + t + "</p>" : "") + (a.h.length ? stand(a) || "<p>Noch hat niemand abgestimmt. Schick den Link in eure Gruppe.</p>" : "<p>Noch kein Haus dabei. Tippe bei einem Hotel, Airbnb oder Haus auf „Zur Abstimmung“.</p>") + '<div class="ktun">' + (a.h.length ? '<button type="button" class="haupt" data-tu="w_teile">Link in die Gruppe schicken</button><button type="button" class="mehrzeigen" data-tu="w_kopie">Link kopieren</button>' : '<a class="haupt klein2" href="#berge">Häuser in Südtirol ansehen</a>') + "</div>" + (a.h.length ? '<p class="klein">Wer den Link antippt, sieht nur diese Häuser und kann Sterne geben. Ein Konto braucht er nicht.</p>' : "") + "</section>";
    if (a.h.length) h += "<section><h3>" + mz(a.h.length, "Haus", "Häuser") + " zur Wahl</h3>" + (fehlt(a) ? '<p class="leise">' + fehlt(a) + "</p>" : "") + haeuser(a) + "</section>";
    h += '<section><h3>Eigenes Haus eintragen</h3><div class="kform"><label>Name des Hauses<input type="text" data-w="hn" maxlength="80" placeholder="Villa am Waldrand" value="' + esc(Z.hn || "") + '"></label><label>Link zum Angebot, wenn du einen hast<input type="url" data-w="hu" maxlength="400" placeholder="https://" value="' + esc(Z.hu || "") + '"></label><label>Preis oder Notiz<input type="text" data-w="hp" maxlength="100" placeholder="2.400 € für 7 Nächte, mit Sauna" value="' + esc(Z.hp || "") + '"></label><button type="button" class="mehrzeigen" data-tu="w_eigen">Haus dazutun</button></div></section>';
    var ps = a.p.filter(function (q) { return q.i !== a.chef; }); if (c && ps.length) h += '<section><h3>Wer macht mit?</h3><ul class="wleute">' + ps.map(function (q) { var n = Object.keys(q.s).length; return "<li><span><b>" + esc(q.n) + "</b> " + (n ? "hat " + mz(n, "Haus", "Häuser") + " bewertet" : "noch ohne Sterne") + '</span><button type="button" class="alslink" data-tu="w_person:' + esc(q.i) + '" aria-label="' + esc(q.n) + ' herausnehmen">' + (Z.pfrag === q.i ? "Wirklich?" : "Herausnehmen") + "</button></li>"; }).join("") + "</ul></section>";
    return h + "<section><h3>Verwalten</h3>" + (c ? '<div class="kform kreihe"><label>Name der Abstimmung<input type="text" data-w="n" maxlength="40" value="' + esc(Z.n === undefined ? a.n : Z.n) + '"></label><button type="button" class="mehrzeigen" data-tu="w_name">Ändern</button></div>' : "<p>Angelegt von " + esc(a.cn) + ".</p>") + '<div class="ktun"><button type="button" class="mehrzeigen" data-tu="w_neu">Neue Abstimmung</button><button type="button" class="mehrzeigen" data-tu="w_loesch">' + (Z.frag ? "Wirklich " + (c ? "löschen" : "aussteigen") + "?" : c ? "Löschen" : "Aussteigen") + '</button></div><p class="klein">' + (c ? "Beim Löschen gilt auch der Link nicht mehr. " : "") + "Ohne Besuch wird eine Abstimmung nach gut einem Jahr von allein gelöscht.</p></section>";
  }
  function frueher() { var l = []; try { var x = JSON.parse(localStorage.getItem("nb_wahl")); l = x && Array.isArray(x.l) ? x.l.filter(function (q) { return q && Array.isArray(q.h) && q.h.length; }) : []; } catch (e) { } return l.length ? "<section><h3>Von früher</h3><p>Diese Abstimmungen lagen bisher nur in diesem Browser. Übernimm sie, dann bekommen sie einen Link.</p><div class='ktun'>" + l.slice(0, 4).map(function (q, i) { return '<button type="button" class="mehrzeigen" data-tu="w_alt:' + i + '">' + esc(kurz(q.n, 40) || "Unser Haus") + ", " + mz(q.h.length, "Haus", "Häuser") + "</button>"; }).join("") + "</div></section>" : ""; }
  function kurzform() { var q = S.l.filter(function (x) { return x.c === S.an; })[0]; return q && q.h ? { n: q.n, h: q.h, s: q.s || 0, vorn: q.vorn || "", m: q.m || 0 } : null; }

  function anlegen(d) {                                                                   // neue Abstimmung, d = {n, von, nn, pers, h}
    var h = (d.h || []).map(function (x) { return haus(x && x.t === "m" && H && H.wandle ? H.wandle(x) : x); }).filter(Boolean).slice(0, 24); return ruf({ tu: "neu", n: kurz(d.n, 40) || "Unser Urlaub", von: d.von || "", nn: d.nn || 0, pers: d.pers || 0, h: h }).then(function (r) { if (r.fehler) { zettel(sagt(r)); return null; } var c = r.c; dazu(c, r.n, 1); nimm(c, r); Z.neu = 0; Z.nn = ""; return r; });
  }
  function rein(x, um) {                                                                  // Knopf „Zur Abstimmung“ bei einem Haus: in die laufende Abstimmung, gibt es keine, entsteht eine
    if (!K.an() && !K.ich()) { zettel("Die Abstimmung wird gerade eingerichtet. Versuch es in ein paar Minuten noch einmal."); return; } x = haus(x); if (!x) { zettel("Dieses Haus lässt sich nicht speichern."); return; } um = um || {};
    K.brauche(function () {
      if (warte) return; warte = 1; var los = Z.geladen ? Promise.resolve({}) : liste(); los.then(function () {
        if (!S.an) return anlegen({ n: um.name, von: um.von, nn: um.nn, pers: um.pers, h: [x] }).then(function (r) { if (r) zettel(x.n + " ist in der Abstimmung „" + r.n + "“."); });
        return ruf({ tu: "haus", c: S.an, h: x, von: um.von, nn: um.nn, pers: um.pers }).then(function (r) { if (r.fehler === "weg") { weg(S.an); return zettel("Die alte Abstimmung gibt es nicht mehr. Tippe noch einmal, dann entsteht eine neue."); } if (r.fehler) return zettel(sagt(r)); nimm(S.an, r); zettel(r.schon ? x.n + " ist schon in der Abstimmung." : x.n + " ist in der Abstimmung „" + r.n + "“."); });
      }).then(function () { warte = 0; H.neu(); }, function () { warte = 0; });
    });
  }
  function reinAlle(l, um) {                                                              // die ganze Merkliste auf einmal
    if (!K.an() && !K.ich()) { zettel("Die Abstimmung wird gerade eingerichtet. Versuch es in ein paar Minuten noch einmal."); return; } l = l.map(haus).filter(Boolean).slice(0, 24); um = um || {}; if (!l.length) return;
    K.brauche(function () {
      if (warte) return; warte = 1; var fertig = function (t) { warte = 0; if (t) zettel(t); H.neu(); if (S.an) H.gehe("merkliste/abstimmung"); }, los = Z.geladen ? Promise.resolve({}) : liste();
      los.then(function () {
        if (!S.an) return anlegen({ n: um.name, von: um.von, nn: um.nn, pers: um.pers, h: l }).then(function (r) { return r ? (l.length === 1 ? "1 Haus ist" : l.length + " Häuser sind") + " in der Abstimmung „" + r.n + "“." : ""; });
        var i = 0, n = 0, weiter = function () {
          if (i >= l.length) return n ? (n === 1 ? "1 Haus ist" : n + " Häuser sind") + " dazugekommen." : "Alle sind schon in der Abstimmung.";
          return ruf({ tu: "haus", c: S.an, h: l[i++], von: um.von, nn: um.nn, pers: um.pers }).then(function (r) { if (r.fehler === "weg") { weg(S.an); return "Die alte Abstimmung gibt es nicht mehr. Tippe noch einmal, dann entsteht eine neue."; } if (r.fehler) return sagt(r); if (!r.schon) n++; nimm(S.an, r); return weiter(); });
        }; return weiter();
      }).then(fertig, function () { fertig("Das ging gerade nicht. Versuch es noch einmal."); });
    });
  }
  function adr(v) { return location.origin + location.pathname.replace(/[^\/]*$/, "") + "abstimmung.html#" + v.c; }
  function einladung(v) { var R = rang(v), t = R[0] && R[0].z ? "Gerade vorn: " + R[0].x.n + " mit " + komma(R[0].m) + " von 5 Sternen.\n" : ""; return v.n + ": Welches Haus nehmen wir?\n" + t + "Tippt auf den Link und gebt den Häusern Sterne. Ihr braucht kein Konto.\n" + adr(v); }
  function kopiere(t, sag) { var ok = function () { zettel(sag); }, a2 = function () { var x = document.createElement("textarea"); x.value = t; x.style.cssText = "position:fixed;left:-99px;top:0"; document.body.appendChild(x); x.select(); var g = false; try { g = document.execCommand("copy"); } catch (e) { } x.remove(); if (g) ok(); else zettel("Kopieren geht in diesem Browser nicht."); }; if (navigator.clipboard && navigator.clipboard.writeText) return navigator.clipboard.writeText(t).then(ok, a2); a2(); }
  function teile(v) {                                                                     // Handy: das Teilen-Fenster mit WhatsApp und Co. Sonst WhatsApp im Browser und dazu eine Kopie
    var t = einladung(v), handy = navigator.share && (!W.matchMedia || matchMedia("(pointer:coarse)").matches || /Mac|iP(hone|ad)/.test(navigator.userAgent) && !/Chrome/.test(navigator.userAgent)); if (handy) return navigator.share({ title: v.n, text: t }).catch(function () { }); kopiere(t, "Text und Link sind kopiert. Füg sie in eure Gruppe ein."); W.open("https://wa.me/?text=" + encodeURIComponent(t), "_blank", "noopener");
  }

  // ================================================================ Knoepfe und Felder
  function feld(el) { Z[el.getAttribute("data-w")] = el.value; }
  function tu(k, v) {
    var a = Z.el ? V[Z.c] : an(), c = a && a.c; if (k !== "w_loesch") Z.frag = 0; if (k !== "w_person") Z.pfrag = "";
    if (k === "w_p") { var i = v.indexOf(":"); if (a) stern(c, v.slice(i + 1), +v.slice(0, i)); return true; } if (k === "w_teile") { if (a) teile(a); return true; } if (k === "w_kopie") { if (a) kopiere(adr(a), "Der Link ist kopiert."); return true; }
    if (k === "w_konto") { K.brauche(function () { if (Z.el) tu("w_mit"); else { Z.geladen = 0; H.neu(); } }); return true; } if (k === "w_neuladen") { location.reload(); return true; }
    if (k === "w_mit") { ruf({ tu: "dabei", c: Z.c }).then(function (r) { if (r.fehler) return zettel(sagt(r)); vergissGast(Z.c); nimm(Z.c, r); dazu(Z.c, r.n, r.chef === r.ich); location.href = "reisen.html#merkliste/abstimmung"; }); return true; }
    if (!H) return false; if (k === "w_nochmal") { Z.lx = ""; Z.geladen = 0; } else if (k === "w_neu") Z.neu = 1; else if (k === "w_zurueck") Z.neu = 0; else if (k === "w_anlegen") { anlegen({ n: Z.nn }).then(H.neu); return true; } else if (k === "w_alt") { var x = null; try { x = JSON.parse(localStorage.getItem("nb_wahl")); } catch (e) { } if (x && x.l && x.l[+v]) anlegen(x.l[+v]).then(function (r) { if (!r) return; x.l.splice(+v, 1); try { localStorage.setItem("nb_wahl", JSON.stringify(x)); } catch (e) { } zettel("Übernommen. Jetzt kannst du den Link schicken."); H.neu(); }); return true; }
    else if (!a) return true;
    else if (k === "w_eigen") { var n = kurz(Z.hn, 80); if (!n) { zettel("Schreib den Namen des Hauses in das Feld."); return true; } if (Z.hu && !adresse(Z.hu)) { zettel("Der Link sieht nicht richtig aus. Er beginnt meistens mit https."); return true; } var e_ = haus({ t: "e", n: n, u: Z.hu, p: Z.hp }); ruf({ tu: "haus", c: c, h: e_ }).then(function (r) { if (r.fehler) return zettel(sagt(r)); Z.hn = Z.hu = Z.hp = ""; nimm(c, r); zettel(n + " ist in der Abstimmung."); H.neu(); }); return true; }
    else if (k === "w_weg") { ruf({ tu: "hausweg", c: c, k: v }).then(function (r) { if (r.fehler) zettel(sagt(r)); else { nimm(c, r); zettel("Herausgenommen."); } H.neu(); }); return true; }
    else if (k === "w_name") { var nn = kurz(Z.n, 40); if (!nn || nn === a.n) return true; ruf({ tu: "name", c: c, n: nn }).then(function (r) { if (r.fehler) return zettel(sagt(r)); Z.n = undefined; nimm(c, r); H.neu(); }); return true; }
    else if (k === "w_person") { if (Z.pfrag !== v) Z.pfrag = v; else { Z.pfrag = ""; ruf({ tu: "person", c: c, i: v }).then(function (r) { if (r.fehler) zettel(sagt(r)); else nimm(c, r); H.neu(); }); return true; } }
    else if (k === "w_loesch") { if (!Z.frag) Z.frag = 1; else { Z.frag = 0; ruf({ tu: chef(a) ? "loeschen" : "raus", c: c }).then(function (r) { if (r.fehler) return zettel(sagt(r)); weg(c); zettel(chef(a) ? "Gelöscht." : "Du bist nicht mehr dabei."); H.neu(); }); return true; } } else return false;
    H.neu(); return true;
  }
  function setze(k, v) { if (k === "w_an" && CODE.test(v)) { S.an = v; Z.n = undefined; Z.lx = ""; merke(); } H.neu(); }
  function aus(b) { var d = alt(b); if (!d) { zettel("Dieser Link ist nicht vollständig."); return false; } K.brauche(function () { anlegen(d).then(function (r) { if (r) zettel("Die Abstimmung ist übernommen. Jetzt hat sie einen neuen Link."); H.neu(); }); }); return true; }

  return {
    start: function (h) { H = h; lies(); takten(function () { return H.auf && H.auf() ? S.an : ""; }); addEventListener("nbkonto", function () { if (!K.ich()) { S = { an: "", l: [] }; V = {}; merke(); } Z.geladen = 0; H.neu(); }); }, allein: allein,
    seite: seite, fuelle: function (el) { ersetze(el, seite()); }, tu: tu, setze: setze, feld: feld, rein: rein, reinAlle: reinAlle, aus: aus, kurz: kurzform, name: function () { var a = kurzform(); return a ? a.n : ""; }, rechnen: { haus: haus, alt: alt, rang: rang, adresse: adresse, tage: tage }
  };
})();
if (typeof module !== "undefined") module.exports = NBWahl;
