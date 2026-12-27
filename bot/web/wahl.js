/* NecroBull: Familien-Abstimmung (bei der Merkliste, Schalter 6). Haeuser sammeln, Link in die Familiengruppe schicken, jeder vergibt 1 bis 5 Sterne.
   Es gibt keinen Server dafuer: Alles steht hinter dem # im Link. Jeder Link enthaelt alle Punkte, die der Absender kennt, beim Oeffnen kommt das Neue dazu. */
var NBWahl = (function () {
  "use strict";
  var H = null, S = null, Z = {}, NB = "\u00a0", MAXH = 12, MAXL = 16, ART = "hbmve", esc = function (t) { return H.esc(t); };

  // ================================================================ Daten pruefen und zusammenlegen
  function kurz(t, n) { return String(t == null ? "" : t).replace(/[\u0000-\u001f<>]/g, " ").replace(/\s+/g, " ").trim().slice(0, n); }
  function zeichen(t) { var h = 5381; for (var i = 0; i < t.length; i++) h = (h * 33 ^ t.charCodeAt(i)) >>> 0; return h.toString(36); }
  function adresse(u) { u = String(u || "").trim(); if (u && !/^[a-z]+:/i.test(u) && /^[\w-]+(\.[\w-]+)+/.test(u)) u = "https://" + u; return /^https?:\/\/[^\s"'<>]+$/i.test(u) ? u.replace(/^http:/i, "https:").slice(0, 400) : ""; }
  function haus(x) {                                                                      // t: h Hotelseite, b Airbnb, m von der Merkliste, v Verzeichnis, e selbst eingetragen
    if (!x || !x.n || String(x.t).length !== 1 || ART.indexOf(x.t) < 0) return null; var o = { t: x.t, i: kurz(x.i, 40).replace(/[^\w.-]/g, ""), n: kurz(x.n, 70), o: kurz(x.o, 50), b: /^[\w\/.:%~+=-]{0,220}$/.test(x.b || "") ? x.b || "" : "", p: kurz(x.p, 70), u: "" };
    if (o.t === "h") { if (!/^g\d+-d\d+$/.test(x.u || "")) return null; o.u = x.u; } else if (o.t === "m") { if (!/^[hb]\d+$/.test(o.i)) return null; } else if (o.t === "b") { if (!/^\d+$/.test(o.i)) return null; } else { o.u = o.t === "e" ? adresse(x.u) : ""; if (!o.i) o.i = zeichen(o.n + o.u); } return o.i ? o : null;
  }
  function kennung(x) { return x.t + x.i; }
  function sauber(w) {
    if (!w || !Array.isArray(w.h)) return null; var o = { id: kurz(w.id, 12).replace(/\W/g, "") || neueId(), n: kurz(w.n, 40) || "Unser Haus", von: /^\d{4}-\d\d-\d\d$/.test(w.von) ? w.von : "", nn: Math.max(0, Math.min(60, w.nn | 0)), pers: Math.max(0, Math.min(30, w.pers | 0)), h: [], s: [], weg: (Array.isArray(w.weg) ? w.weg : []).map(function (k) { return kurz(k, 42); }).slice(0, 40) }, da = {};
    w.h.forEach(function (x) { x = haus(x); if (x && !da[kennung(x)] && o.h.length < MAXH) { da[kennung(x)] = 1; o.h.push(x); } });
    (Array.isArray(w.s) ? w.s : []).slice(0, MAXL).forEach(function (s) { var n = s && kurz(s.n, 24), p = {}; if (!n || o.s.some(function (q) { return gleich(q.n, n); })) return; Object.keys(s.p || {}).slice(0, 40).forEach(function (k) { var v = s.p[k] | 0; if (da[k] && v >= 1 && v <= 5) p[k] = v; }); o.s.push({ n: n, t: Math.max(0, +s.t || 0), p: p }); }); return o;
  }
  function gleich(a, b) { return a.toLowerCase() === b.toLowerCase(); }
  function neueId() { return Date.now().toString(36).slice(-6) + Math.floor(Math.random() * 1296).toString(36); }
  function zusammen(a, b) {                                                               // b (aus einem Link) kommt zu a dazu. Bei gleichem Namen zaehlt die neuere Stimme
    var o = sauber(a), neu = []; b.weg.forEach(function (k) { if (o.weg.indexOf(k) < 0) o.weg.push(k); }); b.h.forEach(function (x) { if (o.h.length < MAXH && o.weg.indexOf(kennung(x)) < 0 && !o.h.some(function (y) { return kennung(y) === kennung(x); })) o.h.push(x); }); o.h = o.h.filter(function (x) { return o.weg.indexOf(kennung(x)) < 0; });
    b.s.forEach(function (s) { var d = o.s.filter(function (q) { return gleich(q.n, s.n); })[0]; if (!d) { if (o.s.length < MAXL) { o.s.push(s); neu.push(s.n); } } else if (s.t > d.t) { d.t = s.t; d.p = s.p; neu.push(d.n); } }); o = sauber(o); return { w: o, neu: neu };
  }
  function packe(w) {
    var idx = {}; w.h.forEach(function (x, i) { idx[kennung(x)] = i; }); var j = [w.id, w.n, w.von, w.nn, w.pers, w.h.map(function (x) { return [x.t, x.i, x.n, x.o, x.b, x.p, x.u]; }), w.s.map(function (s) { return [s.n, Math.round(s.t / 1000), Object.keys(s.p).map(function (k) { return [idx[k], s.p[k]]; })]; }), w.weg];
    return btoa(unescape(encodeURIComponent(JSON.stringify(j)))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }
  function entpacke(t) {
    try { var j = JSON.parse(decodeURIComponent(escape(atob(String(t).replace(/-/g, "+").replace(/_/g, "/"))))), h = j[5].map(function (x) { return { t: x[0], i: x[1], n: x[2], o: x[3], b: x[4], p: x[5], u: x[6] }; }); return sauber({ id: j[0], n: j[1], von: j[2], nn: j[3], pers: j[4], h: h, weg: j[7], s: j[6].map(function (s) { var p = {}; s[2].forEach(function (q) { if (h[q[0]]) p[h[q[0]].t + h[q[0]].i] = q[1]; }); return { n: s[0], t: s[1] * 1000, p: p }; }) }); } catch (e) { return null; }
  }
  function rang(w) {
    return w.h.map(function (x, i) { var k = kennung(x), l = w.s.filter(function (s) { return s.p[k]; }), sum = l.reduce(function (a, s) { return a + s.p[k]; }, 0); return { x: x, k: k, nr: i, l: l, z: l.length, m: l.length ? sum / l.length : 0, sum: sum }; }).sort(function (a, b) { return b.m - a.m || b.z - a.z || a.nr - b.nr; });
  }

  // ================================================================ Speicher
  function lies() { var x = null; try { x = JSON.parse(localStorage.getItem("nb_wahl")); } catch (e) { } S = { an: 0, ich: "", l: [] }; if (x && Array.isArray(x.l)) { S.l = x.l.map(sauber).filter(Boolean).slice(0, 8); S.an = Math.min(Math.max(0, x.an | 0), Math.max(0, S.l.length - 1)); S.ich = kurz(x.ich, 24); } }
  function merke() { try { localStorage.setItem("nb_wahl", JSON.stringify(S)); } catch (e) { H.zettel("Dieser Browser speichert gerade nichts. Beim Schließen ist die Abstimmung weg."); } }
  function w() { return S.l[S.an] || null; }
  function meine(x) { return x.s.filter(function (s) { return S.ich && gleich(s.n, S.ich); })[0] || null; }
  function rein(x, um) {                                                                  // von den Listen: Haus in die laufende Abstimmung, sonst eine neue
    x = haus(x); if (!x) return; var a = w(), k = kennung(x); if (!a) { S.l.unshift(sauber({ n: um && um.name || "Unser Haus", von: um && um.von, nn: um && um.nn, pers: um && um.pers, h: [], s: [] })); S.an = 0; a = w(); } if (a.h.some(function (y) { return kennung(y) === k; })) { H.zettel(x.n + " ist schon in der Abstimmung."); return; } if (a.h.length >= MAXH) { H.zettel("Mehr als " + MAXH + " Häuser passen nicht hinein. Nimm erst eins heraus."); return; }
    a.weg = a.weg.filter(function (y) { return y !== k; }); a.h.push(x); merke(); H.zettel(x.n + " ist in der Abstimmung.");
  }

  // ================================================================ Seite
  function tage(a) { if (!a.von || !a.nn) return ""; var f = function (d) { return d.getUTCDate() + "." + (d.getUTCMonth() + 1) + "."; }, d = new Date(a.von + "T00:00:00Z"), e = new Date(+d + a.nn * 864e5); return f(d) + " bis " + f(e) + e.getUTCFullYear() + (a.pers ? ", " + H.mz(a.pers, "Person", "Personen") : ""); }
  function link(x) {
    var s = encodeURIComponent, l = []; if (x.t === "h") l.push(["Bilder und Bewertungen", "https://www.tripadvisor.de/Hotel_Review-" + x.u + ".html"]); if (x.t === "b") l.push(["Bei Airbnb ansehen", "https://www.airbnb.de/rooms/" + x.i]); if (x.t === "m") l.push(["Ansehen", "#" + (x.i.charAt(0) === "b" ? "airbnb/" : "hotels/") + x.i.slice(1)]); if (x.t === "e" && x.u) l.push(["Ansehen", x.u]); if (x.t === "v" || x.t === "e" && !x.u) l.push(["Im Internet suchen", "https://www.google.com/search?q=" + s('"' + x.n + '" ' + x.o)]);
    if (x.t === "h" || x.t === "v") l.push(["Karte", "https://www.google.com/maps/search/?api=1&query=" + s(x.n + ", " + x.o)]); return l.map(function (q) { return '<a href="' + esc(q[1]) + '"' + (q[1].charAt(0) === "#" ? "" : ' target="_blank" rel="noopener"') + ">" + q[0] + "</a>"; }).join("");
  }
  function sterne(k, v, n) { var h = ""; for (var i = 1; i <= 5; i++) h += '<button type="button" data-tu="w_p:' + i + ":" + k + '" class="' + (i <= v ? "an" : "") + '" aria-pressed="' + (i === v) + '" aria-label="' + (i === 1 ? "1 Stern" : i + " Sterne") + " für " + esc(n) + '">' + H.I.note + "</button>"; return '<div class="wsterne" role="group" aria-label="Deine Sterne für ' + esc(n) + '">' + h + "</div>"; }
  function komma(v) { return v.toFixed(1).replace(".", ","); }
  function karte(q, a, platz) {
    var x = q.x, m = meine(a), v = m && m.p[q.k] || 0; return '<li class="whaus' + (platz === 1 ? " vorn" : "") + '">' + (x.b ? H.bild({ art: x.t === "b" || x.t === "m" && x.i.charAt(0) === "b" ? "b" : "h", b: x.b }, 560) : '<span class="wohne">' + H.I.haus + "</span>") + '<div class="wtext"><div class="wkopf"><h4>' + esc(x.n) + "</h4>" + (q.z ? '<b class="wpkt">' + komma(q.m) + "</b>" : "") + '</div><p class="leise">' + [x.o, x.p].filter(Boolean).map(esc).join("<br>") + '</p><p class="bl">' + link(x) + "</p>" + sterne(q.k, v, x.n) + '<p class="wer">' + (q.z ? q.l.map(function (s) { return esc(s.n) + NB + s.p[q.k]; }).join(", ") : "Noch keine Sterne") + '</p></div><button type="button" class="kweg" data-tu="w_weg:' + q.k + '" aria-label="' + esc(x.n) + ' herausnehmen">' + H.I.x + "</button></li>";
  }
  function einfuegen() { return '<div class="kform kreihe"><label>Link aus der Gruppe<input type="url" data-w="link" placeholder="Hier einfügen" value="' + esc(Z.link || "") + '" autocomplete="off"></label><button type="button" class="mehrzeigen" data-tu="w_link">Dazuholen</button></div>'; }
  function eigenes() { return '<div class="kform"><label>Name des Hauses<input type="text" data-w="hn" maxlength="70" placeholder="Villa am Waldrand" value="' + esc(Z.hn || "") + '"></label><label>Link zum Angebot, wenn du einen hast<input type="url" data-w="hu" maxlength="400" placeholder="https://" value="' + esc(Z.hu || "") + '"></label><label>Preis oder Notiz<input type="text" data-w="hp" maxlength="70" placeholder="2.400 € für 7 Nächte" value="' + esc(Z.hp || "") + '"></label><button type="button" class="mehrzeigen" data-tu="w_eigen">Haus dazu</button></div>'; }
  function seite() {
    var a = w(), h = ""; if (!a || Z.neu) return '<section><h3>So stimmt ihr ab</h3><ol class="wschritte"><li>Sammle Häuser: Tippe bei einer Unterkunft auf „Zur Abstimmung“, oder trag unten selbst eins ein.</li><li>Schick den Link in eure Familiengruppe.</li><li>Jeder vergibt Sterne und schickt den Link zurück in die Gruppe. Wer ihn antippt, sieht alle Punkte.</li></ol><div class="ktun"><a class="haupt klein2" href="#berge">Häuser in Südtirol ansehen</a>' + (a ? '<button type="button" class="mehrzeigen" data-tu="w_zurueck">Abbrechen</button>' : "") + '</div></section><section><h3>Hast du schon ein Haus?</h3>' + eigenes() + "</section><section><h3>Hast du einen Link bekommen?</h3><p>Tippe ihn einfach an. Nutzt du die Seite als App, dann kopier ihn und füg ihn hier ein.</p>" + einfuegen() + "</section>";
    var R = rang(a), st = a.s.filter(function (s) { return Object.keys(s.p).length; }), vorn = R[0], m = meine(a), offen = a.h.filter(function (x) { return !(m && m.p[kennung(x)]); }).length, klar = st.length > 1 && vorn && vorn.m > (R[1] ? R[1].m : 0);
    if (S.l.length > 1) h += '<section class="leiste">' + H.wahl("w_an", "Abstimmung", S.an, S.l.map(function (q, i) { return [i, q.n]; })) + "</section>";
    h += '<section><h3>' + esc(a.n) + "</h3>" + (tage(a) ? '<p class="leise">' + tage(a) + "</p>" : "") + (vorn && vorn.z ? '<p class="wvorn">' + (klar ? "Vorn liegt " : "Gerade oben: ") + "<b>" + esc(vorn.x.n) + "</b> mit " + komma(vorn.m) + " von 5 Sternen. " + H.mz(st.length, "Person hat", "Personen haben") + " abgestimmt.</p>" + (R.filter(function (q) { return q.z; }).length > 1 ? '<ol class="wrang">' + R.filter(function (q) { return q.z; }).map(function (q) { return "<li><span>" + esc(q.x.n) + '</span><i style="--x:' + (q.m / 5).toFixed(3) + '"></i><b>' + komma(q.m) + "</b></li>"; }).join("") + "</ol>" : "") : a.h.length ? "<p>Noch hat niemand abgestimmt. Fang gleich selbst an.</p>" : "<p>Noch kein Haus dabei. Tippe bei einer Unterkunft auf „Zur Abstimmung“.</p>") +
      (a.h.length ? '<div class="kform wich"><label>Dein Name<input type="text" data-w="ich" maxlength="24" placeholder="Zum Beispiel Papa" value="' + esc(S.ich) + '" autocomplete="off"></label></div><ul class="whaeuser">' + R.slice().sort(function (p, q) { return p.nr - q.nr; }).map(function (q) { return karte(q, a, q === vorn && q.z ? 1 : 0); }).join("") + '</ul><div class="ktun"><button type="button" class="haupt" data-tu="w_teile">' + (m ? "Meine Sterne in die Gruppe schicken" : "Link in die Gruppe schicken") + "</button></div>" + (m && offen ? '<p class="klein">' + H.mz(offen, "Haus hat", "Häuser haben") + " von dir noch keine Sterne.</p>" : "") : '<div class="ktun"><a class="haupt klein2" href="#berge">Häuser in Südtirol ansehen</a></div>') + "</section>";
    return h + '<section><h3>Punkte der anderen holen</h3><p>Tippe den neuesten Link aus der Gruppe an, dann kommen die Sterne dazu. In der App fügst du ihn hier ein.</p>' + einfuegen() + '</section><section><h3>Eigenes Haus eintragen</h3>' + eigenes() + '</section><section><h3>Verwalten</h3><div class="kform kreihe"><label>Name der Abstimmung<input type="text" data-w="n" maxlength="40" value="' + esc(Z.n === undefined ? a.n : Z.n) + '"></label><button type="button" class="mehrzeigen" data-tu="w_name">Ändern</button></div><div class="ktun"><button type="button" class="mehrzeigen" data-tu="w_neu">Neue Abstimmung</button><button type="button" class="mehrzeigen" data-tu="w_loesch">' + (Z.frag ? "Wirklich löschen?" : "Löschen") + '</button></div><p class="klein">Die Abstimmung liegt nur in diesem Browser und in dem Link, den du verschickst. Wer den Link hat, sieht Häuser, Namen und Sterne.</p></section>';
  }
  function kurzform() { var a = w(); if (!a || !a.h.length) return null; var R = rang(a), st = a.s.filter(function (s) { return Object.keys(s.p).length; }).length; return { n: a.n, h: a.h.length, s: st, vorn: st ? R[0].x.n : "", m: st ? R[0].m : 0 }; }

  // ================================================================ Knoepfe und Felder
  function feld(el) { var k = el.getAttribute("data-w"); if (k === "ich") { S.ich = kurz(el.value, 24); merke(); } else Z[k] = el.value; }
  function hole(t) {
    var i = String(t || "").lastIndexOf("abstimmen/"), x = entpacke((i >= 0 ? t.slice(i + 10) : t).trim().replace(/[^\w-].*$/, "")); if (!x) return false; var nr = -1; S.l.forEach(function (q, j) { if (q.id === x.id) nr = j; }); Z.neu = false; Z.frag = false;
    if (nr < 0) { S.l.unshift(x); S.l = S.l.slice(0, 8); S.an = 0; H.zettel("Die Abstimmung ist da. Gib deine Sterne ab."); } else { var e = zusammen(S.l[nr], x); S.l[nr] = e.w; S.an = nr; H.zettel(e.neu.length ? "Neue Sterne von " + e.neu.join(", ") + "." : "Du hast schon alles, was in diesem Link steht."); } merke(); return true;
  }
  function tu(k, v) {
    var a = w(); if (k !== "w_loesch") Z.frag = false;
    if (k === "w_link") { if (hole(Z.link)) Z.link = ""; else H.zettel("Das ist kein Link zu einer Abstimmung."); }
    else if (k === "w_eigen") { var n = kurz(Z.hn, 70); if (!n) { H.zettel("Schreib den Namen des Hauses in das Feld."); return true; } if (Z.hu && !adresse(Z.hu)) { H.zettel("Der Link sieht nicht richtig aus. Er beginnt meistens mit https."); return true; } if (Z.neu) { S.l.unshift(sauber({ h: [], s: [] })); S.l = S.l.slice(0, 8); S.an = 0; Z.neu = false; } rein({ t: "e", n: n, u: Z.hu, p: Z.hp, o: "" }); Z.hn = Z.hu = Z.hp = ""; }
    else if (k === "w_neu") Z.neu = true; else if (k === "w_zurueck") Z.neu = false; else if (!a) return true;
    else if (k === "w_p") { var i = v.indexOf(":"), p = +v.slice(0, i), id = v.slice(i + 1), m = meine(a); if (!S.ich) { H.zettel("Schreib zuerst deinen Namen in das Feld."); var f = document.querySelector('[data-w="ich"]'); if (f) f.focus(); return true; } if (!m) { if (a.s.length >= MAXL) return true; m = { n: S.ich, t: 0, p: {} }; a.s.push(m); } if (m.p[id] === p) delete m.p[id]; else m.p[id] = p; m.t = Date.now(); }
    else if (k === "w_weg") { a.h = a.h.filter(function (x) { return kennung(x) !== v; }); a.s.forEach(function (s) { delete s.p[v]; }); if (a.weg.indexOf(v) < 0) a.weg.push(v); H.zettel("Herausgenommen."); }
    else if (k === "w_teile") { var R = rang(a), t = R[0] && R[0].z ? "Gerade vorn: " + R[0].x.n + " mit " + komma(R[0].m) + " von 5 Sternen.\n" : ""; H.teile(a.n, a.n + ": Welches Haus nehmen wir?\n" + t + "Link öffnen, Sterne vergeben und zurück in die Gruppe schicken:\n" + location.origin + location.pathname + "#abstimmen/" + packe(a)); return true; }
    else if (k === "w_name") { if (kurz(Z.n, 40)) a.n = kurz(Z.n, 40); Z.n = undefined; }
    else if (k === "w_loesch") { if (!Z.frag) { Z.frag = true; H.neu(); return true; } S.l.splice(S.an, 1); S.an = 0; Z.frag = false; } else return false;
    merke(); H.neu(); return true;
  }
  function setze(k, v) { if (k === "w_an") { S.an = Math.max(0, Math.min(S.l.length - 1, +v | 0)); Z.n = undefined; merke(); } H.neu(); }

  return { start: function (h) { H = h; lies(); }, seite: seite, tu: tu, setze: setze, feld: feld, rein: rein, aus: hole, kurz: kurzform, name: function () { var a = w(); return a ? a.n : ""; }, rechnen: { sauber: sauber, packe: packe, entpacke: entpacke, zusammen: zusammen, rang: rang, haus: haus, adresse: adresse } };
})();
if (typeof module !== "undefined") module.exports = NBWahl;
