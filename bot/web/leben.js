/* NecroBull: das Leben im Krypto-Haus. Der Tag laeuft wie in einem echten Buero, nach der Uhr in Muenchen: morgens kommt der Kaffeewagen, mittags die Pizza, abends gehen die Lichter aus und es wird geputzt, nachts dreht der Waechter seine Runde.
   Dazu die Party im 1. Stock, wenn ein Bot einen guten Trade gemacht hat. Haus und Figuren kommen aus haus.js, die Zahlen aus app.js. */
var NBLeben = (function () {
  "use strict";
  var T = window.THREE, H = Haus.teile, PI = Math.PI, I = null, ruhig = !!(window.matchMedia && matchMedia("(prefers-reduced-motion:reduce)").matches), ph = null, neu = null, wagen = null, zwei = null, R = null, P = null, schau = 0, GUT = 2;
  var AUS = { archiv: 19, termine: 19.4, welt: 19.8, risiko: 20.2, news: 20.6, chart: 21, bots: 21.4 };          // ab wann dort das Licht aus ist. Bei den Bots und in deinem Buero bleibt es an
  var LEUTE = { kaffee: ["#8a5a38", "#ffffff"], mittag: ["#d9333f", "#ffffff"], abend: ["#2fb5c4", "#ffc531"], nacht: ["#22315f", "#11152a"] };

  function stunde() { var t = new Date(NBHimmel.jetzt()); try { var p = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Berlin", hour: "2-digit", minute: "2-digit", hour12: false }).format(t).split(":"); return +p[0] % 24 + p[1] / 60; } catch (e) { return t.getHours() + t.getMinutes() / 60; } }
  function phase(h) { return h >= 6.5 && h < 10 ? "kaffee" : h >= 12 && h < 13.5 ? "mittag" : h >= 19 || h < 1 ? "abend" : h < 6.5 ? "nacht" : ""; }
  function dunkel(id, h) { return AUS[id] !== undefined && (h >= AUS[id] || h < 6.2); }
  function ist(a, k) { return a.key.slice(0, k.length) === k; }
  function wer(k) { return I.fig.a.filter(function (a) { return a.key === k; })[0]; }

  // ================================================================ Die Wagen
  function bau(b, l) { var g = new T.Group(); g.add(b.netz(new T.MeshLambertMaterial({ vertexColors: true, emissive: 0xffffff, emissiveIntensity: .12 }))); if (l) g.add(l.netz(new T.MeshBasicMaterial({ vertexColors: true }))); return g; }
  function raeder(b) { [-.42, .42].forEach(function (x) { [-.2, .2].forEach(function (z) { b.zyl(.12, .12, .07, "#1a2038", x, .12, z, PI / 2, 0, 14); }); }); }
  function dach(b, f) { [-.55, .55].forEach(function (x) { b.box(.04, 1.0, .04, "#cfd6ea", x, 1.5, -.26); }); for (var i = 0; i < 6; i++) b.box(.23, .05, .86, f[i % f.length], -.575 + i * .23, 2.02, .04, 0, .012).box(.23, .15, .03, f[i % f.length], -.575 + i * .23, 1.95, .47); }
  function bauWagen(p) {
    var b = new H.Bausatz(), i, g; if (p === "nacht") return kegel(); raeder(b);
    if (p === "kaffee") {
      b.box(1.25, .74, .6, "#f4f6ff", 0, .58, 0, 0, .05).box(1.36, .07, .7, "#8a5a38", 0, .98, 0, 0, .02).box(.56, .46, .42, "#2b3252", -.3, 1.25, -.04, 0, .05).box(.4, .06, .3, "#cfd6ea", -.3, 1.06, .1).box(.4, .1, .02, "#ffcf5c", -.3, 1.38, .18); for (i = 0; i < 4; i++) b.zyl(.062, .05, .13, ["#ffffff", "#ffcf5c", "#ff7a6b", "#7fd8ff"][i], .1 + i * .15, 1.08, i % 2 ? .16 : -.06, 0, 0, 12); b.box(.8, .3, .02, "#8a5a38", 0, .62, .31); dach(b, ["#8a5a38", "#ffffff"]); g = bau(b); g.dampf = dampf(g, -.3, 1.6);
    } else if (p === "mittag") {
      b.box(1.25, .74, .6, "#d9333f", 0, .58, 0, 0, .05).box(1.36, .07, .7, "#ffffff", 0, .98, 0, 0, .02); for (i = 0; i < 6; i++) b.box(.52, .075, .5, i % 2 ? "#e0bd8c" : "#d1a872", -.32 + (i % 2) * .02, 1.06 + i * .082, 0); b.zyl(.27, .27, .04, "#e59a3c", .3, 1.04, .02, 0, 0, 24).zyl(.235, .235, .05, "#ffd257", .3, 1.045, .02, 0, 0, 24); for (i = 0; i < 6; i++) b.zyl(.045, .045, .06, "#d9333f", .3 + Math.cos(i * 1.05) * .14, 1.05, .02 + Math.sin(i * 1.05) * .14, 0, 0, 10); dach(b, ["#2f9e62", "#ffffff", "#d9333f"]); g = bau(b); g.dampf = dampf(g, .3, 1.25);
    } else {
      b.box(1.0, .46, .5, "#ffc531", 0, .46, 0, 0, .06).box(.86, .05, .38, "#4aa8e8", 0, .67, 0).box(.42, .74, .44, "#2f7be0", -.52, .92, 0, 0, .08).box(.05, .72, .05, "#8b98c8", -.76, 1.0, .18).zyl(.024, .024, 1.7, "#d8b07a", .3, 1.2, .1, 0, -.12, 8).zyl(.024, .024, 1.6, "#d8b07a", .12, 1.15, -.1, 0, .1, 8).box(.3, .08, .16, "#ff7a6b", .4, 2.02, .1); for (i = 0; i < 7; i++) b.kugel(.075, i % 2 ? "#ffffff" : "#dfe7ff", .05 + Math.cos(i) * .11, 1.95 + Math.sin(i * 2) * .05, -.1 + Math.sin(i) * .08); b.zyl(.05, .06, .22, "#7ee787", -.2, .8, .1, 0, 0, 10).zyl(.05, .06, .22, "#ff8ac2", -.02, .8, .12, 0, 0, 10); g = bau(b);
    } return g;
  }
  function sauger() { var b = new H.Bausatz(); b.kugel(.25, "#e4483f", 0, .27, 0).zyl(.09, .09, .14, "#1a2038", -.1, .09, .16, PI / 2, 0, 12).zyl(.09, .09, .14, "#1a2038", -.1, .09, -.16, PI / 2, 0, 12).zyl(.12, .12, .05, "#ffffff", 0, .5, 0, 0, 0, 16).zyl(.032, .032, 1.15, "#9aa6cf", .62, .55, 0, 0, .75, 8).box(.2, .07, .42, "#20263f", 1.02, .05, 0, 0, .02); return bau(b); }
  function weich(f) { var c = H.leinwand(64, 64), g = c.getContext("2d"), v = g.createRadialGradient(32, 32, 1, 32, 32, 31); v.addColorStop(0, f); v.addColorStop(1, "rgba(255,255,255,0)"); g.fillStyle = v; g.fillRect(0, 0, 64, 64); return H.textur(c); }
  function dampf(g, x, y) { var t = weich("rgba(255,255,255,.8)"); return [0, 1, 2].map(function (i) { var m = new T.Mesh(new T.PlaneGeometry(.42, .42), new T.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false })); m.px = x; m.py = y; m.i = i; g.add(m); return m; }); }
  function kegel() { var c = H.leinwand(256, 128), g = c.getContext("2d"), v = g.createRadialGradient(4, 64, 2, 4, 64, 250), m, gr = new T.Group(); v.addColorStop(0, "rgba(255,244,200,.95)"); v.addColorStop(.25, "rgba(255,236,176,.5)"); v.addColorStop(1, "rgba(255,236,176,0)"); g.fillStyle = v; g.beginPath(); g.moveTo(2, 58); g.lineTo(256, 4); g.lineTo(256, 124); g.lineTo(2, 70); g.fill(); m = new T.Mesh(new T.PlaneGeometry(5, 2.1), new T.MeshBasicMaterial({ map: H.textur(c), transparent: true, depthWrite: false, blending: T.AdditiveBlending, side: T.DoubleSide })); m.position.set(2.2, 1.0, .55); m.rotation.z = -.1; m.renderOrder = 6; gr.add(m); return gr; }

  // ================================================================ Der Tag
  function dazu(E) {                                                                      // die Leute mit dem Wagen, als Liste fuer haus.js
    var p = phase(stunde()), f = LEUTE[p]; if (!p || ruhig) return []; return [{ key: "team0", e: E.trades, seed: 3003, x: 7.6, z: -.62, farbe: f[0], kappe: f[1] }].concat(p === "abend" ? [{ key: "team1", e: E.trades, seed: 3012, x: 7.6, z: -.5, farbe: f[0], kappe: f[1] }] : []);
  }
  function start(innen, o) {
    I = innen; ruhig = !!o.ruhig; neu = o.neu; ph = phase(stunde()); I.etagen.forEach(function (e) {          // je Stockwerk eine Flaeche, die es dunkel macht. Oben, beim Namen, bleibt es heller
      if (AUS[e.id] === undefined) return; var c = H.leinwand(4, 128), g = c.getContext("2d"), v = g.createLinearGradient(0, 0, 0, 128); v.addColorStop(0, "rgba(4,8,30,.2)"); v.addColorStop(.3, "rgba(4,8,30,.4)"); v.addColorStop(.52, "rgba(4,8,30,.84)"); v.addColorStop(1, "rgba(4,8,30,.93)"); g.fillStyle = v; g.fillRect(0, 0, 4, 128);
      e.nacht = new T.Mesh(new T.PlaneGeometry(I.W, I.IH), new T.MeshBasicMaterial({ map: H.textur(c), transparent: true, opacity: 0, depthWrite: false })); e.nacht.position.set(0, I.IH / 2, -.035); e.nacht.renderOrder = 4; e.g.add(e.nacht);
    }); richte(true);
  }
  function richte(sofort) {                                                               // alle paar Sekunden: Ist es Zeit fuer Kaffee, Pizza oder Feierabend?
    var h = stunde(), p = phase(h); if (p !== ph) { ph = p; raeume(); if (neu) neu(); }
    I.etagen.forEach(function (e) { e.aus_ = dunkel(e.id, h); if (sofort && e.nacht) e.nacht.material.opacity = e.aus_ ? 1 : 0; });
    I.fig.a.forEach(function (a) { if (ist(a, "team")) return; a.ding = a.key !== "lift" && a.key !== "ki" && a.s % 5 < 3 ? ph === "kaffee" ? "tasse" : ph === "mittag" ? "pizza" : null : null; }); I.neu();
  }
  function raeume() { [wagen, zwei].forEach(function (g) { if (!g) return; g.traverse(function (m) { if (m.geometry) m.geometry.dispose(); if (m.material) m.material.dispose(); }); I.sc.remove(g); }); wagen = zwei = null; R = null; }
  function runde() { var l = I.etagen.filter(function (e) { return e.id !== "buero" && (ph === "abend" || ph === "nacht" ? e.aus_ : true); }).map(function (e) { return e.id; }); return l.length ? l : ["trades"]; }
  function mitTeam(dt, uhr) {
    var a = wer("team0"), b = wer("team1"); if (!ph || !a) { if (wagen) raeume(); return; } if (!wagen) { wagen = bauWagen(ph); I.sc.add(wagen); if (ph === "abend") { zwei = sauger(); I.sc.add(zwei); } R = { nr: Math.floor(Math.random() * 7), wart: 0, e: null }; }
    [a, b].forEach(function (q) { if (q) { q.warte = 1e9; q.tempo = ph === "nacht" ? 1.05 : 1.35; q.fest = null; } });
    if (R.wart > 0) { R.wart -= dt; if (R.wart <= 0) { var l = runde(), e = I.byId[l[R.nr++ % l.length]]; if (e === R.e && l.length > 1) e = I.byId[l[R.nr++ % l.length]]; R.e = e; [a, b].forEach(function (q, i) { if (!q) return; q.e = e; q.x = 7.55; q.z = i ? -.45 : -.62; q.ry = q.zr = -PI / 2; q.weg = [{ x: -6.3, z: q.z }, { x: 7.6, z: q.z }]; q.aus = false; q.spaet = i ? 1.7 : 0; }); } }
    else if (!R.e || !a.weg.length) { if (!R.e || R.fertig) { R.wart = R.e ? 2.4 : .05; R.fertig = false; var n = runde(), z = I.byId[n[R.nr % n.length]]; if (z && !I.aktiv()) { I.lift.ziel = z.y; I.lift.warte = 7; } a.aus = true; if (b) b.aus = true; } else R.fertig = true; }
    if (b && b.spaet > 0) { b.spaet -= dt; b.x = 7.55; b.aus = b.spaet > 0; if (!b.aus) b.weg = [{ x: -6.3, z: b.z }, { x: 7.6, z: b.z }]; } if (b && !b.weg.length && !a.aus) b.aus = true;
    var geh = function (g, q, ab) { if (!g) return; g.visible = !q.aus && !!R.e; if (!g.visible) return; var d = Math.cos(q.ry - PI / 2) >= 0 ? 1 : -1; g.position.set(q.x + d * ab, q.e.y, q.z + .02); g.rotation.y = d > 0 ? 0 : PI; }; geh(wagen, a, ph === "nacht" ? .25 : 1.02); geh(zwei, b, .42); if (ph === "nacht" && wagen.visible) { wagen.rotation.z = Math.sin(uhr * .9) * .07; wagen.children[0].position.z = a.ry < 0 ? -.55 : .55; }
    if (wagen && wagen.dampf) wagen.dampf.forEach(function (m) { var u = (uhr * .5 + m.i / 3) % 1; m.position.set(m.px + Math.sin(u * 5 + m.i) * .06, m.py + u * .55, .2); m.scale.setScalar(.5 + u * 1.1); m.material.opacity = Math.sin(u * PI) * .5; });
    if (ph === "abend") a.pp = false;
  }
  function takt(dt, uhr) {
    if (!I) return; schau -= dt || .016; if (schau <= 0) { schau = 5; richte(); } var ak = I.aktiv(); I.etagen.forEach(function (e) { if (!e.nacht) return; var z = e.aus_ && ak !== e.id && !(ph === "abend" && R && R.e === e && !(wer("team0") || {}).aus) ? 1 : 0, m = e.nacht.material; m.opacity += (z - m.opacity) * Math.min(1, (dt || 1) * 2.6); e.nacht.visible = m.opacity > .01; });
    I.fig.a.forEach(function (a) { if (!ist(a, "team") && a.e.nacht) a.aus = a.e.aus_ && ak !== a.e.id; }); if (dt) mitTeam(dt, uhr); if (P) feier(dt, uhr);
  }

  // ================================================================ Party
  function bauParty() {
    var e = I.byId.trades, g = new T.Group(), i, c, q; P = { g: g, e: e, k: 0, t: 0, strahl: [], fleck: [] }; e.g.add(g);
    var ku = new T.Mesh(new T.SphereGeometry(.44, 16, 11), new T.MeshPhongMaterial({ color: 0xdfe7ff, specular: 0xffffff, shininess: 120, flatShading: true, emissive: 0x5a6cb0, emissiveIntensity: .5 })); ku.position.set(0, 2.55, -1.5); g.add(ku); P.ku = ku; var s = new T.Mesh(new T.BoxGeometry(.025, 1, .025), new T.MeshBasicMaterial({ color: 0xcfd6ea })); s.position.set(0, 3.3, -1.5); g.add(s); P.seil = s;
    c = H.leinwand(64, 256); q = c.getContext("2d"); var v = q.createLinearGradient(0, 0, 0, 256); v.addColorStop(0, "rgba(255,255,255,.95)"); v.addColorStop(1, "rgba(255,255,255,.1)"); q.fillStyle = v; q.beginPath(); q.moveTo(30, 0); q.lineTo(34, 0); q.lineTo(64, 256); q.lineTo(0, 256); q.fill(); var tx = H.textur(c), rund = weich("rgba(255,255,255,1)");
    var FA = ["#ff4fa0", "#25e0ff", "#ffd23e", "#7dff6a", "#a26bff", "#ff7a3c", "#4f8bff"]; for (i = 0; i < 7; i++) { var ge = new T.PlaneGeometry(1.1, 1); ge.translate(0, -.5, 0); var m = new T.Mesh(ge, new T.MeshBasicMaterial({ map: tx, color: FA[i], transparent: true, opacity: 0, depthWrite: false, blending: T.AdditiveBlending, side: T.DoubleSide })); m.position.set(0, 2.5, -1.4 + i * .03); g.add(m); P.strahl.push(m); }
    for (i = 0; i < 18; i++) { m = new T.Mesh(new T.PlaneGeometry(1.25, 1.25), new T.MeshBasicMaterial({ map: rund, color: FA[i % 7], transparent: true, opacity: 0, depthWrite: false, blending: T.AdditiveBlending })); g.add(m); P.fleck.push(m); }
    P.wand = new T.Mesh(new T.PlaneGeometry(I.W, I.IH), new T.MeshBasicMaterial({ color: 0xff4fa0, transparent: true, opacity: 0, depthWrite: false, blending: T.AdditiveBlending })); P.wand.position.set(0, I.IH / 2, -.06); g.add(P.wand);
    var n = 170, k = P.konf = new T.InstancedMesh(new T.PlaneGeometry(.12, .075), new T.MeshBasicMaterial({ side: T.DoubleSide }), n), f = new T.Color(); k.frustumCulled = false; P.st = []; for (i = 0; i < n; i++) { P.st.push([(H.rnd(i) - .5) * 15.4, H.rnd(i + 200) * 3.2, -.12 - H.rnd(i + 400) * 3.2, .55 + H.rnd(i + 600) * .7, H.rnd(i + 800) * 7]); k.setColorAt(i, f.set(FA[i % 7])); } g.add(k); P.lampen = FA.map(function (x) { return new T.Color(x); });
  }
  function feier(dt, uhr) {
    P.t += dt; var an = P.t < P.dauer, i, e = P.e, k = P.k = Math.max(0, Math.min(1, P.k + (an ? dt * 1.6 : -dt * 1.2))), M = new T.Matrix4(), q = new T.Quaternion(), u = new T.Euler(), v = new T.Vector3(), s = new T.Vector3(1, 1, 1);
    I.fig.a.forEach(function (a) { if (a.e !== e || ist(a, "team")) return; a.tanz = an ? 1 : 0; a.sieger = an && a.key === P.wer; }); if (!an && k <= 0) { P.g.visible = false; var x = P; P = null; x.e.g.remove(x.g); x.g.traverse(function (m) { if (m.geometry) m.geometry.dispose(); if (m.material) m.material.dispose(); }); return; }
    var y = 2.55 + (1 - k) * 1.3; P.ku.position.y = y; P.ku.rotation.y = uhr * 1.7; P.seil.position.y = y + .9; P.strahl.forEach(function (m, n) { var w = Math.sin(uhr * (.8 + n * .09) + n * 1.75) * 1.22, l = Math.min(2.5 / Math.cos(w), 7.8 / Math.max(.05, Math.abs(Math.sin(w)))); m.rotation.z = w; m.scale.set(.6 + l * .22, l, 1); m.position.y = y - .05; m.material.opacity = k * (.34 + .2 * Math.sin(uhr * 5 + n * 2)); });
    P.fleck.forEach(function (m, n) { var bo = n % 3 === 0; m.position.set(Math.sin(uhr * (.5 + n % 5 * .13) + n * 2.1) * 7.3, bo ? .06 : .7 + (.5 + .5 * Math.sin(uhr * .7 + n * 1.3)) * 1.9, bo ? -.9 - n % 4 * .7 : -5.12); m.rotation.x = bo ? -PI / 2 : 0; m.material.opacity = k * (bo ? .5 : .62); }); P.wand.material.color.copy(P.lampen[Math.floor(uhr * 2.2) % 7]); P.wand.material.opacity = k * (.07 + .07 * Math.max(0, Math.sin(uhr * 13.8)));
    P.st.forEach(function (c, n) { c[1] -= dt * c[3]; if (c[1] < .03) { if (an) c[1] = 3.2; else c[1] = -9; } u.set(uhr * 3 + c[4], uhr * 2.2 + c[4] * 2, c[4]); q.setFromEuler(u); v.set(c[0] + Math.sin(uhr * 1.4 + c[4]) * .16, c[1], c[2]); s.setScalar(k > .15 ? 1 : 0); M.compose(v, q, s); P.konf.setMatrixAt(n, M); }); P.konf.instanceMatrix.needsUpdate = true;
  }
  function feiere(bot, sekunden) { if (!I || ruhig) return false; if (!P) bauParty(); P.t = 0; P.dauer = sekunden || 16; P.wer = "b" + bot; return true; }
  function gewinn(L, jetzt) { return L.filter(function (t) { return t.p >= GUT && (!jetzt || jetzt - t.ta < 86400); })[0] || null; }          // der neueste gute Trade, mit jetzt nur aus den letzten 24 Stunden

  function saetze(bot) {                                                                  // was die Leute gerade dazu sagen
    return { kaffee: [["team0", "Frischer Kaffee! Wer möchte?"], ["bots5", "Erst ein Kaffee, dann die Kurse."]], mittag: [["team0", "Die Pizza ist da!"], ["news1", "Mahlzeit!"]], abend: [["team0", "Ich wische hier noch schnell durch."], [bot ? "b" + bot : "ich", "Feierabend? Nicht für uns Bots."]], nacht: [["team0", "Alles ruhig im Haus."], [bot ? "b" + bot : "ich", "Bitcoin schläft nie, ich auch nicht."]] }[ph] || [];
  }
  return { start: start, takt: takt, dazu: dazu, saetze: saetze, feiere: feiere, gewinn: gewinn, laeuft: function () { return !!P; }, phase: function () { return ph; }, stunde: stunde, GUT: GUT };
})();
