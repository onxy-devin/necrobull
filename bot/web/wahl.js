/* NecroBull: Familien-Abstimmung. Haeuser sammeln, einen Link in die Familiengruppe schicken, jeder gibt 1 bis 5 Sterne, schreibt etwas dazu und tippt an, wann er Zeit hat. Alle sehen alles.
   Die Abstimmung liegt beim Dienst (bot/ki_dienst/konto.js). Wer den Link hat, sieht nur diese Haeuser und macht mit, ein Konto braucht er dafuer nicht. Haeuser hineintun kann, wer eingeloggt ist.
   Dieselbe Ansicht laeuft an zwei Stellen: auf der Reise-Seite (Merkliste, NBWahl.start) und auf abstimmung.html, der Seite hinter dem Link (NBWahl.allein). */
var NBWahl = (function () {
  "use strict";
  var W = typeof window === "undefined" ? {} : window, K = W.NBKonto, H = null, S = { an: "", l: [], zu: "" }, V = {}, G = {}, Z = {}, ART = "hbve", NB = "\u00a0", TAKT = 9000, CODE = /^[a-z2-9]{12}$/, laeuft = {}, geht = {}, warte = 0, NEU = {};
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
  function lies() { try { var x = JSON.parse(localStorage.getItem("nb_abst")); if (x && Array.isArray(x.l)) S = { an: CODE.test(x.an) ? x.an : "", zu: CODE.test(x.zu) ? x.zu : "", t: +x.t || 0, l: x.l.filter(function (q) { return q && CODE.test(q.c); }) }; } catch (e) { } try { G = JSON.parse(localStorage.getItem("nb_gast")) || {}; } catch (e) { G = {}; } }
  function merke() { try { localStorage.setItem("nb_abst", JSON.stringify(S)); } catch (e) { } streifen(); schilder(); }
  function merkeGast(c, r) { G[c] = { g: r.g, i: r.ich, n: (r.p.filter(function (q) { return q.i === r.ich; })[0] || {}).n }; try { localStorage.setItem("nb_gast", JSON.stringify(G)); } catch (e) { } }
  function vergissGast(c) { delete G[c]; try { localStorage.setItem("nb_gast", JSON.stringify(G)); } catch (e) { } }
  function ich(v) { var k = K && K.ich(), a = k && "k" + k.id, g = G[v.c] && G[v.c].i, da = function (i) { return i && v.p.some(function (q) { return q.i === i; }); }; return da(a) ? a : !k && da(g) ? g : ""; }
  function meine(v) { var i = ich(v); return v.p.filter(function (q) { return q.i === i; })[0] || null; }
  function chef(v) { var k = K && K.ich(); return !!k && v.chef === "k" + k.id; }
  function ruf(a) { var g = G[a.c]; if (g && !a.g) a.g = g.g; return K.ruf("/wahl", a); }
  function mehr() { return K && K.kann && K.kann() > 1; }                                 // kann der Dienst schon Saetze, Kalender und Figuren?
  function sagt(r) { return { vielk: "Fünf Sätze je Haus sind genug. Lösch erst einen alten.", leer: "Schreib erst etwas in das Feld.", weg: "Diese Abstimmung gibt es nicht mehr.", vieleh: "Mehr als 24 Häuser passen nicht hinein. Nimm erst eins heraus.", vielew: "Mehr als 20 Abstimmungen gehen nicht. Lösch erst eine alte.", haus: "Dieses Haus lässt sich nicht speichern.", darf: "Das darf nur, wer die Abstimmung angelegt hat.", voll: "Hier machen schon 40 Leute mit, mehr gehen nicht.", bremse: "Einen Moment, das ging zu schnell. Versuch es gleich noch einmal.", wer: "Sag erst, wie du heißt." }[r.fehler] || K.sagt(r); }
  function nimm(c, r) {                                                                   // Antwort des Dienstes uebernehmen. Rueckgabe: was es Neues von den anderen gibt
    if (r.gleich || r.fehler) return []; r.c = c; r.k = r.k || []; var a = V[c], i, neu = [], aus = []; V[c] = r; i = ich(r); if (a) { r.p.forEach(function (q) { var x = a.p.filter(function (y) { return y.i === q.i; })[0]; if (q.i !== i && Object.keys(q.s).length && (!x || JSON.stringify(x.s) !== JSON.stringify(q.s))) neu.push(q.n); }); if (neu.length) aus.push("Neue Sterne von " + neu.join(", ") + "."); r.k.forEach(function (x) { if (x.p !== i && !a.k.some(function (y) { return y.i === x.i; })) aus.push(wer(r, x.p) + " schreibt zu " + hausname(r, x.h) + ": " + x.x); }); } zusammen(r); return aus;
  }
  function wer(v, i) { var q = v.p.filter(function (y) { return y.i === i; })[0]; return q ? q.n : "Jemand"; } function hausname(v, k) { var x = v.h.filter(function (y) { return y.k === k; })[0]; return x ? x.n : "einem Haus"; } function gs(q) { return K.gesicht ? K.gesicht(q.f, q.n, q.i) : ""; }
  function zusammen(v) {                                                                  // kurzer Stand fuer die Startseite, die Merkliste und die KI
    var x = S.l.filter(function (q) { return q.c === v.c; })[0]; if (!x) return; var R = rang(v); x.n = v.n; x.h = v.h.length; x.s = dabei(v).length; x.vorn = R[0] && R[0].z ? R[0].x.n : ""; x.m = R[0] && R[0].z ? Math.round(R[0].m * 10) / 10 : 0; x.ks = v.h.map(function (y) { return y.k; }); merke();
  }
  function weg(c) { S.l = S.l.filter(function (q) { return q.c !== c; }); delete V[c]; if (S.an === c) S.an = S.l[0] ? S.l[0].c : ""; merke(); }
  function dazu(c, n, ch) { if (!S.l.some(function (q) { return q.c === c; })) S.l.unshift({ c: c, n: n, chef: ch ? 1 : 0 }); S.an = c; S.t = NEU[c] = Date.now(); merke(); }
  // Wer den Familien-Link antippt, ist dabei: „Zur Abstimmung“ legt Haeuser ab dann in genau diese Abstimmung. Ohne Konto merkt sich das Geraet den Link bis zum Einloggen (S.zu).
  function einlass(c) {
    if (!K.ich()) { S.zu = c; merke(); return Promise.resolve({ fehler: "raus" }); } if (geht[c]) return geht[c];
    return geht[c] = ruf({ tu: "dabei", c: c }).then(function (r) { delete geht[c]; if (r.fehler) { if (S.zu === c && r.fehler !== "raus" && r.fehler !== "netz") S.zu = ""; else if (r.fehler === "raus") S.zu = c; merke(); return r; } vergissGast(c); S.zu = ""; nimm(c, r); dazu(c, r.n, r.chef === r.ich); return r; });
  }
  function bereit() { return (S.zu && K.ich() ? einlass(S.zu) : Promise.resolve({})).then(function () { return Z.geladen && S.an ? {} : liste(); }); }          // vor jedem Ablegen: erst der Link, dann die Liste des Kontos
  function streifen() { var e = W.document && document.getElementById("wziel"); if (e && H) { var h = ziel(); if (e.innerHTML !== h) e.innerHTML = h; } }
  function hier() { return K && K.ich() && S.l.filter(function (x) { return x.c === S.an; })[0] || null; }
  function ziel() {                                                                       // oben auf der Reise-Seite: in welchen Ordner es gerade geht. Gibt es keinen, legt man ihn hier an
    var q = hier(), z = function (a, b) { return H.I.note + "<span><b>" + a + "</b><span>" + b + "</span></span>" + H.I.re; }; if (!H || !K || !K.ich() || !K.an()) return "";
    return q ? '<a class="bergknopf wziel" href="#merkliste/abstimmung">' + z(esc(q.n), "Hier landet, was du mit „Zur Abstimmung“ antippst") + "</a>" : Z.geladen ? '<button type="button" class="bergknopf wziel" data-tu="w_neu">' + z("Neue Abstimmung", "Ordner benennen, Link in die Gruppe schicken") + "</button>" : "";
  }
  function drin(k) { var q = hier(); return !!(q && q.ks && q.ks.indexOf(k) >= 0); }          // k = Art und Nummer, zum Beispiel h2948191
  function schild(k) { return drin(k) ? "In der Abstimmung" : "Zur Abstimmung"; }
  function schilder() { if (H) Array.prototype.forEach.call(document.querySelectorAll('[data-tu^="inwahl:"],[data-tu^="b_wahl:h:"],[data-tu^="b_wahl:b:"]'), function (b) { var q = b.getAttribute("data-tu").split(":"), k = q[1] + q[2], x = schild(k); if (b.textContent !== x) b.textContent = x; b.setAttribute("aria-pressed", drin(k)); }); }
  function hole(c, still) {                                                               // eine Abstimmung laden oder nachsehen, ob es Neues gibt
    if (laeuft[c]) return laeuft[c]; return laeuft[c] = (V[c] ? K.ruf("/wahl", { tu: "lies", c: c, v: V[c].v }, true) : ruf({ tu: "lies", c: c })).then(function (r) { delete laeuft[c]; if (r.fehler === "weg") { weg(c); Z.fort = 1; if (H) H.neu(); return r; } var neu = nimm(c, r); if (neu.length && still) zettel(neu[neu.length - 1]); if (!r.gleich && !r.fehler) male(); return r; });
  }
  function uebernimm(l) {                                                                 // die Abstimmungen des Kontos, auch die von anderen Geraeten. Was hier gerade erst dazukam, kennt eine aeltere Antwort noch nicht
    var a = S.l; S.l = l.map(function (q) { var x = a.filter(function (y) { return y.c === q.c; })[0] || {}; return { c: q.c, n: q.n, chef: q.chef, h: x.h, s: x.s, vorn: x.vorn, m: x.m, ks: x.ks }; }); a.forEach(function (q) { if (NEU[q.c] > Date.now() - 2e4 && !S.l.some(function (y) { return y.c === q.c; })) S.l.unshift(q); });
    if (l[0] && S.t && l[0].t > S.t + 6e4) S.an = l[0].c; if (l[0]) S.t = Math.max(S.t || 0, l[0].t || 0); if (!S.l.some(function (q) { return q.c === S.an; })) S.an = S.l[0] ? S.l[0].c : ""; Z.geladen = 1; Z.lz = Date.now(); merke();          // auf einem anderen Geraet einem neueren Link gefolgt: dann gilt der
  }
  function liste() { return K.ruf("/konto", { tu: "ich" }).then(function (r) { if (!r.fehler) uebernimm(r.l); return r; }); }
  function an() { return V[S.an] || null; }
  function zettel(t) { if (H && H.zettel) H.zettel(t); else K.zettel(t); }
  function gleich() { if (Z.el) maleAllein(); else if (H) H.neu(); }
  function male() { var f = document.activeElement; if (f && f.getAttribute && f.getAttribute("data-w")) { if (!Z.spaeter) { Z.spaeter = 1; f.addEventListener("blur", function () { Z.spaeter = 0; setTimeout(gleich, 150); }, { once: true }); } } else gleich(); }          // wer gerade tippt, wird nicht unterbrochen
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
    var x = q.x, m = meine(v), w = m && m.s[x.k] || 0, d = new Date(x.a || 0); return '<li class="whaus' + (vorn ? " vorn" : "") + '" data-haus="' + esc(x.k) + '">' + bild(v, x) + '<div class="wtext"><div class="wkopf"><h4>' + esc(x.n) + "</h4>" + (q.z ? '<b class="wpkt" aria-label="' + komma(q.m) + ' von 5 Sternen">' + komma(q.m) + "</b>" : "") + "</div>" + (x.o ? "<p>" + esc(x.o) + "</p>" : "") + (x.p ? '<p class="wpreis"><b>' + esc(x.p) + "</b>" + (x.a && /€/.test(x.p) ? ", Stand " + d.getDate() + "." + (d.getMonth() + 1) + "." : "") + "</p>" : "") + (x.x ? '<p class="wdabei">' + esc(x.x) + "</p>" : "") + (x.g ? "<p>" + esc(x.g) + "</p>" : "") + (x.vn ? "<p>Hineingelegt von " + esc(x.vn) + "</p>" : "") + '<p class="wlinks">' + links(v, x) + (window.NBAnfrage && !Z.el ? '<button type="button" data-tu="w_anfrage:' + esc(x.k) + '">Anfrage schreiben</button>' : "") + "</p>" + sterne(x.k, w, x.n) + '<p class="wwer">' + (q.z ? q.l.map(function (s) { return "<span>" + gs(s) + esc(s.n) + NB + s.s[x.k] + "</span>"; }).join("") : "Noch keine Sterne") + "</p>" + saetze(v, x) + "</div>" + (darf ? '<button type="button" class="wweg" data-tu="w_weg:' + esc(x.k) + '" aria-label="' + esc(x.n) + ' herausnehmen">' + I.x + "</button>" : "") + "</li>";
  }
  function saetze(v, x) {                                                                 // was die anderen dazu schreiben, und ein Feld fuer den eigenen Satz
    var i = ich(v), c = chef(v), l = (v.k || []).filter(function (y) { return y.h === x.k; }), w = Z["s:" + x.k] || ""; if (!mehr() && !l.length) return "";
    return (l.length ? '<ul class="wsaetze">' + l.map(function (y) { var q = v.p.filter(function (p) { return p.i === y.p; })[0] || { n: "Jemand", i: y.p }; return "<li>" + gs(q) + "<p><b>" + esc(q.n) + "</b> " + esc(y.x) + "</p>" + (y.p === i || c && !Z.el ? '<button type="button" data-tu="w_satzweg:' + esc(y.i) + '" aria-label="Satz von ' + esc(q.n) + ' löschen">' + I.x + "</button>" : "") + "</li>"; }).join("") + "</ul>" : "") +
      (mehr() ? '<div class="wschreib"><input type="text" data-w="s:' + esc(x.k) + '" maxlength="200" placeholder="Schreib etwas dazu" aria-label="Etwas zu ' + esc(x.n) + ' schreiben" autocomplete="off" enterkeyhint="send" value="' + esc(w) + '"><button type="button" data-tu="w_satz:' + esc(x.k) + '">Senden</button></div>' : "");
  }

  function stand(v) {                                                                     // wer vorn liegt und die Balken
    var R = rang(v), st = dabei(v), mit = R.filter(function (q) { return q.z; }), klar = st.length > 1 && mit[0] && (!mit[1] || mit[0].m > mit[1].m); if (!mit.length) return "";
    return '<p class="wvorn">' + (klar ? "Vorn liegt " : "Gerade oben: ") + "<b>" + esc(mit[0].x.n) + "</b> mit " + komma(mit[0].m) + " von 5 Sternen.</p>" + (mit.length > 1 ? '<ol class="wrang">' + mit.map(function (q) { return "<li><span>" + esc(q.x.n) + '</span><i style="--x:' + (q.m / 5).toFixed(3) + '"></i><b>' + komma(q.m) + "</b></li>"; }).join("") + "</ol>" : "") + '<p class="wmit">' + (st.length === 1 ? "Bisher hat nur " + esc(st[0].n) + " abgestimmt." : "Abgestimmt haben " + st.length + " Personen: " + st.map(function (q) { return esc(q.n); }).join(", ") + ".") + "</p>";
  }
  function haeuser(v) { var R = rang(v), m = meine(v), c = chef(v), i = ich(v); return '<ul class="whaeuser">' + R.slice().sort(function (a, b) { return a.nr - b.nr; }).map(function (q) { return karte(v, q, q === R[0] && q.z, !Z.el && (c || q.x.vi === i && !!m)); }).join("") + "</ul>"; }
  function fehlt(v) { var m = meine(v), n = v.h.filter(function (x) { return !(m && m.s[x.k]); }).length; return !v.h.length ? "" : !n ? "Du hast alle Häuser bewertet." : m && n < v.h.length ? "Dir " + (n === 1 ? "fehlt noch ein Haus" : "fehlen noch " + n + " Häuser") + "." : ""; }

  // ================================================================ Sterne geben, etwas dazu schreiben
  function tue(c, a) {                                                                    // a = {tu: stern | satz | satzweg, …}. Wer noch keinen Namen hat, wird erst danach gefragt
    var v = V[c], m = v && meine(v), frag = function () { Z.offen = { c: c, a: a }; frageName(); return Promise.resolve(null); }; if (!v) return Promise.resolve(null); if (!m && !(K.ich && K.ich())) return frag(); var x = { c: c }; Object.keys(a).forEach(function (k) { x[k] = a[k]; });
    return ruf(x).then(function (r) { if (r.fehler === "weg") { weg(c); Z.fort = 1; } if (r.fehler === "wer") { vergissGast(c); male(); return frag(); } if (r.fehler) zettel(sagt(r)); else { nimm(c, r); if (K.ich()) dazu(c, r.n, r.chef === r.ich); zusammen(V[c]); } return r; });
  }
  function stern(c, k, p) {
    var v = V[c], m = v && meine(v); if (!v) return; if (m && m.s[k] === p) p = 0; var war = m ? m.s[k] : 0; if (m) { if (p) m.s[k] = p; else delete m.s[k]; male(); }          // gleich zeigen, der Dienst bestaetigt danach
    return tue(c, { tu: "stern", k: k, p: p }).then(function (r) { if (r && r.fehler && m) { if (war) m.s[k] = war; else delete m.s[k]; } if (r) male(); });
  }
  function satz(c, k) {
    var f = document.activeElement, x = kurz(Z["s:" + k], 200); if (!x) { zettel("Schreib erst etwas in das Feld."); return; } if (f && f.getAttribute("data-w")) f.blur(); return tue(c, { tu: "satz", k: k, x: x }).then(function (r) { if (r && !r.fehler) Z["s:" + k] = ""; if (r) gleich(); });
  }
  function fenster(h, zu_) {                                                               // kleines Fenster hinter dem Link: Name oder Figur
    var d = document, alt_ = d.getElementById("wname"); if (alt_) alt_.remove(); var e = d.createElement("div"); e.id = "wname"; e.setAttribute("role", "dialog"); e.setAttribute("aria-modal", "true"); e.setAttribute("aria-labelledby", "wnamet"); e.innerHTML = "<form novalidate>" + h + "</form>"; d.body.appendChild(e);
    var zu = function () { e.remove(); if (zu_) zu_(); }; e.addEventListener("click", function (ev) { if (ev.target === e || ev.target.getAttribute && ev.target.getAttribute("data-w") === "zu") zu(); }); e.addEventListener("keydown", function (ev) { if (ev.key === "Escape") { ev.stopPropagation(); zu(); } }); return e;
  }
  function figurAn(e) { var b = e.querySelector(".figuren [aria-pressed=true]"); return b ? +b.getAttribute("data-fig") : -1; }
  function frageName() {                                                                  // nur hinter dem Link: einmal Name und Figur, danach merkt sich das Geraet, wer man ist
    var zufall = Math.floor(Math.random() * 24), selbst = 0, e = fenster('<h2 id="wnamet">Wie heißt du?</h2><p>Alle in der Abstimmung sehen deinen Namen' + (mehr() ? ", deine Figur" : "") + ' und deine Antworten.</p><label class="nurvorlesen" for="wnamef">Dein Name</label><input id="wnamef" type="text" maxlength="24" placeholder="Zum Beispiel Oma" autocomplete="given-name" autocapitalize="words" enterkeyhint="done">' + (mehr() ? K.figuren(zufall) : "") + '<p class="wfehler" role="alert"></p><button type="submit" class="whaupt">Speichern</button><button type="button" class="wleer" data-w="zu">Abbrechen</button><p class="wklein">Du hast schon ein Konto? <button type="button" data-w="rein">Einloggen</button></p>', function () { Z.offen = null; });
    var f = e.querySelector("input"), fe = e.querySelector(".wfehler"), los = e.querySelector(".whaupt"), reihe = e.querySelector(".figuren"), zeig = function (n) { if (!reihe) return; Array.prototype.forEach.call(reihe.children, function (b) { b.setAttribute("aria-pressed", +b.getAttribute("data-fig") === n); }); var b = reihe.children[n]; if (b) reihe.scrollLeft = b.offsetLeft - reihe.clientWidth / 2 + b.offsetWidth / 2; }; zeig(zufall); f.focus({ preventScroll: true });
    if (reihe) reihe.addEventListener("click", function () { selbst = 1; }); f.addEventListener("input", function () { if (selbst) return; var n = kurz(f.value, 24); zeig(/^(oma|omi|großm|opa|opi|großv)/i.test(n) ? K.nummer(-1, n) : zufall); });          // schreibt jemand „Oma“, ist die Oma schon ausgesucht
    e.addEventListener("click", function (ev) { if (ev.target.getAttribute && ev.target.getAttribute("data-w") === "rein") { var o = Z.offen; e.remove(); K.brauche(function () { if (o) tue(o.c, o.a).then(function () { gleich(); }); }, "rein"); } });
    e.querySelector("form").addEventListener("submit", function (ev) {
      ev.preventDefault(); var n = kurz(f.value, 24), o = Z.offen, x; if (!n) { fe.textContent = "Schreib deinen Namen in das Feld."; f.focus(); return; } if (!o) return e.remove(); los.disabled = true; fe.textContent = ""; x = { tu: "gast", c: o.c, n: n }; ["k", "p", "x"].forEach(function (k) { if (o.a[k] !== undefined) x[k] = o.a[k]; }); if (mehr() && figurAn(e) >= 0) x.f = figurAn(e);
      K.ruf("/wahl", x, true).then(function (r) { los.disabled = false; if (r.fehler) { fe.textContent = r.fehler === "name" ? n + " ist schon dabei. Bist du das auf einem anderen Gerät? Dann schreib zum Beispiel „" + n + " 2“." : r.fehler === "nameform" ? "Schreib deinen Namen in das Feld." : sagt(r); f.focus(); return; } Z.offen = null; merkeGast(o.c, r); delete r.g; nimm(o.c, r); if (o.a.x) Z["s:" + o.a.k] = ""; e.remove(); gleich(); K.zettel("Danke, " + n + ". Das ist gespeichert."); });
    });
  }
  function frageFigur() {
    var v = V[Z.c], m = v && meine(v); if (!m) return; if (K.ich()) return K.auf("figur"); var e = fenster('<h2 id="wnamet">Welche Figur bist du?</h2><p>So sehen dich die anderen.</p>' + K.figuren(K.nummer(m.f, m.n, m.i)) + '<button type="submit" class="whaupt">Fertig</button>'); e.classList.add("gross");
    e.querySelector("form").addEventListener("submit", function (ev) { ev.preventDefault(); var n = figurAn(e); e.remove(); if (n < 0 || n === m.f) return; m.f = n; gleich(); K.zettel(K.gruss(n)); ruf({ tu: "figur", c: Z.c, f: n }).then(function (r) { if (r.fehler) zettel(sagt(r)); else nimm(Z.c, r); gleich(); }); });
  }

  // ================================================================ Seite hinter dem Link (abstimmung.html): nur diese Abstimmung, sonst nichts
  function allein(el) {
    lies(); Z.el = el; var c = String(location.hash).replace(/^#/, "").trim().toLowerCase(); Z.c = CODE.test(c) ? c : ""; addEventListener("hashchange", function () { location.reload(); }); addEventListener("nbkonto", function () { var c = Z.c; if (c && V[c] && K.ich()) einlass(c).then(male); male(); });
    el.addEventListener("click", klick); el.addEventListener("input", function (e) { if (e.target.getAttribute("data-w")) feld(e.target); }); el.addEventListener("keydown", function (e) { var k = e.target.getAttribute && e.target.getAttribute("data-w"); if (e.key === "Enter" && /^s:/.test(k || "")) { e.preventDefault(); tu("w_satz", k.slice(2)); } }); maleAllein(); if (Z.c) hole(Z.c).then(function (r) { if (r.fehler) { Z.x = r.fehler; maleAllein(); } else einlass(Z.c).then(male); document.body.classList.add("bereit"); }); else document.body.classList.add("bereit"); takten(function () { return Z.c; });
  }
  function maleAllein() {
    var v = V[Z.c], el = Z.el, h = "", f = document.activeElement, k = f && el.contains(f) && f.getAttribute("data-tu"), y = scrollY; if (!Z.c || Z.fort || Z.x === "weg") h = '<section class="wleer2"><h1>Hier ist keine Abstimmung</h1><p>' + (Z.c ? "Diese Abstimmung wurde gelöscht." : "In dem Link fehlt etwas.") + " Lass dir den Link aus eurer Gruppe noch einmal schicken.</p></section>";
    else if (!v && Z.x) h = '<section class="wleer2"><h1>Gerade keine Verbindung</h1><p>' + esc(sagt({ fehler: Z.x })) + '</p><button type="button" class="whaupt" data-tu="w_neuladen">Noch einmal</button></section>'; else if (!v) h = '<section class="wleer2"><p class="wsucht">Die Abstimmung wird geladen.</p></section>';
    else {
      var m = meine(v), t = tage(v), kto = K.ich(), off = offenes(v), nh = off.length; document.title = v.n + ", Familien-Abstimmung";
      h = '<header class="wtitel"><p>Familien-Abstimmung</p><h1>' + esc(v.n) + "</h1>" + (t ? "<p>" + t + "</p>" : "") + '<p class="wsatz">' + (v.h.length ? "Welches Haus nehmen wir? Gib jedem Haus 1 bis 5 Sterne." : "Hier ist noch kein Haus drin. Such das erste aus!") + "</p></header>" + (dabei(v).length ? '<section class="wstand">' + stand(v) + "</section>" : "") + (m ? '<p class="wich">' + (mehr() ? '<button type="button" data-tu="w_figur" aria-label="Andere Figur aussuchen">' + gs(m) + "</button>" : "") + "<span>Du stimmst als <b>" + esc(m.n) + "</b> ab.</span></p>" : "") + '<section class="wdrin"><p>' + (kto ? "<b>Du bist dabei.</b> " : "") + "Such ein Hotel oder Airbnb und tippe dort auf „Zur Abstimmung“. Dann steht es hier." + (kto ? "" : " Dafür loggst du dich einmal ein.") + '</p><button type="button" class="' + (v.h.length ? "wleer" : "whaupt") + '" data-tu="w_mit">Hotel oder Airbnb suchen</button></section>' + haeuser(v) +
        '<footer class="wfuss"><div class="wtun"><button type="button" class="wleer" data-tu="w_teile">Link weiterschicken</button></div><p>' + (kto ? "Du bist als " + esc(kto.name) + " eingeloggt." : "Zum Abstimmen brauchst du kein Konto.") + " Wer diesen Link hat, sieht diese Häuser, die Namen und alle Antworten.</p></footer>" + (off.length ? '<div class="wleiste"><p>' + (m ? "Noch " : "") + mz(nh, "Haus", "Häuser") + (m ? "" : off.length > 1 ? " warten auf dich" : " wartet auf dich") + '</p><button type="button" data-tu="w_weiter">' + (m ? "Weiter" : "Los") + "</button></div>" : ""); if (Z.offenwar && !off.length && m) K.zettel("Alles beantwortet. Danke, " + m.n + "!"); Z.offenwar = off.length; document.body.classList.toggle("mitleiste", !!off.length);
    }
    ersetze(el, h); if (k) { var n = Array.prototype.filter.call(el.querySelectorAll("[data-tu]"), function (q) { return q.getAttribute("data-tu") === k; })[0]; if (n) n.focus({ preventScroll: true }); } if (y && scrollY !== y) scrollTo(0, y);
  }
  function offenes(v) { var m = meine(v), l = v.h.filter(function (x) { return !(m && m.s[x.k]); }).map(function (x) { return '[data-haus="' + x.k + '"]'; }); return l; }          // was hinter dem Link noch fehlt
  function weiter(v) { var l = offenes(v).map(function (x) { return document.querySelector(x); }).filter(Boolean), n = l.filter(function (e) { return e.getBoundingClientRect().top > 90; })[0] || l[0]; if (n) n.scrollIntoView({ block: "start", behavior: W.matchMedia && matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth" }); }
  function bilder(el) { Array.prototype.forEach.call(el.querySelectorAll(".wbild img"), function (i) { var da = function () { if (i.naturalWidth > 40) i.classList.add("da"); }; if (i.complete) da(); else i.addEventListener("load", da); }); }
  function klick(e) { var k = e.target.closest && e.target.closest("[data-tu]"); if (!k) return; e.preventDefault(); var t = k.getAttribute("data-tu"), i = t.indexOf(":"); tu(i < 0 ? t : t.slice(0, i), i < 0 ? "" : t.slice(i + 1)); }
  function takten(wo) { setInterval(function () { var c = wo(); if (c && V[c] && !document.hidden && !document.getElementById("wname")) hole(c, true); }, TAKT); document.addEventListener("visibilitychange", function () { var c = wo(); if (!document.hidden && c && V[c]) hole(c, true); }); }

  // ================================================================ Auf der Reise-Seite: anlegen, Haeuser sammeln, Link schicken
  function seite() {
    var a = an(), h = "", kto = K.ich(); Z.da = 1; if (!K.an() && !kto) return "<section><h3>Gleich geht es los</h3><p>Die Abstimmung mit Link wird gerade eingerichtet. Schau in ein paar Minuten noch einmal vorbei.</p></section>";
    if (!kto) return '<section><h3>Log dich zuerst ein</h3><p>Dann kannst du einen Ordner anlegen und den Link in eure Gruppe schicken.</p><div class="ktun"><button type="button" class="haupt" data-tu="w_konto">Einloggen oder registrieren</button></div></section>';
    if ((!Z.geladen || !S.an && Date.now() - (Z.lz || 0) > 15000) && !Z.laedt) { Z.laedt = 1; Z.lz = Date.now(); liste().then(function (r) { Z.laedt = 0; if (r.fehler) { Z.lx = r.fehler; Z.geladen = 1; } H.neu(); }); } if (S.an && !a && !laeuft[S.an] && !Z.lx) hole(S.an).then(function (r) { if (r.fehler && r.fehler !== "weg") { Z.lx = r.fehler; H.neu(); } });
    if (S.an && !a) return "<section><p" + (Z.lx ? ">" + esc(sagt({ fehler: Z.lx })) + "</p><button type='button' class='mehrzeigen' data-tu='w_nochmal'>Noch einmal versuchen</button>" : " class='sucht'>Die Abstimmung wird geladen.</p>") + "</section>"; if (!a && !Z.geladen) return "<section><p class='sucht'>Deine Abstimmungen werden geladen.</p></section>";
    if (!a) return '<section><h3>So geht es</h3><ol class="wschritte"><li>Tippe auf „Neue Abstimmung“ und gib dem Ordner einen Namen.</li><li>Du bekommst sofort einen Link. Schick ihn in eure Gruppe.</li><li>Wer ihn antippt, ist dabei. Alle suchen Hotels und Airbnbs und tippen dort auf „Zur Abstimmung“.</li></ol><div class="ktun"><button type="button" class="haupt" data-tu="w_neu">Neue Abstimmung</button><button type="button" class="mehrzeigen" data-tu="w_link">Familien-Link einfügen</button></div></section>' + frueher();
    var c = chef(a), t = tage(a); h += '<section class="leiste">' + (S.l.length > 1 ? H.wahl("w_an", "Ordner", S.an, S.l.map(function (q) { return [q.c, q.n]; })) : "") + '<button type="button" class="mehrzeigen" data-tu="w_neu">Neue Abstimmung</button></section>';
    h += "<section><h3>" + esc(a.n) + "</h3>" + (c ? "" : '<p class="leise">Angelegt von ' + esc(a.cn) + ".</p>") + adrText(a) + '<div class="ktun"><button type="button" class="haupt" data-tu="w_teile">Link in die Gruppe schicken</button><button type="button" class="mehrzeigen" data-tu="w_kopie">Link kopieren</button></div><p class="klein">Wer den Link antippt, ist dabei. Alle können Sterne geben und mit „Zur Abstimmung“ selbst Häuser hineinlegen.</p></section>';
    h += "<section><h3>" + (a.h.length ? mz(a.h.length, "Haus", "Häuser") + " zur Wahl" : "Noch kein Haus drin") + "</h3>" + (a.h.length ? (t ? '<p class="leise">' + t + "</p>" : "") + (stand(a) || "<p>Noch hat niemand abgestimmt.</p>") + (fehlt(a) ? '<p class="leise">' + fehlt(a) + "</p>" : "") : "<p>Such ganz normal nach einem Hotel oder Airbnb und tippe dort auf „Zur Abstimmung“. Dann steht es hier.</p>") + '<div class="ktun"><a class="' + (a.h.length ? "mehrzeigen" : "haupt klein2") + '" href="#">Hotel oder Airbnb suchen</a></div>' + (a.h.length ? haeuser(a) : "") + "</section>";
    var ps = a.p.filter(function (q) { return q.i !== a.chef; }); if (c && ps.length) h += '<section><h3>Wer ist dabei?</h3><ul class="wleute">' + ps.map(function (q) { var n = Object.keys(q.s).length; return "<li><span><b>" + esc(q.n) + "</b> " + (n ? "hat " + mz(n, "Haus", "Häuser") + " bewertet" : "noch ohne Sterne") + '</span><button type="button" class="alslink" data-tu="w_person:' + esc(q.i) + '" aria-label="' + esc(q.n) + ' herausnehmen">' + (Z.pfrag === q.i ? "Wirklich?" : "Herausnehmen") + "</button></li>"; }).join("") + "</ul></section>";
    return h + '<section><button type="button" class="alslink" data-tu="w_loesch">' + (Z.frag ? "Wirklich " + (c ? "löschen? Dann gilt auch der Link nicht mehr." : "aussteigen?") : c ? "Diesen Ordner löschen" : "Aus diesem Ordner aussteigen") + "</button></section>";
  }
  function frueher() { var l = []; try { var x = JSON.parse(localStorage.getItem("nb_wahl")); l = x && Array.isArray(x.l) ? x.l.filter(function (q) { return q && Array.isArray(q.h) && q.h.length; }) : []; } catch (e) { } return l.length ? "<section><h3>Von früher</h3><p>Diese Abstimmungen lagen bisher nur in diesem Browser. Übernimm sie, dann bekommen sie einen Link.</p><div class='ktun'>" + l.slice(0, 4).map(function (q, i) { return '<button type="button" class="mehrzeigen" data-tu="w_alt:' + i + '">' + esc(kurz(q.n, 40) || "Unser Haus") + ", " + mz(q.h.length, "Haus", "Häuser") + "</button>"; }).join("") + "</div></section>" : ""; }
  function anfang() {                                                                     // Reise-Seite geht auf oder jemand loggt sich ein: den gemerkten Link einloesen. Gibt es noch keinen Ordner, einmal nachsehen, ob das Konto schon irgendwo dabei ist
    if (!K.ich()) return; if (S.zu) return einlass(S.zu).then(function (r) { if (!r.fehler) { zettel("Du bist jetzt in „" + r.n + "“ dabei."); H.neu(); } }); if (!S.an) liste().then(function (r) { if (!r.fehler) H.neu(); });
  }
  function kurzform() { var q = S.l.filter(function (x) { return x.c === S.an; })[0]; return q && q.h ? { n: q.n, h: q.h, s: q.s || 0, vorn: q.vorn || "", m: q.m || 0 } : null; }

  function anlegen(d) {                                                                   // neue Abstimmung, d = {n, von, nn, pers, h}
    var h = (d.h || []).map(function (x) { return haus(x && x.t === "m" && H && H.wandle ? H.wandle(x) : x); }).filter(Boolean).slice(0, 24); return ruf({ tu: "neu", n: kurz(d.n, 40) || "Unser Urlaub", von: d.von || "", nn: d.nn || 0, pers: d.pers || 0, h: h }).then(function (r) { if (r.fehler) return r; var c = r.c; dazu(c, r.n, 1); nimm(c, r); return r; });
  }
  // „Neue Abstimmung“: erst der Name des Ordners, danach steht sein Link gleich da. um = {name, von, nn, pers, h: Haeuser, die sofort hineinkommen}. Rueckgabe: 0 = abgebrochen, 1 = ueber einen Familien-Link irgendwo dabei, 2 = angelegt
  function frageNeu(um) {
    return new Promise(function (gut) {
      um = um || {}; var stand_ = 0, v = null, h = um.h || [], e = fenster('<h2 id="wnamet">Neue Abstimmung</h2><p>' + (h.length === 1 ? esc(h[0].n) + " kommt gleich hinein. " : h.length ? h.length + " Häuser kommen gleich hinein. " : "") + 'Wie soll der Ordner heißen?</p><label class="nurvorlesen" for="wnamef">Name des Ordners</label><input id="wnamef" type="text" maxlength="40" placeholder="Zum Beispiel Türkei 2027" autocomplete="off" enterkeyhint="done" value="' + esc(um.name || "") + '"><p class="wfehler" role="alert"></p><button type="submit" class="whaupt">Anlegen</button><button type="button" class="wleer" data-w="zu">Abbrechen</button><p class="wklein">Du hast einen Familien-Link bekommen? <button type="button" data-w="link">Einfügen</button></p>', function () { gut(stand_); }), fo = e.querySelector("form"), f = e.querySelector("input"), fe = e.querySelector(".wfehler"), los = e.querySelector(".whaupt");
      f.focus({ preventScroll: true }); f.select(); fo.addEventListener("submit", function (ev) {
        ev.preventDefault(); ev.stopPropagation(); if (v || los.disabled) return; var n = kurz(f.value, 40); if (!n) { fe.textContent = "Gib dem Ordner einen Namen."; f.focus(); return; } los.disabled = true; fe.textContent = "";
        anlegen({ n: n, von: um.von, nn: um.nn, pers: um.pers, h: h }).then(function (r) {
          if (r.fehler) { los.disabled = false; fe.textContent = sagt(r); return; } v = r; stand_ = 2; H.neu(); if (!e.parentNode) return;
          fo.innerHTML = '<h2 id="wnamet" tabindex="-1">„' + esc(r.n) + '“ ist fertig</h2><p>Schick diesen Link in eure Gruppe. Wer ihn antippt, ist dabei und kann selbst Häuser hineinlegen.</p>' + adrText(r) + '<button type="button" class="whaupt" data-w="teile">Link in die Gruppe schicken</button><button type="button" class="wleer" data-w="kopie">Link kopieren</button><button type="button" class="wleer" data-w="zu">Fertig</button>'; fo.querySelector("h2").focus({ preventScroll: true });
        });
      });
      e.addEventListener("click", function (ev) { var b = ev.target, w = b.getAttribute && b.getAttribute("data-w"); if (w === "link") { e.remove(); frageLink().then(gut); } else if (w === "teile") teile(v, b); else if (w === "kopie") kopiere(adr(v), "Link ist kopiert", b); });
    });
  }
  // Link aus der Gruppe von Hand einfuegen, zum Beispiel in der App auf dem iPhone: Sie weiss nicht, was in Safari angetippt wurde. Rueckgabe: 1 = dabei, 0 = abgebrochen
  function frageLink() {
    return new Promise(function (gut) {
      var e = fenster('<h2 id="wnamet">Familien-Link einfügen</h2><p>Kopier den Link aus eurer Gruppe und füg ihn hier ein. Dann bist du in diesem Ordner dabei.</p><label class="nurvorlesen" for="wnamef">Familien-Link</label><input id="wnamef" type="text" inputmode="url" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="Hier einfügen"><p class="wfehler" role="alert"></p><button type="submit" class="whaupt">Mitmachen</button><button type="button" class="wleer" data-w="zu">Abbrechen</button>', function () { gut(0); }), f = e.querySelector("input"), fe = e.querySelector(".wfehler"), los = e.querySelector(".whaupt");
      f.focus({ preventScroll: true }); e.querySelector("form").addEventListener("submit", function (ev) {
        ev.preventDefault(); ev.stopPropagation(); if (los.disabled) return; var x = f.value.trim(), m = /abstimm(?:ung\.html|en)[#\/]([a-z2-9]{12})(?![a-z0-9])/i.exec(x) || /^#?([a-z2-9]{12})$/i.exec(x); if (!m) { fe.textContent = "Das ist nicht der Familien-Link. Kopier ihn aus eurer Gruppe."; f.focus(); return; }
        los.disabled = true; fe.textContent = ""; einlass(m[1].toLowerCase()).then(function (r) { los.disabled = false; if (r.fehler) { fe.textContent = sagt(r); return; } zettel("Du bist jetzt in „" + r.n + "“ dabei."); e.remove(); gut(1); });
      });
    });
  }
  function neu() { K.brauche(function () { frageNeu().then(function (n) { if (n) H.neu(); }); }); }
  function lege(x, um) {                                                                  // ein Haus in den eingestellten Ordner. Wer dort nicht mehr dabei ist, steigt wieder ein
    var c = S.an, los = function () { return ruf({ tu: "haus", c: c, h: x, von: um.von, nn: um.nn, pers: um.pers }); }; return los().then(function (r) { return r.fehler === "wer" ? einlass(c).then(function (q) { return q.fehler ? q : los(); }) : r; }).then(function (r) { if (r.fehler === "weg") weg(c); else if (!r.fehler) nimm(c, r); return r; });
  }
  var FORT = "Diesen Ordner gibt es nicht mehr. Tippe noch einmal, dann legst du einen neuen an.";
  function rein(x, um) {                                                                  // Knopf „Zur Abstimmung“ bei einem Haus: in die laufende Abstimmung, gibt es keine, entsteht eine
    if (!K.an() && !K.ich()) { zettel("Die Abstimmung wird gerade eingerichtet. Versuch es in ein paar Minuten noch einmal."); return; } x = haus(x); if (!x) { zettel("Dieses Haus lässt sich nicht speichern."); return; } um = um || {};
    K.brauche(function () {
      if (warte) return; warte = 1; bereit().then(function () { return S.an ? 1 : frageNeu({ name: um.name, von: um.von, nn: um.nn, pers: um.pers, h: [x] }); }).then(function (n) {
        if (n !== 1) return; return lege(x, um).then(function (r) { zettel(r.fehler === "weg" ? FORT : r.fehler ? sagt(r) : x.n + (r.schon ? " ist schon" : " ist jetzt") + " in der Abstimmung „" + r.n + "“."); });
      }).then(function () { warte = 0; H.neu(); }, function () { warte = 0; });
    });
  }
  function reinAlle(l, um) {                                                              // die ganze Merkliste auf einmal
    if (!K.an() && !K.ich()) { zettel("Die Abstimmung wird gerade eingerichtet. Versuch es in ein paar Minuten noch einmal."); return; } l = l.map(haus).filter(Boolean).slice(0, 24); um = um || {}; if (!l.length) return;
    K.brauche(function () {
      if (warte) return; warte = 1; var fertig = function (t) { warte = 0; if (t) zettel(t); H.neu(); if (S.an) H.gehe("merkliste/abstimmung"); };
      bereit().then(function () { return S.an ? 1 : frageNeu({ name: um.name, von: um.von, nn: um.nn, pers: um.pers, h: l }); }).then(function (n_) {
        if (n_ !== 1) return ""; var i = 0, n = 0, weiter = function () {
          if (i >= l.length) return n ? (n === 1 ? "1 Haus ist" : n + " Häuser sind") + " dazugekommen." : "Alle sind schon in der Abstimmung.";
          return lege(l[i++], um).then(function (r) { if (r.fehler) return r.fehler === "weg" ? FORT : sagt(r); if (!r.schon) n++; return weiter(); });
        }; return weiter();
      }).then(fertig, function () { fertig("Das ging gerade nicht. Versuch es noch einmal."); });
    });
  }
  function adr(v) { return location.origin + location.pathname.replace(/[^\/]*$/, "") + "abstimmung.html#" + v.c; }
  function adrText(v) { return '<p class="wadr">' + esc(adr(v)).replace(/([^\/:])\/(?=.)/g, "$1/<wbr>").replace("#", "<wbr>#") + "</p>"; }          // der Link zum Lesen, bricht nur an den Schraegstrichen um
  function einladung(v) { var R = rang(v), t = R[0] && R[0].z ? "Gerade vorn: " + R[0].x.n + " mit " + komma(R[0].m) + " von 5 Sternen.\n" : ""; return v.n + ": Welches Haus nehmen wir?\n" + t + "Tippt auf den Link, dann seid ihr dabei. Gebt Sterne und legt mit „Zur Abstimmung“ selbst Hotels oder Airbnbs hinein.\n" + adr(v); }
  function kopiere(t, sag, knopf) { var melde = function (x) { if (knopf) knopf.textContent = x; else zettel(x); }, ok = function () { melde(sag); }, a2 = function () { var x = document.createElement("textarea"); x.value = t; x.style.cssText = "position:fixed;left:-99px;top:0"; document.body.appendChild(x); x.select(); var g = false; try { g = document.execCommand("copy"); } catch (e) { } x.remove(); if (g) ok(); else melde("Kopieren geht hier nicht. Halt den Finger auf den Link."); }; if (navigator.clipboard && navigator.clipboard.writeText) return navigator.clipboard.writeText(t).then(ok, a2); a2(); }          // knopf: die Meldung steht dann auf dem Knopf selbst
  function teile(v, knopf) {                                                                     // Handy: das Teilen-Fenster mit WhatsApp und Co. Sonst WhatsApp im Browser und dazu eine Kopie
    var t = einladung(v), handy = navigator.share && (!W.matchMedia || matchMedia("(pointer:coarse)").matches || /Mac|iP(hone|ad)/.test(navigator.userAgent) && !/Chrome/.test(navigator.userAgent)); if (handy) return navigator.share({ title: v.n, text: t }).catch(function () { }); kopiere(t, knopf ? "Kopiert. Füg es in eure Gruppe ein" : "Text und Link sind kopiert. Füg sie in eure Gruppe ein.", knopf); W.open("https://wa.me/?text=" + encodeURIComponent(t), "_blank", "noopener");
  }

  // ================================================================ Knoepfe und Felder
  function feld(el) { Z[el.getAttribute("data-w")] = el.value; }
  function anfrage(v, x) {                                                                // Text an den Vermieter (anfrage.js), mit den Tagen und Personen der Abstimmung
    var von = v.von || new Date(Date.now() + 60 * 864e5).toISOString().slice(0, 10), t = x.o || "", l = link(v, x).filter(function (q) { return !/^(Karte|Bilder und Bewertungen)$/.test(q[0]); })[0], land = /Südtirol|Deutschland|Österreich|Schweiz|Bayern|Tirol|Salzburg|Kärnten|Steiermark|Vorarlberg|Allgäu|Schwarzwald|Liechtenstein/.test(t) ? "DE" : /Italien|Trentino|Gardasee|Toskana|Sizilien|Sardinien|Venetien|Apulien/.test(t) ? "IT" : "XX";
    NBAnfrage.auf({ n: x.n, land: land, von: von, bis: NBAnfrage.dazu(von, v.nn || 7), pers: v.pers || Math.max(2, v.p.length), ex: 0, bnb: x.t === "b", ziel: l ? [x.t === "b" ? "Bei Airbnb öffnen" : /^Website/.test(l[0]) ? "Website öffnen" : l[0], l[1]] : ["Website suchen", "https://www.google.com/search?q=" + encodeURIComponent('"' + x.n + '" ' + t)] });
  }
  function tu(k, v) {
    var a = Z.el ? V[Z.c] : an(), c = a && a.c; if (k !== "w_loesch") Z.frag = 0; if (k !== "w_person") Z.pfrag = "";
    if (k === "w_p") { var i = v.indexOf(":"); if (a) stern(c, v.slice(i + 1), +v.slice(0, i)); return true; } if (k === "w_teile") { if (a) teile(a); return true; } if (k === "w_kopie") { if (a) kopiere(adr(a), "Der Link ist kopiert."); return true; }
    if (k === "w_satz") { if (a) satz(c, v); return true; } if (k === "w_satzweg") { if (a) tue(c, { tu: "satzweg", i: v }).then(function () { gleich(); }); return true; } if (k === "w_figur") { frageFigur(); return true; } if (k === "w_weiter") { if (a) weiter(a); return true; }
    if (k === "w_anfrage") { var ah = a && a.h.filter(function (x) { return x.k === v; })[0]; if (ah && window.NBAnfrage) anfrage(a, ah); return true; }
    if (k === "w_konto") { K.brauche(function () { Z.geladen = 0; H.neu(); }); return true; } if (k === "w_neuladen") { location.reload(); return true; }
    if (k === "w_mit") { K.brauche(function () { einlass(Z.c).then(function (r) { if (r.fehler) return zettel(sagt(r)); location.href = "reisen.html"; }); }); return true; }          // hinter dem Link: einloggen, falls noetig, und gleich weiter zur Suche
    if (!H) return false; if (k === "w_neu") { neu(); return true; } if (k === "w_link") { frageLink().then(function (n) { if (n) H.neu(); }); return true; } if (k === "w_nochmal") { Z.lx = ""; Z.geladen = 0; } else if (k === "w_alt") { var x = null; try { x = JSON.parse(localStorage.getItem("nb_wahl")); } catch (e) { } if (x && x.l && x.l[+v]) anlegen(x.l[+v]).then(function (r) { if (r.fehler) return zettel(sagt(r)); x.l.splice(+v, 1); try { localStorage.setItem("nb_wahl", JSON.stringify(x)); } catch (e) { } zettel("Übernommen. Jetzt kannst du den Link schicken."); H.neu(); }); return true; }
    else if (!a) return true;
    else if (k === "w_weg") { ruf({ tu: "hausweg", c: c, k: v }).then(function (r) { if (r.fehler) zettel(sagt(r)); else { nimm(c, r); zettel("Herausgenommen."); } H.neu(); }); return true; }
    else if (k === "w_person") { if (Z.pfrag !== v) Z.pfrag = v; else { Z.pfrag = ""; ruf({ tu: "person", c: c, i: v }).then(function (r) { if (r.fehler) zettel(sagt(r)); else nimm(c, r); H.neu(); }); return true; } }
    else if (k === "w_loesch") { if (!Z.frag) Z.frag = 1; else { Z.frag = 0; ruf({ tu: chef(a) ? "loeschen" : "raus", c: c }).then(function (r) { if (r.fehler) return zettel(sagt(r)); weg(c); zettel(chef(a) ? "Gelöscht." : "Du bist nicht mehr dabei."); H.neu(); }); return true; } } else return false;
    H.neu(); return true;
  }
  function setze(k, v) { if (k === "w_an" && CODE.test(v)) { S.an = v; Z.lx = ""; merke(); } H.neu(); }
  function aus(b) { var d = alt(b); if (!d) { zettel("Dieser Link ist nicht vollständig."); return false; } K.brauche(function () { anlegen(d).then(function (r) { zettel(r.fehler ? sagt(r) : "Die Abstimmung ist übernommen. Jetzt hat sie einen neuen Link."); H.neu(); }); }); return true; }

  return {
    start: function (h) { H = h; lies(); takten(function () { return H.auf && H.auf() ? S.an : ""; }); addEventListener("nbkonto", function () { if (!K.ich()) { S = { an: "", l: [], zu: S.zu }; V = {}; merke(); } Z.geladen = 0; anfang(); H.neu(); }); addEventListener("nbliste", function (e) { if (K.ich()) { uebernimm(e.detail); H.neu(); } }); anfang(); }, allein: allein, ziel: ziel, neu: neu, drin: drin, schild: schild,
    seite: seite, fuelle: function (el) { ersetze(el, seite()); }, tu: tu, setze: setze, feld: feld, rein: rein, reinAlle: reinAlle, aus: aus, kurz: kurzform, name: function () { var a = kurzform(); return a ? a.n : ""; }, rechnen: { haus: haus, alt: alt, rang: rang, adresse: adresse, tage: tage }
  };
})();
if (typeof module !== "undefined") module.exports = NBWahl;
