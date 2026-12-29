/* NecroBull: das Hochhaus in 3D (three.js). Zeichnet nur, rechnet nichts. Texte und Zahlen kommen aus app.js. */
var Haus = (function () {
  "use strict";
  var T = THREE, W = 16, TI = 5.2, FH = 3.7, SL = 0.42, IH = FH - SL, SCH = 2.3;      // Breite, Tiefe, Stockhoehe, Decke, Raumhoehe, Schachtbreite
  var FONT = '"Tafel","Arial Narrow",sans-serif', PPU = 112;                            // Pixel pro Einheit auf den Wandtafeln
  var ren, sc, cam, cv, etagen = [], byId = {}, opt, ruhig = false, laeuft = false, pausiert = false, fig, lift, uhr = 0, letzt = 0, langsam = 0, dpr = 1;
  var ziel = null, von = null, jetzt = null, fahrt = 1, fahrtDauer = 900, maus = { x: 0, y: 0, sx: 0, sy: 0 }, hover = null, aktiv = null, dirty = true, schnee, dynamisch = {};

  // ------------------------------------------------------------------ Helfer
  function hex(c) { var n = parseInt(c.slice(1), 16); return [n >> 16, n >> 8 & 255, n & 255]; }
  // Draussen ist es so hell wie gerade in Muenchen (himmel.js). T_ mischt Nacht- und Tagfarbe passend dazu. U_ gehoert zum Design: Raender, die in die Seite uebergehen
  var TAG = !!window.NB_HELL, HELLE = window.NBHimmel ? NBHimmel.helle() : TAG ? 1 : 0, LICHT = window.NBHimmel ? NBHimmel.licht(NBHimmel.jetzt()) : { tag: TAG ? 1 : 0, abend: 0, nacht: TAG ? 0 : 1, lampen: TAG ? 0 : 1, morgen: false }; if (window.NB_HELLE !== undefined) LICHT = { tag: HELLE, abend: 0, nacht: 1 - HELLE, lampen: 1 - HELLE, morgen: false };
  var LAMPEN = LICHT.lampen * (TAG ? .6 : 1); function U_(n, t) { return TAG ? t : n; }
  function T_(n, t) { if (typeof n === "number") return n + (t - n) * HELLE; if (Array.isArray(n)) return n.map(function (x, i) { return typeof x === "number" ? x : T_(x, t[i]); }); return n.charAt(0) === "#" ? mix(n, t, HELLE) : HELLE > .5 ? t : n; }
  function mix(a, b, t) { a = hex(a); b = hex(b); return "#" + a.map(function (x, i) { return ("0" + Math.round(x + (b[i] - x) * t).toString(16)).slice(-2); }).join(""); }
  function rgba(c, a) { return "rgba(" + hex(c).join(",") + "," + a + ")"; }
  function leinwand(w, h) { var c = document.createElement("canvas"); c.width = w; c.height = h; return c; }
  function textur(c) { var t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 4; t.generateMipmaps = true; t.minFilter = T.LinearMipmapLinearFilter; return t; }
  function rnd(s) { var x = Math.sin(s * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); }
  function rr(g, x, y, w, h, r) { g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath(); }

  /* Bausatz: sammelt einfache Koerper mit Farbe und macht daraus ein einziges Netz (schnell auf Handy und iPad) */
  function edel(c) {                                                                      // Moebel und Geraete in den Raeumen: knallige Farben werden gedeckt, der Farbton bleibt
    if (typeof c !== "string" || c.charAt(0) !== "#" || c.length !== 7) return c; var q = hex(c), a = Math.max(q[0], q[1], q[2]), b = Math.min(q[0], q[1], q[2]), s = a ? (a - b) / a : 0; if (s < .34) return c;
    var neu = .34 + (s - .34) * .38, h = a * .9, k = neu / s; return "#" + q.map(function (v) { return ("0" + Math.round(h * (1 - (1 - v / a) * k)).toString(16)).slice(-2); }).join("");
  }
  function Bausatz() { this.teile = []; }
  Bausatz.prototype.add = function (geo, farbe, x, y, z, rx, ry, rz) {
    var g = geo.index ? geo.toNonIndexed() : geo.clone(), n = g.attributes.position.count, c = new T.Color(Bausatz.innen ? edel(farbe) : farbe), a = new Float32Array(n * 3), m = new T.Matrix4();
    for (var i = 0; i < n; i++) { a[i * 3] = c.r; a[i * 3 + 1] = c.g; a[i * 3 + 2] = c.b; }
    g.setAttribute("color", new T.BufferAttribute(a, 3)); if (g.attributes.uv) g.deleteAttribute("uv");
    m.makeRotationFromEuler(new T.Euler(rx || 0, ry || 0, rz || 0)); m.setPosition(x || 0, y || 0, z || 0); g.applyMatrix4(m); this.teile.push(g); return this;
  };
  Bausatz.prototype.box = function (w, h, d, f, x, y, z, ry, r) { return this.add(r ? new T.RoundedBoxGeometry(w, h, d, 2, r) : new T.BoxGeometry(w, h, d), f, x, y, z, 0, ry || 0); };
  Bausatz.prototype.zyl = function (r1, r2, h, f, x, y, z, rx, rz, seg) { return this.add(new T.CylinderGeometry(r1, r2, h, seg || 18), f, x, y, z, rx || 0, 0, rz || 0); };
  Bausatz.prototype.kugel = function (r, f, x, y, z) { return this.add(new T.SphereGeometry(r, 18, 12), f, x, y, z); };
  Bausatz.prototype.netz = function (mat) { return this.teile.length ? new T.Mesh(T.mergeGeometries(this.teile), mat) : new T.Group(); };
  var matt, leucht;

  // ------------------------------------------------------------------ Wandtafel eines Stockwerks
  function maleWand(e) {
    var w = Math.round(W * PPU), h = Math.round(IH * PPU), c = e.wandC || (e.wandC = leinwand(w, h)), g = c.getContext("2d"), f = e.farbe, i;
    var gr = g.createLinearGradient(0, 0, 0, h); gr.addColorStop(0, mix(f, "#070b1c", .40)); gr.addColorStop(.55, mix(f, "#0a1030", .28)); gr.addColorStop(1, mix(f, "#070b1c", .58)); g.fillStyle = gr; g.fillRect(0, 0, w, h);
    g.globalCompositeOperation = "lighter";                                               // Lichtkegel der Deckenlampen
    for (i = 0; i < 4; i++) { var lx = w * (.125 + .25 * i), l = g.createRadialGradient(lx, -10, 8, lx, h * .1, h * 1.05); l.addColorStop(0, rgba(mix(f, "#fff1cf", .72), .50)); l.addColorStop(.45, rgba(mix(f, "#fff1cf", .3), .16)); l.addColorStop(1, rgba(f, 0)); g.fillStyle = l; g.fillRect(0, 0, w, h); }
    g.globalCompositeOperation = "source-over";
    g.fillStyle = rgba("#000000", .10); for (i = 1; i < 12; i++) g.fillRect(w * i / 12, h * .42, 2, h * .58);
    g.fillStyle = rgba(mix(f, "#04060f", .7), .55); g.fillRect(0, h - PPU * .16, w, PPU * .16);
    // Leuchtband mit Name und Zahl
    var by = PPU * (e.rand || .13), bh = PPU * 1.12, bx = PPU * .3, bw = w - PPU * .6;
    rr(g, bx, by, bw, bh, 14); g.fillStyle = mix(f, "#04060f", .86); g.fill(); g.lineWidth = 5; g.strokeStyle = mix(f, "#ffffff", .18); g.stroke();
    g.textBaseline = "alphabetic"; g.font = "800 " + Math.round(PPU * .98) + "px " + FONT; g.fillStyle = "#fff8ea"; g.textAlign = "left"; var ty = by + bh * .5 + PPU * .345; g.fillText(e.name, bx + PPU * .32, ty);
    var nb = g.measureText(e.name).width, max = bw - nb - PPU * 1.3, gz = PPU * .98; g.textAlign = "right"; g.fillStyle = mix(f, "#ffffff", .5);
    do { g.font = "700 " + Math.round(gz) + "px " + FONT; gz -= 4; } while (g.measureText(e.wert || "").width > max && gz > 40);
    g.fillText(e.wert || "", bx + bw - PPU * .32, ty);
    if (e.id === "termine") { g.textAlign = "center"; g.fillStyle = "#ffe9f3"; g.font = "700 " + Math.round(PPU * .25) + "px " + FONT; g.fillText("New York", w * (4.35 + W / 2) / W, h - PPU * .36); g.fillText("Tokio", w * (5.7 + W / 2) / W, h - PPU * .36); }
    // Schatten in den Ecken
    var s = g.createLinearGradient(0, 0, w, 0); s.addColorStop(0, "rgba(3,5,14,.55)"); s.addColorStop(.05, "rgba(3,5,14,0)"); s.addColorStop(.95, "rgba(3,5,14,0)"); s.addColorStop(1, "rgba(3,5,14,.55)"); g.fillStyle = s; g.fillRect(0, 0, w, h);
    if (e.wandT) e.wandT.needsUpdate = true; return c;
  }
  function verlauf(w, h, stops, quer) { var c = leinwand(w, h), g = c.getContext("2d"), l = quer ? g.createLinearGradient(0, 0, w, 0) : g.createLinearGradient(0, 0, 0, h); stops.forEach(function (s) { l.addColorStop(s[0], s[1]); }); g.fillStyle = l; g.fillRect(0, 0, w, h); return textur(c); }

  // ------------------------------------------------------------------ Bildschirme (kleine Kurse, einmal gemalt)
  var schirmT;
  function schirmAtlas() {
    var c = leinwand(512, 512), g = c.getContext("2d");
    for (var i = 0; i < 16; i++) {
      var x = i % 4 * 128, y = (i >> 2) * 128, gut = i % 3 !== 1, v = 64, j; g.fillStyle = "#071025"; g.fillRect(x, y, 128, 128); g.strokeStyle = "rgba(140,170,255,.16)"; g.lineWidth = 1;
      for (j = 1; j < 4; j++) { g.beginPath(); g.moveTo(x, y + j * 32); g.lineTo(x + 128, y + j * 32); g.stroke(); }
      if (i % 4 === 3) { for (j = 0; j < 7; j++) { g.fillStyle = j % 3 ? "rgba(160,190,255,.55)" : "rgba(255,255,255,.85)"; g.fillRect(x + 12, y + 14 + j * 15, 30 + rnd(i * 9 + j) * 70, 6); } }
      else for (j = 0; j < 12; j++) { var d = (rnd(i * 31 + j) - (gut ? .38 : .62)) * 26, n = Math.max(16, Math.min(112, v - d)), up = n < v; g.fillStyle = up ? "#3ddc84" : "#ff5d62"; g.fillRect(x + 8 + j * 9.6, y + Math.min(v, n), 6, Math.max(3, Math.abs(n - v))); g.fillRect(x + 10.5 + j * 9.6, y + Math.min(v, n) - 6, 1.5, Math.abs(n - v) + 12); v = n; }
    }
    schirmT = textur(c);
  }
  function Schirme() { this.g = []; }
  Schirme.prototype.add = function (w, h, x, y, z, nr, ry, rx) {
    var p = new T.PlaneGeometry(w, h), uv = p.attributes.uv, a = nr % 4 / 4, b = 1 - ((nr >> 2) % 4 + 1) / 4, m = new T.Matrix4();
    for (var i = 0; i < uv.count; i++) uv.setXY(i, a + uv.getX(i) / 4, b + uv.getY(i) / 4);
    m.makeRotationFromEuler(new T.Euler(rx || 0, ry || 0, 0)); m.setPosition(x, y, z); p.applyMatrix4(m); this.g.push(p); return this;
  };
  Schirme.prototype.netz = function () { return this.g.length ? new T.Mesh(T.mergeGeometries(this.g), new T.MeshBasicMaterial({ map: schirmT })) : new T.Group(); };

  // ------------------------------------------------------------------ Moebel je Stockwerk. b = matt, l = leuchtend, s = Bildschirme
  function tisch(b, x, z, w, d, f, y) { y = y || 0; b.box(w, .08, d, f, x, y + .78, z, 0, .03).box(w - .12, .56, .06, mix(f, "#05070f", .35), x, y + .46, z + d / 2 - .05).box(.07, .76, d - .1, mix(f, "#05070f", .5), x - w / 2 + .08, y + .38, z).box(.07, .76, d - .1, mix(f, "#05070f", .5), x + w / 2 - .08, y + .38, z); }
  function monitor(b, s, x, y, z, w, h, nr, ry) { b.box(w + .07, h + .07, .06, "#0b1024", x, y + h / 2 + .14, z, ry || 0, .02).box(.08, .16, .08, "#1a2242", x, y + .07, z - .02).box(.3, .03, .2, "#1a2242", x, y + .015, z); s.add(w, h, x + Math.sin(ry || 0) * .035, y + h / 2 + .14, z + Math.cos(ry || 0) * .035, nr, ry); }
  var WINTER = window.NBHimmel ? NBHimmel.winter(NBHimmel.jetzt()) : true, TOEPFE = [];          // im Sommer liegt kein Schnee. An Festen steht statt der Topfpflanze etwas Passendes (feste.js)
  function topf(x, z, k) { var f = window.Feste && Feste.passend().klein; if (!f) return false; TOEPFE.push([x, z, k || 1, f]); return true; }
  function toepfe(g) { TOEPFE.forEach(function (q) { var m = Feste.klein(q[3]); m.position.set(q[0], .02, q[1]); m.scale.multiplyScalar(q[2]); m.rotation.y = q[0] < 0 ? .35 : -.35; g.add(m); }); TOEPFE = []; }
  function pflanze(b, x, z, k) { if (topf(x, z, 1)) return; b.zyl(.17, .13, .3, "#d9c7a8", x, .15, z); for (var i = 0; i < 6; i++) b.add(new T.SphereGeometry(.16, 8, 6), i % 2 ? "#2f9e62" : "#3fbf78", x + Math.sin(i * 1.05) * .13, .5 + (i % 3) * .18 * (k || 1), z + Math.cos(i * 1.05) * .1); }

  var RAUM = {
    trades: function (e, b, l, s, g) {
      var f = e.farbe, holz = mix(f, "#e8efff", .30), i, y = .22; e.pulte = [];
      b.box(W - .8, y, 1.75, mix(f, "#0a1030", .62), 0, y / 2, -4.15);                                       // Podest hinten
      for (i = 0; i < 7; i++) e.pulte.push({ x: -6.3 + i * 2.1, y: y, z: -3.75 });
      for (i = 0; i < 6; i++) e.pulte.push({ x: -5.25 + i * 2.1, y: 0, z: -1.95 });
      e.pulte.forEach(function (p, n) { tisch(b, p.x, p.z, 1.62, .62, holz, p.y); monitor(b, s, p.x + (n % 2 ? .47 : -.47), p.y + .82, p.z - .02, .5, .34, [0, 1, 2, 4, 5, 6, 8, 9, 10, 12, 13][n % 11]); b.box(.2, .02, .14, "#f4f6ff", p.x + (n % 2 ? -.4 : .4), p.y + .83, p.z + .08, .3); });
      e.pultLed = new T.InstancedMesh(new T.PlaneGeometry(1.36, .42), new T.MeshBasicMaterial(), 13); e.pultPf = new T.InstancedMesh(pfeilGeo(), new T.MeshBasicMaterial({ color: 0xffffff }), 13);
      g.add(e.pultLed, e.pultPf); e.plaetze = [{ x: -7.2, z: -.75 }, { x: 7.1, z: -.7 }, { x: 0, z: -.8 }]; e.bahnen = [-.95, -.5, -2.85]; pflanze(b, 7.35, -1.7);
    },
    bots: function (e, b, l, s, g) {
      var f = e.farbe, m = "#c9d2e6", d = "#8c99b8", x = -5.55, y = .98, i;
      b.zyl(.98, .98, .22, d, x, y, -5.02, Math.PI / 2, 0, 40).zyl(.82, .82, .34, m, x, y, -4.98, Math.PI / 2, 0, 40).add(new T.TorusGeometry(.98, .09, 10, 44), mix(f, "#fff", .25), x, y, -4.9).add(new T.TorusGeometry(.36, .045, 8, 30), "#fff3d0", x, y, -4.74).zyl(.12, .12, .16, "#fff3d0", x, y, -4.74, Math.PI / 2);
      for (i = 0; i < 6; i++) b.box(.05, .74, .05, "#fff3d0", x, y, -4.74, 0).teile[b.teile.length - 1].translate(-x, -y, 0).rotateZ(i * Math.PI / 6).translate(x, y, 0);
      for (i = 0; i < 12; i++) b.kugel(.045, "#5c6a8c", x + Math.cos(i * Math.PI / 6) * .72, y + Math.sin(i * Math.PI / 6) * .72, -4.79);
      [[-3.7, -4.3, 7], [-3.25, -4.0, 4], [-3.45, -3.6, 9], [-7.3, -3.4, 5], [-6.9, -3.0, 3]].forEach(function (q) { for (i = 0; i < q[2]; i++) b.zyl(.19, .19, .075, i % 2 ? "#ffd65c" : "#f0b428", q[0] + (rnd(i + q[2]) - .5) * .03, .04 + i * .08, q[1], 0, 0, 20); });
      tisch(b, 5.7, -3.0, 2.7, .7, mix(f, "#5a3410", .45)); monitor(b, s, 5.05, .82, -3.02, .6, .4, 7); monitor(b, s, 6.3, .82, -3.02, .6, .4, 2); b.box(.5, .3, .32, "#3b4668", 6.85, .98, -3.0, 0, .04);
      var px = 1.75; [[0, .8, 0], [-1.45, .56, 1], [1.45, .4, 2]].forEach(function (q) { b.box(1.4, q[1], 1.2, q[2] ? mix(f, "#ffffff", .3) : mix(f, "#ffffff", .1), px + q[0], q[1] / 2, -3.3, 0, .03); });
      e.podest = [[px, .8, -3.3], [px - 1.45, .56, -3.3], [px + 1.45, .4, -3.3]];
      e.podestC = leinwand(1024, 192); e.podestT = textur(e.podestC); e.podestM = [];
      e.podest.forEach(function (q, n) { var p = new T.PlaneGeometry(1.32, q[1] - .08), uv = p.attributes.uv; for (var k = 0; k < uv.count; k++) uv.setX(k, (n + uv.getX(k)) / 3); var me = new T.Mesh(p, new T.MeshBasicMaterial({ map: e.podestT, transparent: true })); me.position.set(q[0], q[1] / 2, q[2] + .615); g.add(me); });
      b.box(2.15, 1.72, .1, "#161d3c", -1.72, .86, -4.98).box(2.27, .1, .62, "#6b4526", -1.72, .05, -4.72).box(2.27, .08, .62, "#6b4526", -1.72, 1.74, -4.72).box(.08, 1.7, .6, "#6b4526", -2.81, .87, -4.72).box(.08, 1.7, .6, "#6b4526", -.63, .87, -4.72).box(2.1, .05, .52, "#8a5f38", -1.72, .9, -4.72); l.box(1.9, .03, .06, "#fff0c4", -1.72, 1.68, -4.5).box(1.9, .03, .06, "#fff0c4", -1.72, .86, -4.5);
      e.plaetze = [{ x: -4.6, z: -2.9, art: "schauen", ry: -2.7 }, { x: 5.7, z: -3.6, art: "tippen", ry: 0 }, { x: -3.15, z: -2.6, art: "zeigen", ry: 2.5 }, { x: -6.6, z: -1.4 }]; e.bahnen = [-1.0, -.55, -1.7];
    },
    risiko: function (e, b, l, s, g) {
      var f = e.farbe, i, x; tisch(b, 0, -3.0, 6.6, .9, "#5a1f22");
      for (i = 0; i < 5; i++) monitor(b, s, -2.7 + i * 1.35, .82, -3.05, .66, .42, [5, 3, 9, 7, 1][i]);
      e.zeiger = []; [[-6.4, .95], [-4.55, .95], [4.55, .95], [6.4, .95]].forEach(function (q, n) {      // Messuhren an der Wand
        b.zyl(.7, .7, .1, "#2a0d12", q[0], q[1], -5.1, Math.PI / 2, 0, 36).add(new T.TorusGeometry(.7, .05, 8, 40), "#ffd9c9", q[0], q[1], -5.04);
        for (i = 0; i < 9; i++) { var a = Math.PI * (1.2 - i / 8 * 1.4); l.box(.05, .15, .02, i < 5 ? "#46e08a" : i < 7 ? "#ffd24a" : "#ff4d4d", q[0], q[1], -5.03).teile[l.teile.length - 1].translate(-q[0], -q[1], 0).translate(0, .55, 0).rotateZ(a - Math.PI / 2).translate(q[0], q[1], 0); }
        var z = new T.Group(), n2 = new T.Mesh(new T.BoxGeometry(.05, .52, .03), new T.MeshBasicMaterial({ color: 0xffffff })); n2.position.y = .22; z.add(n2); z.position.set(q[0], q[1], -4.98); g.add(z); e.zeiger.push(z);
      });
      for (x = -1; x <= 1; x += 2) { b.zyl(.16, .2, .14, "#3a1115", x * 7.3, 1.62, -4.6); l.kugel(.17, "#ff5a4a", x * 7.3, 1.76, -4.6); b.box(.12, 1.55, .12, "#3a1115", x * 7.3, .78, -4.6); }
      for (i = 0; i < 4; i++) b.zyl(.04, .2, .5, i % 2 ? "#ff8a3a" : "#ffffff", -7.2 + i * .42, .25, -1.7).zyl(.24, .24, .04, "#ff8a3a", -7.2 + i * .42, .02, -1.7);
      e.plaetze = [{ x: -2.02, z: -3.75, art: "tippen", ry: 0 }, { x: .68, z: -3.75, art: "tippen", ry: 0 }, { x: 5.4, z: -3.6, art: "schauen", ry: 2.7 }, { x: -5.3, z: -3.4, art: "schauen", ry: -2.8 }, { x: 3.6, z: -1.2 }]; e.bahnen = [-1.1, -.55, -1.9]; e.helm = "#d8d3c6";
    },
    chart: function (e, b, l, s, g) {
      var f = e.farbe; e.chartC = leinwand(1280, 256); e.chartT = textur(e.chartC); var m = new T.Mesh(new T.PlaneGeometry(9.0, 1.62), new T.MeshBasicMaterial({ map: e.chartT })); m.position.set(0, .99, -5.02); g.add(m); b.box(9.2, 1.8, .1, "#120a2c", 0, .99, -5.1, 0, .04);
      tisch(b, -5.9, -2.9, 2.3, .7, mix(f, "#e9e2ff", .25)); monitor(b, s, -6.55, .82, -2.95, .62, .42, 0); monitor(b, s, -5.25, .82, -2.95, .62, .42, 6); tisch(b, 5.9, -2.9, 2.3, .7, mix(f, "#e9e2ff", .25)); monitor(b, s, 5.25, .82, -2.95, .62, .42, 10); monitor(b, s, 6.55, .82, -2.95, .62, .42, 4);
      b.zyl(.035, .035, 1.25, "#d9d0ff", 2.55, .62, -3.2, 0, .25).zyl(.035, .035, 1.25, "#d9d0ff", 3.05, .62, -3.2, 0, -.25).zyl(.13, .17, .85, "#f2ecff", 2.8, 1.36, -3.2, 0, 1.2).zyl(.19, .19, .1, "#ffc531", 3.2, 1.52, -3.2, 0, 1.2); pflanze(b, -7.4, -4.4);
      e.plaetze = [{ x: -3.3, z: -4.0, art: "zeigen", ry: 2.5 }, { x: -5.9, z: -3.55, art: "tippen", ry: 0 }, { x: 5.9, z: -3.55, art: "tippen", ry: 0 }, { x: .4, z: -2.2, art: "schauen", ry: 3.1 }, { x: -1.3, z: -1.2 }]; e.bahnen = [-1.2, -.6, -1.8];
    },
    news: function (e, b, l, s, g) {
      var f = e.farbe, i; b.box(4.6, .1, .95, "#fff0dd", 0, .88, -3.0, 0, .05).box(4.4, .82, .7, mix(f, "#3a1200", .35), 0, .43, -3.0, 0, .05); l.box(4.4, .06, .02, "#ffd9a8", 0, .66, -2.64).box(4.4, .06, .02, "#ffd9a8", 0, .2, -2.64); monitor(b, s, -1.7, .93, -3.0, .5, .32, 3); monitor(b, s, 1.7, .93, -3.0, .5, .32, 7);
      e.tickC = leinwand(4096, 80); e.tickT = textur(e.tickC); e.tickT.wrapS = T.RepeatWrapping; e.tickT.repeat.x = .5; var m = new T.Mesh(new T.PlaneGeometry(W - .7, .46), new T.MeshBasicMaterial({ map: e.tickT })); m.position.set(0, 1.66, -5.08); g.add(m); e.tick = m; b.box(W - .5, .58, .08, "#2a1206", 0, 1.66, -5.14);
      b.box(2.3, 1.05, 1.2, "#6b7694", 5.9, .53, -3.7, 0, .06).box(2.0, .32, .9, "#8d99b8", 5.9, 1.18, -3.7, 0, .05).box(.8, .05, .7, "#ffffff", 4.55, .72, -3.6); for (i = 0; i < 3; i++) b.zyl(.17, .17, 1.24, i % 2 ? "#e6ebf7" : "#c2cbe0", 5.25 + i * .62, 1.3, -3.7, Math.PI / 2, 0, 20); l.box(.12, .12, .02, "#46e08a", 6.7, .8, -3.09).box(.12, .12, .02, "#ffd24a", 6.45, .8, -3.09);
      for (i = 0; i < 6; i++) b.box(.62, .07, .44, i % 2 ? "#ffffff" : "#efe6d8", 3.75 + rnd(i) * .05, .04 + i * .075, -3.2, rnd(i + 3) * .3);
      b.zyl(.03, .03, 1.2, "#1c2036", -3.45, .6, -1.35, 0, .2).zyl(.03, .03, 1.2, "#1c2036", -3.0, .6, -1.35, 0, -.2).box(.62, .4, .36, "#232946", -3.22, 1.36, -1.35, .5, .04).zyl(.13, .13, .26, "#0b1024", -2.92, 1.36, -1.6, Math.PI / 2 - .35, 0); l.box(.07, .07, .02, "#ff3b30", -3.45, 1.5, -1.2);
      tisch(b, -6.2, -3.3, 2.4, .7, mix(f, "#fff0dd", .3)); monitor(b, s, -6.85, .82, -3.35, .6, .42, 11); monitor(b, s, -5.55, .82, -3.35, .6, .42, 15);
      e.plaetze = [{ x: -.7, z: -3.7, art: "reden", ry: 0 }, { x: .8, z: -3.7, art: "reden", ry: 0 }, { x: -6.2, z: -3.95, art: "tippen", ry: 0 }, { x: 4.2, z: -2.4, art: "schauen", ry: 2.2 }, { x: -3.6, z: -.8, art: "schauen", ry: 2.6 }, { x: 6.8, z: -1.1 }]; e.bahnen = [-.95, -.5, -1.9]; e.papier = true; e.kopfhoerer = true;
    },
    termine: function (e, b, l, s, g) {
      var f = e.farbe; e.kalC = leinwand(768, 420); e.kalT = textur(e.kalC); var m = new T.Mesh(new T.PlaneGeometry(3.0, 1.64), new T.MeshBasicMaterial({ map: e.kalT })); m.position.set(-4.4, .99, -5.02); g.add(m); b.box(3.16, 1.8, .1, "#3a0d24", -4.4, .99, -5.1, 0, .04);
      e.uhren = [uhrBauen(b, g, 0, .98, .74, null), uhrBauen(b, g, 4.35, 1.1, .43, null), uhrBauen(b, g, 5.7, 1.1, .43, null)]; e.uhrZ = ["Europe/Berlin", "America/New_York", "Asia/Tokyo"];
      tisch(b, 2.3, -2.9, 2.6, .7, mix(f, "#ffe6f0", .3)); monitor(b, s, 1.62, .82, -2.95, .6, .42, 7); monitor(b, s, 2.98, .82, -2.95, .6, .42, 3); b.zyl(.2, .02, .28, "#ffe9b8", 6.9, 1.28, -3.6).zyl(.02, .2, .28, "#ffe9b8", 6.9, 1.0, -3.6).zyl(.24, .24, .05, "#7a1f4a", 6.9, 1.45, -3.6).zyl(.24, .24, .05, "#7a1f4a", 6.9, .83, -3.6).box(.7, .8, .6, mix(f, "#3a0d24", .5), 6.9, .4, -3.6, 0, .04); pflanze(b, -7.3, -3.9);
      e.plaetze = [{ x: -2.4, z: -4.1, art: "zeigen", ry: -2.4 }, { x: 2.3, z: -3.55, art: "tippen", ry: 0 }, { x: 0, z: -3.0, art: "schauen", ry: 3.1 }, { x: -5.6, z: -1.3 }]; e.bahnen = [-1.1, -.55, -1.9];
    },
    welt: function (e, b, l, s, g) {
      var f = e.farbe; b.zyl(.7, .85, .3, "#0d3a40", 0, .15, -3.3, 0, 0, 36).zyl(.1, .14, .3, "#9fe8ec", 0, .42, -3.3).add(new T.TorusGeometry(.93, .035, 8, 50, Math.PI * 1.15), "#ffe0a0", 0, 1.26, -3.3, 0, 0, -Math.PI * .58);
      e.globus = new T.Mesh(new T.SphereGeometry(.82, 40, 28), new T.MeshPhongMaterial({ map: globusTextur(f), shininess: 40, specular: 0x335566 })); e.globus.position.set(0, 1.26, -3.3); e.globus.rotation.z = .32; g.add(e.globus);
      e.ampel = []; b.box(.52, 1.5, .4, "#0c1a24", 6.9, 1.02, -4.3, 0, .06).zyl(.06, .06, .3, "#0c1a24", 6.9, .15, -4.3).zyl(.3, .34, .08, "#0c1a24", 6.9, .04, -4.3); [["#ff4d4d", 1.5], ["#ffd24a", 1.02], ["#46e08a", .54]].forEach(function (q) { var k = new T.Mesh(new T.CircleGeometry(.17, 28), new T.MeshBasicMaterial({ color: q[0] })); k.position.set(6.9, q[1], -4.09); g.add(k); e.ampel.push([k, q[0]]); });
      tisch(b, -5.4, -3.1, 3.4, .75, mix(f, "#e4ffff", .3)); [-6.7, -5.4, -4.1].forEach(function (x, i) { monitor(b, s, x, .82, -3.15, .6, .42, [8, 14, 2][i]); }); tisch(b, 4.2, -3.1, 2.2, .7, mix(f, "#e4ffff", .3)); monitor(b, s, 3.55, .82, -3.15, .6, .42, 12); monitor(b, s, 4.85, .82, -3.15, .6, .42, 5);
      e.plaetze = [{ x: -1.5, z: -2.6, art: "zeigen", ry: 1.6 }, { x: -6.05, z: -3.8, art: "tippen", ry: 0 }, { x: -4.75, z: -3.8, art: "tippen", ry: 0 }, { x: 4.2, z: -3.75, art: "tippen", ry: 0 }, { x: 1.7, z: -2.4, art: "schauen", ry: -2.2 }]; e.bahnen = [-1.1, -.55, -1.7];
    },
    archiv: function (e, b, l, s, g) {
      var i, j, k, r = 0; for (i = 0; i < 4; i++) { var x = -6.1 + i * 3.1; b.box(2.7, .06, .6, "#5b5148", x, .05, -4.6).box(2.7, .06, .6, "#5b5148", x, .66, -4.6).box(2.7, .06, .6, "#5b5148", x, 1.27, -4.6).box(.07, 1.75, .6, "#4a423a", x - 1.35, .88, -4.6).box(.07, 1.75, .6, "#4a423a", x + 1.35, .88, -4.6);
        for (j = 0; j < 3; j++) for (k = 0; k < 7; k++) { r++; if (rnd(r) > .14) b.box(.3, .34 + rnd(r + 9) * .14, .42, ["#8b93a7", "#a88f6d", "#6f7a92", "#b8a078", "#59637c"][Math.floor(rnd(r + 5) * 5)], x - 1.14 + k * .38, .28 + j * .61, -4.55); } }
      tisch(b, 5.7, -3.0, 1.9, .7, "#7a6248"); b.zyl(.02, .02, .45, "#c8b27a", 5.2, 1.05, -3.05).zyl(.05, .19, .18, "#3f7d5a", 5.2, 1.3, -3.05); l.kugel(.07, "#ffe9b0", 5.2, 1.2, -3.05); for (i = 0; i < 4; i++) b.box(.42, .06, .32, i % 2 ? "#e9dfc8" : "#cfc3a5", 6.0, .85 + i * .06, -2.95, rnd(i) * .5);
      b.box(1.2, .06, .6, "#6f7a92", 2.2, .42, -1.9).box(.5, .4, .42, "#b8a078", 1.95, .65, -1.9).box(.44, .3, .42, "#8b93a7", 2.5, .6, -1.9); [[1.7, -1.65], [2.7, -1.65], [1.7, -2.15], [2.7, -2.15]].forEach(function (q) { b.zyl(.08, .08, .06, "#222", q[0], .08, q[1], Math.PI / 2); b.zyl(.02, .02, .34, "#444c60", q[0], .25, q[1]); });
      e.plaetze = [{ x: 5.7, z: -3.6, art: "tippen", ry: 0 }, { x: -3.0, z: -3.4, art: "schauen", ry: 3.1 }]; e.bahnen = [-1.1, -.7];
    }
  };
  function pfeilGeo() { var s = new T.Shape(); s.moveTo(0, .13); s.lineTo(.13, -.09); s.lineTo(-.13, -.09); s.closePath(); return new T.ExtrudeGeometry(s, { depth: .01, bevelEnabled: false }); }
  function uhrBauen(b, g, x, y, r) {
    b.zyl(r, r, .1, "#fff7ee", x, y, -5.08, Math.PI / 2, 0, 40).add(new T.TorusGeometry(r, .05, 8, 44), "#4a1030", x, y, -5.02); for (var i = 0; i < 12; i++) b.box(.03, i % 3 ? .07 : .13, .02, "#4a1030", x + Math.sin(i * Math.PI / 6) * r * .8, y + Math.cos(i * Math.PI / 6) * r * .8, -5.02);
    var u = [[.5, .06], [.74, .04]].map(function (q) { var z = new T.Group(), m = new T.Mesh(new T.BoxGeometry(q[1], r * q[0], .02), new T.MeshBasicMaterial({ color: 0x2a0818 })); m.position.y = r * q[0] / 2 - .03; z.add(m); z.position.set(x, y, -4.99); g.add(z); return z; }); return u;
  }
  function globusTextur(f) {
    var c = leinwand(512, 256), g = c.getContext("2d"), L = [[70, 62, 46, 26], [98, 92, 30, 22], [84, 40, 58, 12], [140, 150, 22, 34], [150, 178, 14, 26], [262, 66, 28, 14], [270, 116, 32, 30], [282, 156, 18, 24], [330, 58, 74, 24], [360, 84, 44, 18], [352, 108, 12, 14], [396, 112, 16, 12], [430, 168, 28, 16], [250, 40, 12, 8], [404, 74, 26, 16]];
    g.fillStyle = "#0b4a56"; g.fillRect(0, 0, 512, 256); g.strokeStyle = "rgba(180,255,250,.18)"; for (var i = 0; i < 12; i++) { g.beginPath(); g.moveTo(i * 43, 0); g.lineTo(i * 43, 256); g.stroke(); if (i < 7) { g.beginPath(); g.moveTo(0, i * 40); g.lineTo(512, i * 40); g.stroke(); } }
    g.fillStyle = mix(f, "#eafff2", .45); L.forEach(function (q) { g.beginPath(); g.ellipse(q[0], q[1], q[2], q[3], 0, 0, 7); g.fill(); }); return textur(c);
  }

  // ------------------------------------------------------------------ Dynamische Tafeln
  // Die Vitrine im 2. Stock: ein goldener Pokal je fertigem Monat, hoechstens die letzten acht. Vor dem ersten steht ein grauer Platzhalter
  dynamisch.pokale = function (e, n) {
    if (e.pokN === n) return; e.pokN = n; if (e.pokG) { e.g.remove(e.pokG); e.pokG.traverse(function (m) { if (m.geometry) m.geometry.dispose(); }); } var b = new Bausatz(), z = Math.min(8, n), i; for (i = 0; i < Math.max(1, z); i++) {
      var g = z ? "#ffd04a" : "#5a648c", d = z ? "#c98f1f" : "#444d70", x = -2.42 + i % 4 * .47, y = i < 4 ? .925 : .1, h = i < 4 ? 1 : 1; b.box(.26, .08, .2, z ? "#2a2036" : "#3a4263", x, y + .04, -4.68).zyl(.045, .1, .14, d, x, y + .15, -4.68, 0, 0, 12).zyl(.17, .06, .26, g, x, y + .35, -4.68, 0, 0, 18).zyl(.18, .18, .03, d, x, y + .485, -4.68, 0, 0, 18); [-1, 1].forEach(function (k) { b.add(new T.TorusGeometry(.075, .02, 6, 14), g, x + k * .19, y + .37, -4.68); });
    } e.pokG = new T.Group(); e.pokG.add(b.netz(matt)); e.g.add(e.pokG); dirty = true;
  };
  dynamisch.podest = function (e, p) { var g = e.podestC.getContext("2d"), w = 1024 / 3; g.clearRect(0, 0, 1024, 192); (p || []).slice(0, 3).forEach(function (q, i) { var h = [192, 192, 192][i]; g.textAlign = "center"; g.fillStyle = "#3a2600"; g.font = "800 " + [92, 104, 120][i] + "px " + FONT; g.fillText(i + 1, w * (i + .5), [82, 96, 118][i]); g.font = "700 " + [44, 52, 62][i] + "px " + FONT; g.fillText(q, w * (i + .5), [142, 166, 184][i], w - 16); }); e.podestT.needsUpdate = true; };
  dynamisch.chart = function (e, k) {
    var c = e.chartC, g = c.getContext("2d"), w = c.width, h = c.height, i, mn = 1e12, mx = 0; g.fillStyle = "#0c0722"; g.fillRect(0, 0, w, h); if (!k || k.length < 5) return; k = k.slice(-110); k.forEach(function (x) { mn = Math.min(mn, x[3]); mx = Math.max(mx, x[2]); }); var Y = function (v) { return 16 + (mx - v) / (mx - mn) * (h - 32); }, b = w / k.length;
    g.strokeStyle = "rgba(190,170,255,.16)"; g.lineWidth = 2; for (i = 1; i < 4; i++) { g.beginPath(); g.moveTo(0, h * i / 4); g.lineTo(w, h * i / 4); g.stroke(); }
    k.forEach(function (x, i) { var up = x[4] >= x[1]; g.fillStyle = up ? "#3ddc84" : "#ff5d62"; g.fillRect(i * b + b * .44, Y(x[2]), Math.max(2, b * .14), Y(x[3]) - Y(x[2])); g.fillRect(i * b + b * .14, Y(Math.max(x[1], x[4])), b * .72, Math.max(3, Math.abs(Y(x[1]) - Y(x[4])))); });
    var ly = Y(k[k.length - 1][4]); g.strokeStyle = "#ffffff"; g.setLineDash([10, 8]); g.beginPath(); g.moveTo(0, ly); g.lineTo(w, ly); g.stroke(); g.setLineDash([]); e.chartT.needsUpdate = true;
  };
  dynamisch.ticker = function (e, t) { var c = e.tickC, g = c.getContext("2d"), s = 0, i; g.fillStyle = "#1a0b03"; g.fillRect(0, 0, 4096, 80); g.font = "700 56px " + FONT; g.textAlign = "left"; g.fillStyle = "#ffcf8a"; var tx = (t || "") + "     ", b = g.measureText(tx).width || 1, n = Math.max(1, Math.round(4096 / b)); g.save(); g.scale(4096 / (b * n), 1); for (i = 0; i < n; i++) g.fillText(tx, i * b, 60); g.restore(); e.tickT.needsUpdate = true; };
  dynamisch.kalender = function (e, k) {
    var c = e.kalC, g = c.getContext("2d"), d = new Date(k.jahr, k.monat, 1), v = (d.getDay() + 6) % 7, n = new Date(k.jahr, k.monat + 1, 0).getDate(), i; g.fillStyle = "#fff6fa"; g.fillRect(0, 0, 768, 420); g.fillStyle = e.farbe; g.fillRect(0, 0, 768, 84); g.fillStyle = "#fff"; g.font = "800 66px " + FONT; g.textAlign = "left"; g.fillText(k.name, 24, 64);
    g.textAlign = "center"; g.font = "700 46px " + FONT; for (i = 1; i <= n; i++) { var p = v + i - 1, x = 58 + p % 7 * 108, y = 142 + Math.floor(p / 7) * 54; if (i === k.heute) { g.fillStyle = "#2a0818"; rr(g, x - 42, y - 41, 84, 50, 8); g.fill(); g.fillStyle = "#fff"; } else if (k.termine.indexOf(i) >= 0) { g.fillStyle = e.farbe; rr(g, x - 42, y - 41, 84, 50, 8); g.fill(); g.fillStyle = "#fff"; } else g.fillStyle = "#5a3044"; g.fillText(i, x, y); } e.kalT.needsUpdate = true;
  };
  dynamisch.ampel = function (e, r) { e.ampel.forEach(function (q, i) { q[0].material.color.set(i === (r < 0 ? 0 : r > 0 ? 2 : 1) ? q[1] : mix(q[1], "#0c1a24", .86)); }); };
  dynamisch.zeiger = function (e, v) { e.zeigerZiel = v; };

  // ------------------------------------------------------------------ Agenten
  var HAUT = ["#f3c9a5", "#e0a77c", "#c4835a", "#8d5a3a", "#ffdcc0", "#a9714a"], HAAR = ["#2a1c14", "#5a3820", "#d9a441", "#1a1a22", "#b5532a", "#e9e4da", "#7a4a24"];
  function Figuren(n) {
    var g = new T.Group(), M = function (geo, basic) { var m = new T.InstancedMesh(geo, basic ? new T.MeshBasicMaterial({ color: 0x141826 }) : new T.MeshPhongMaterial({ shininess: 26, specular: 0x222636 }), n); m.instanceMatrix.setUsage(T.DynamicDrawUsage); m.frustumCulled = false; g.add(m); return m; };
    var rumpf = new T.CapsuleGeometry(.215, .33, 5, 14); rumpf.scale(1, 1, .78); var bein = new T.CapsuleGeometry(.082, .33, 4, 10); bein.translate(0, -.24, 0); var schuh = new T.BoxGeometry(.15, .1, .27); schuh.translate(0, -.5, .05); var arm = new T.CapsuleGeometry(.062, .34, 4, 8); arm.translate(0, -.2, 0); var hand = new T.SphereGeometry(.072, 10, 8); hand.translate(0, -.42, 0);
    var haar = new T.SphereGeometry(.272, 20, 12, 0, 7, 0, Math.PI * .5); haar.rotateX(-.42); haar.translate(0, .012, -.012); var lang = new T.SphereGeometry(.27, 16, 12, 0, 7, 0, Math.PI * .72); lang.rotateX(-.95); lang.scale(1.04, 1.12, 1.02); lang.translate(0, -.02, -.035); var dutt = new T.SphereGeometry(.11, 12, 8); dutt.translate(0, .29, -.08);
    var auge = T.mergeGeometries([new T.SphereGeometry(.03, 8, 6).translate(.085, .01, .235), new T.SphereGeometry(.03, 8, 6).translate(-.085, .01, .235)]), schild = new T.BoxGeometry(.1, .13, .02); schild.translate(.09, .06, .17);
    var helm = T.mergeGeometries([new T.SphereGeometry(.292, 18, 10, 0, 7, 0, Math.PI * .48).translate(0, .04, 0), new T.CylinderGeometry(.36, .36, .03, 22).translate(0, .06, .03)]), kopfh = T.mergeGeometries([new T.TorusGeometry(.285, .028, 6, 20, Math.PI), new T.SphereGeometry(.085, 10, 8).translate(.285, 0, 0), new T.SphereGeometry(.085, 10, 8).translate(-.285, 0, 0)]), papier = new T.BoxGeometry(.24, .02, .32); papier.translate(0, -.42, .16); var tasse = T.mergeGeometries([new T.CylinderGeometry(.085, .068, .17, 14), new T.TorusGeometry(.05, .016, 6, 12).translate(.09, 0, 0)].map(function (q) { return q.index ? q.toNonIndexed() : q; })), pizza = new T.CylinderGeometry(.19, .19, .035, 3); pizza.scale(.8, 1, 1.25);
    this.g = g; this.n = n; this.t = { rumpf: M(rumpf), kopf: M(new T.SphereGeometry(.255, 22, 16)), beinL: M(bein), beinR: M(bein), schuhL: M(schuh), schuhR: M(schuh), armL: M(arm), armR: M(arm), handL: M(hand), handR: M(hand), haar: M(haar), lang: M(lang), dutt: M(dutt), auge: M(auge, 1), schild: M(schild), helm: M(helm), kopfh: M(kopfh), papier: M(papier), tasse: M(tasse), pizza: M(pizza) };
    var sg = leinwand(64, 64), c = sg.getContext("2d"), r = c.createRadialGradient(32, 32, 2, 32, 32, 31); r.addColorStop(0, "rgba(0,0,0,.55)"); r.addColorStop(1, "rgba(0,0,0,0)"); c.fillStyle = r; c.fillRect(0, 0, 64, 64);
    var sp = new T.PlaneGeometry(.86, .62); sp.rotateX(-Math.PI / 2); this.schatten = new T.InstancedMesh(sp, new T.MeshBasicMaterial({ map: textur(sg), transparent: true, depthWrite: false }), n); this.schatten.frustumCulled = false; g.add(this.schatten); this.a = [];
  }
  var m0 = new T.Matrix4(), m1 = new T.Matrix4(), m2 = new T.Matrix4(), eu = new T.Euler(), qu = new T.Quaternion(), v1 = new T.Vector3(), eins = new T.Vector3(1, 1, 1), NULLM = new T.Matrix4().makeScale(0, 0, 0);
  function teil(mesh, i, basis, x, y, z, rx, ry, rz, s) { eu.set(rx || 0, ry || 0, rz || 0); qu.setFromEuler(eu); v1.set(x, y, z); m1.compose(v1, qu, s ? new T.Vector3(s, s, s) : eins); m2.multiplyMatrices(basis, m1); mesh.setMatrixAt(i, m2); }
  Figuren.prototype.setze = function (liste) {
    var t = this.t, me = this, alt = {}, c = new T.Color(); this.a.forEach(function (a) { alt[a.key] = a; });
    this.a = liste.slice(0, this.n).map(function (q, i) {
      var a = alt[q.key]; if (!a) { a = { key: q.key, e: q.e, s: q.seed, x: q.x, z: q.z, ry: 0, ph: rnd(q.seed) * 6, warte: rnd(q.seed + 1) * 5, weg: [], art: "stehen", tempo: .9 + rnd(q.seed + 2) * .45, gr: .93 + rnd(q.seed + 3) * .14 }; } a.bot = q.bot; a.y = q.y || 0;
      if (q.fest) { var neu = !a.fest || a.fest.x !== q.fest.x || a.fest.z !== q.fest.z; a.fest = q.fest; if (neu) { if (alt[q.key] && !ruhig) { a.weg = wegZu(a, q.fest); } else { a.x = q.fest.x; a.z = q.fest.z; a.ry = q.fest.ry || 0; a.art = q.fest.art || "stehen"; a.weg = []; } } } else if (a.fest) { a.fest = null; a.warte = 0; }
      var f = q.farbe || q.e.farbe, sd = q.seed, an = mix(f, sd % 3 === 0 ? "#ffffff" : "#0a1030", sd % 3 === 0 ? .22 : (sd % 3) * .12), S = function (n, col) { t[n].setColorAt(i, c.set(col)); }, ha = HAUT[Math.floor(rnd(sd + 5) * 6)], hr = HAAR[Math.floor(rnd(sd + 6) * 7)], fr = rnd(sd + 7);
      a.fr = q.kappe ? "helm" : q.e.helm ? "helm" : fr < .5 ? "haar" : fr < .8 ? "lang" : "dutt"; a.kh = q.e.kopfhoerer && sd % 2 === 0; a.pp = q.e.papier && sd % 2 === 1;
      S("rumpf", an); S("armL", an); S("armR", an); S("kopf", ha); S("handL", ha); S("handR", ha); S("beinL", mix(f, "#0b1024", .72)); S("beinR", mix(f, "#0b1024", .72)); S("schuhL", "#141826"); S("schuhR", "#141826"); S("haar", hr); S("lang", hr); S("dutt", hr); S("schild", "#ffffff"); S("helm", q.kappe || q.e.helm || "#fff"); S("kopfh", "#20263f"); S("papier", "#ffffff"); S("tasse", ["#ffffff", "#ffcf5c", "#ff7a6b", "#7fd8ff"][sd % 4]); S("pizza", "#ffb63d"); S("auge", "#141826"); return a;
    });
    for (var k in t) { if (t[k].instanceColor) t[k].instanceColor.needsUpdate = true; for (var i = this.a.length; i < this.n; i++) t[k].setMatrixAt(i, NULLM); } for (i = this.a.length; i < this.n; i++) this.schatten.setMatrixAt(i, NULLM);
  };
  function wegZu(a, p) { var e = a.e, b = e.bahnen || [-1]; if (!b.length) return [{ x: p.x, z: p.z, ende: p }]; var lane = b[Math.floor(Math.random() * b.length)], w = []; if (Math.abs(p.x - a.x) > .4) w.push({ x: a.x, z: lane }, { x: p.x, z: lane }); w.push({ x: p.x, z: p.z, ende: p }); return w; }
  Figuren.prototype.kopf = function (key, v) { var a = this.a.filter(function (q) { return q.key === key; })[0]; if (!a || a.aus) return false; v.set(a.x, a.e.y + (a.fest ? a.fest.y || 0 : 0) + (a.e.hoehe ? a.e.hoehe(a.x, a.z) : 0) + 1.92 * a.gr, a.z); if (a.e.M) v.applyMatrix4(a.e.M); return true; };          // Punkt ueber dem Kopf, dort sitzt die Sprechblase
  Figuren.prototype.redet = function (key) { this.a.forEach(function (a) { a.redet = a.key === key; if (a.redet && !a.fest) { a.weg = []; a.zr = 0; a.warte = 9; } }); };
  Figuren.prototype.tick = function (dt) {
    var t = this.t, me = this;
    this.a.forEach(function (a, i) {
      var geht = 0; if (a.aus) { for (var w in t) t[w].setMatrixAt(i, NULLM); me.schatten.setMatrixAt(i, NULLM); return; }          // hat Feierabend
      if (a.weg.length) { var p = a.weg[0], dx = p.x - a.x, dz = p.z - a.z, d = Math.hypot(dx, dz), s = a.tempo * dt * (a.e.eifer || 1); if (d <= s || d < .02) { a.x = p.x; a.z = p.z; if (p.ende) { a.zr = p.ende.ry === undefined ? (rnd(a.s + uhr) - .5) * 1.2 : p.ende.ry; a.art = p.ende.art || "stehen"; a.warte = 3 + Math.random() * 7; } a.weg.shift(); } else { a.x += dx / d * s; a.z += dz / d * s; a.zr = Math.atan2(dx, dz); geht = 1; a.ph += s * 6.2; } }
      else if (!a.fest) { a.warte -= dt; if (a.warte <= 0 && !ruhig) { var pl = a.e.plaetze || [], q = (a.e.nurPlatz || Math.random() < .6) && pl.length ? pl[Math.floor(Math.random() * pl.length)] : { x: (Math.random() - .5) * ((a.e.w || W) - 2), z: (a.e.bahnen || [-1])[Math.floor(Math.random() * (a.e.bahnen || [1]).length)] }; if (!me.a.some(function (b) { return b !== a && b.e === a.e && Math.hypot(b.x - q.x, b.z - q.z) < .7; })) a.weg = wegZu(a, q); else a.warte = 1; a.art = "stehen"; } }
      if (a.zr !== undefined) { var u = a.zr - a.ry; while (u > Math.PI) u -= 2 * Math.PI; while (u < -Math.PI) u += 2 * Math.PI; a.ry += u * Math.min(1, dt * 9); }
      var z = uhr * 1.6 + a.s, sw = geht ? Math.sin(a.ph) * .62 : 0, hub = geht ? Math.abs(Math.cos(a.ph)) * .045 : Math.sin(z) * .008, aL = -sw * .85, aR = sw * .85, zL = .1, zR = -.1, nick = 0, dreh = geht ? 0 : Math.sin(z * .45) * .25;
      if (!geht) { if (a.redet && a.art !== "tippen" && a.art !== "winken") { aL = -.7 + Math.sin(z * 2.6) * .42; aR = -.6 + Math.cos(z * 2.1) * .42; nick = Math.sin(z * 3.4) * .06; dreh *= .3; } else if (a.art === "tippen") { aL = -1.05 + Math.sin(uhr * 11 + a.s) * .07; aR = -1.05 + Math.sin(uhr * 13 + a.s * 2) * .07; nick = .12; dreh *= .5; } else if (a.art === "zeigen") { aR = -1.75 + Math.sin(z) * .1; zR = -.3; } else if (a.art === "reden") { aL = -.55 + Math.sin(z * 2.1) * .3; aR = -.45 + Math.cos(z * 1.7) * .3; nick = Math.sin(z * 3) * .04; } else if (a.art === "schauen") { nick = -.08; } else if (a.art === "winken") { var wi = (uhr + 1) % 9 < 2.4; aR = wi ? -2.8 : -.1; zR = wi ? -.32 + Math.sin(uhr * 10) * .3 : -.1; dreh *= .6; } } if (a.pp && geht) aR = -.9;
      if (a.ding) { var sl = (uhr * .9 + a.s) % 6; aR = geht ? -1.1 : -1.12 - (sl < 1.2 ? Math.sin(sl / 1.2 * Math.PI) * .95 : 0); zR = .16; }
      if (a.tanz) { var ta = uhr * 7.4 + a.s * 1.7; hub = Math.abs(Math.sin(ta)) * (a.sieger ? .42 : .15); aL = -2.65 + Math.sin(ta) * .5; aR = -2.65 - Math.sin(ta) * .5; zL = .34; zR = -.34; dreh = Math.sin(ta * .5) * .4; a.ry = (a.zr || 0) + Math.sin(ta * .5) * .75; }
      eu.set(0, a.ry, 0); qu.setFromEuler(eu); var ho = a.e.y + (a.fest ? a.fest.y || 0 : 0) + (a.e.hoehe ? a.e.hoehe(a.x, a.z) : 0); v1.set(a.x, ho + hub, a.z); m0.compose(v1, qu, new T.Vector3(a.gr, a.gr, a.gr)); if (a.e.M) m0.premultiply(a.e.M);
      teil(t.rumpf, i, m0, 0, .95, 0); teil(t.kopf, i, m0, 0, 1.5, 0, nick, dreh, 0); teil(t.auge, i, m0, 0, 1.5, 0, nick, dreh, 0); teil(t.beinL, i, m0, .1, .62, 0, sw); teil(t.beinR, i, m0, -.1, .62, 0, -sw); teil(t.schuhL, i, m0, .1, .62, 0, sw); teil(t.schuhR, i, m0, -.1, .62, 0, -sw);
      teil(t.armL, i, m0, .255, 1.17, 0, aL, 0, zL); teil(t.armR, i, m0, -.255, 1.17, 0, aR, 0, zR); teil(t.handL, i, m0, .255, 1.17, 0, aL, 0, zL); teil(t.handR, i, m0, -.255, 1.17, 0, aR, 0, zR); teil(t.schild, i, m0, 0, .98, .015);
      ["haar", "lang", "dutt", "helm"].forEach(function (n) { if (a.fr === n || a.fr === "dutt" && n === "haar") teil(t[n], i, m0, 0, 1.5, 0, nick, dreh, 0); else t[n].setMatrixAt(i, NULLM); }); if (a.kh) teil(t.kopfh, i, m0, 0, 1.52, 0, nick, dreh, 0); else t.kopfh.setMatrixAt(i, NULLM); if (a.pp) teil(t.papier, i, m0, -.255, 1.17, 0, aR, 0, zR); else t.papier.setMatrixAt(i, NULLM); ["tasse", "pizza"].forEach(function (n) { if (a.ding === n && !a.tanz) teil(t[n], i, m0, -.235, 1.24 - .42 * Math.cos(aR), .05 - .42 * Math.sin(aR), 0, .5, 0); else t[n].setMatrixAt(i, NULLM); });
      m1.makeTranslation(a.x, ho + .03, a.z); if (a.e.M) m1.premultiply(a.e.M); me.schatten.setMatrixAt(i, m1);
    });
    for (var k in t) t[k].instanceMatrix.needsUpdate = true; this.schatten.instanceMatrix.needsUpdate = true;
  };

  // ------------------------------------------------------------------ Haus, Dach, Umgebung
  function baue() {
    matt = new T.MeshLambertMaterial({ vertexColors: true }); leucht = new T.MeshBasicMaterial({ vertexColors: true }); schirmAtlas();
    var bet = T_("#26305a", "#dfe6f4"), betD = T_("#1a2247", "#b7c3de"), H = etagen.length, oben = etagen[H - 1].y + FH, b = new Bausatz(), x0 = -W / 2, xR = W / 2, sx = xR + .25 + SCH / 2, wand = xR + .5 + SCH;
    etagen.forEach(function (e, n) {
      var g = new T.Group(), f = e.farbe, bb = new Bausatz(), l = new Bausatz(), s = new Schirme(); g.position.y = e.y; sc.add(g); e.g = g;
      var mitte = (etagen[0].y + oben) / 2 + 1.4, drop = (mitte - (e.y + IH)) * TI / ((oben - etagen[0].y + 5) / 2 / TAN); e.rand = Math.max(.13, Math.min(.62, drop + .1)); maleWand(e); e.wandT = textur(e.wandC); var w = new T.Mesh(new T.PlaneGeometry(W, IH), new T.MeshBasicMaterial({ map: e.wandT })); w.position.set(0, IH / 2, -TI); g.add(w);
      var bo = e.bodenM = new T.Mesh(new T.PlaneGeometry(W, TI), new T.MeshBasicMaterial({ map: verlauf(16, 256, [[0, mix(f, "#050818", .66)], [.45, mix(f, "#0a1030", .36)], [.8, mix(f, "#fff1d8", .10)], [1, mix(f, "#0a1030", .25)]]) })); bo.rotation.x = -Math.PI / 2; bo.position.set(0, .012, -TI / 2); g.add(bo);
      e.seiten = []; var de = e.deckeM = new T.Mesh(new T.PlaneGeometry(W, TI), new T.MeshBasicMaterial({ map: verlauf(16, 128, [[0, mix(f, "#050818", .55)], [1, mix(f, "#050818", .74)]]) })); de.rotation.x = Math.PI / 2; de.position.set(0, IH - .012, -TI / 2); g.add(de);
      [-1, 1].forEach(function (k) { var sw = new T.Mesh(new T.PlaneGeometry(TI, IH), new T.MeshBasicMaterial({ map: verlauf(128, 64, [[0, mix(f, "#050818", k < 0 ? .5 : .30)], [1, mix(f, "#050818", k < 0 ? .30 : .5)]], 1) })); sw.rotation.y = -k * Math.PI / 2; sw.position.set(k * (W / 2 - .02), IH / 2, -TI / 2); g.add(sw); e.seiten.push(sw); });
      for (var i = 0; i < 4; i++) { var lx = -W / 2 + W * (.125 + .25 * i); bb.box(.9, .07, .5, "#20284a", lx, IH - .05, -2.3); l.box(.8, .03, .4, "#fff3d6", lx, IH - .1, -2.3); }
      Bausatz.innen = true; if (RAUM[e.id]) RAUM[e.id](e, bb, l, s, g); Bausatz.innen = false; toepfe(g); g.add(bb.netz(matt), l.netz(leucht), s.netz());
      var kegel = new T.PlaneGeometry(W, IH), kc = leinwand(256, 64), kg = kc.getContext("2d"); for (i = 0; i < 4; i++) { var q = kg.createRadialGradient(256 * (.125 + .25 * i), 0, 1, 256 * (.125 + .25 * i), 0, 62); q.addColorStop(0, "rgba(255,244,214,.34)"); q.addColorStop(1, "rgba(255,244,214,0)"); kg.fillStyle = q; kg.fillRect(0, 0, 256, 64); }
      var li = new T.Mesh(kegel, new T.MeshBasicMaterial({ map: textur(kc), transparent: true, depthWrite: false, blending: T.AdditiveBlending })); li.position.set(0, IH / 2, -2.0); g.add(li);
      e.schleier = new T.Mesh(new T.PlaneGeometry(W, IH), new T.MeshBasicMaterial({ color: U_(0x050818, 0xdce6f6), transparent: true, opacity: 0, depthWrite: false })); e.schleier.position.set(0, IH / 2, -.02); g.add(e.schleier);
      e.glanz = new T.Mesh(new T.PlaneGeometry(W, IH), new T.MeshBasicMaterial({ color: f, transparent: true, opacity: 0, depthWrite: false, blending: T.AdditiveBlending })); e.glanz.position.set(0, IH / 2, -.01); g.add(e.glanz);
      var led = new T.Mesh(new T.BoxGeometry(W + .1, .07, .04), new T.MeshBasicMaterial({ color: mix(f, "#ffffff", .15) })); led.position.set(0, -SL / 2, .17); g.add(led); e.led = led;
      b.box(W + 1.0 + SCH, SL, TI + .3, bet, (SCH + .5) / 2 - .0, e.y - SL / 2, -TI / 2);
    });
    // Aussenwaende, Schacht, Decke
    var yU = etagen[0].y - SL, hG = oben - yU; b.box(.42, hG, TI + .3, bet, x0 - .21, yU + hG / 2, -TI / 2).box(.25, hG, TI + .3, betD, xR + .125, yU + hG / 2, -TI / 2).box(.42, hG, TI + .3, bet, wand + .16, yU + hG / 2, -TI / 2).box(SCH + .6, hG, .2, T_("#0f1636", "#8d9cc4"), sx, yU + hG / 2, -TI + .1).box(W + SCH + 1.5, SL, TI + .3, bet, (SCH + .5) / 2, oben - SL / 2, -TI / 2);
    b.box(.07, hG, .07, "#4a5688", sx - .98, yU + hG / 2, -TI + .4).box(.07, hG, .07, "#4a5688", sx + .98, yU + hG / 2, -TI + .4);
    var tuer = new Bausatz(); etagen.forEach(function (e) { tuer.box(.05, 1.9, 1.3, mix(e.farbe, "#ffffff", .25), xR + .26, e.y + .95, -2.5); }); sc.add(tuer.netz(leucht));
    var nc = leinwand(128 * etagen.length, 128), ng = nc.getContext("2d"); ng.textAlign = "center"; etagen.forEach(function (e, i) { ng.font = "800 116px " + FONT; ng.fillStyle = mix(e.farbe, "#ffffff", T_(.25, .72)); ng.fillText(e.nr, i * 128 + 64, 106); }); var nt = textur(nc); etagen.forEach(function (e, i) { var p = new T.PlaneGeometry(1.25, 1.25), uv = p.attributes.uv; for (var k = 0; k < uv.count; k++) uv.setX(k, (i + uv.getX(k)) / etagen.length); var m = new T.Mesh(p, new T.MeshBasicMaterial({ map: nt, transparent: true, opacity: .92 })); m.position.set(sx - .1, e.y + 1.75, -TI + .27); sc.add(m); });
    lift = new T.Group(); var lb = new Bausatz(), ll = new Bausatz(); lb.box(SCH - .45, .1, 2.6, "#cfd8f5", 0, .05, 0).box(SCH - .45, .1, 2.6, "#cfd8f5", 0, 2.75, 0).box(SCH - .45, 2.6, .08, "#7c89bb", 0, 1.4, -1.25).box(.08, 2.6, 2.6, "#98a5d6", -(SCH - .45) / 2, 1.4, 0).box(.08, 2.6, 2.6, "#98a5d6", (SCH - .45) / 2, 1.4, 0); ll.box(1.2, .04, 1.4, "#fff6dc", 0, 2.68, 0).box(SCH - .7, 2.3, .02, "#e9c98a", 0, 1.35, -1.19);
    lift.add(lb.netz(matt), ll.netz(leucht)); seil = new T.Mesh(new T.BoxGeometry(.05, 1, .05), new T.MeshBasicMaterial({ color: 0x5a669a })); sc.add(seil); lift.position.set(sx, etagen[1].y, -2.7); lift.ziel = etagen[1].y; lift.warte = 4; sc.add(lift); liftE = { id: "lift", y: lift.position.y, farbe: "#dfe6ff", plaetze: [], bahnen: [-2] };
    // Dach
    var mi = (SCH + .5) / 2, br = W + SCH + 1.5; b.box(br, .5, .3, bet, mi, oben + .25, .0).box(.3, .5, TI, bet, x0 - .27, oben + .25, -TI / 2).box(.3, .5, TI, bet, wand + .22, oben + .25, -TI / 2).box(br, .12, .42, "#eef4ff", mi, oben + .55, .0).box(SCH + .4, 1.7, 2.6, betD, sx, oben + .85, -3.4).box(SCH + .6, .14, 2.8, "#eef4ff", sx, oben + 1.76, -3.4);
    b.box(.12, 3.0, .12, "#5a669a", -5.2, oben + 1.5, -3.2).box(.12, 3.0, .12, "#5a669a", 3.6, oben + 1.5, -3.2).box(9.2, .1, .1, "#5a669a", -.8, oben + .9, -3.2).box(9.2, .1, .1, "#5a669a", -.8, oben + 2.9, -3.2).zyl(.05, .1, 2.4, "#7683b5", sx + .9, oben + 3.0, -3.6).zyl(.02, .04, .9, "#7683b5", sx + .9, oben + 4.6, -3.6); for (var i = 0; i < 4; i++) b.box(1.1 - i * .2, .05, .05, "#7683b5", sx + .9, oben + 2.8 + i * .45, -3.6);
    b.zyl(.1, .16, 1.0, "#8b98c8", -7.0, oben + .5, -2.2);
    schuessel = new T.Group(); var sb = new Bausatz(), sk = new T.SphereGeometry(.95, 26, 10, 0, 7, 0, .95); sk.rotateX(Math.PI); sk.translate(0, .95, 0); sb.add(sk, "#dfe7ff", 0, 0, 0).zyl(.03, .03, .95, "#8b98c8", 0, .5, 0).kugel(.09, "#ffcf5c", 0, 1.0, 0); var sm = sb.netz(new T.MeshLambertMaterial({ vertexColors: true, side: T.DoubleSide })); sm.rotation.x = .75; schuessel.add(sm); schuessel.position.set(-7.0, oben + 1.05, -2.2); sc.add(schuessel);
    dachE = { id: "dach", y: oben, farbe: "#ffffff", plaetze: [], bahnen: [-1.1], kopfhoerer: true }; blase = new T.Mesh(new T.PlaneGeometry(3.5, 1.4), new T.MeshBasicMaterial({ map: textur(maleBlase()), transparent: true, depthWrite: false })); blase.position.set(7.6, oben + 2.5, -.55); blase.visible = false; sc.add(blase);
    lampe = new T.Mesh(new T.SphereGeometry(.12, 12, 8), new T.MeshBasicMaterial({ color: 0xff4a4a })); lampe.position.set(sx + .9, oben + 5.1, -3.6); sc.add(lampe);
    logo = new T.Mesh(new T.PlaneGeometry(10.8, 2.4), new T.MeshBasicMaterial({ map: textur(maleLogo()), transparent: true, depthWrite: false })); logo.position.set(-.8, oben + 1.98, -3.05); sc.add(logo);
    // Boden und Umgebung
    var gy = 0, erd = new Bausatz(), kante = WINTER ? T_("#c9d6ff", "#ffffff") : T_("#3f7a5e", "#8cc069"); erd.box(70, 60, 30, T_("#141a35", "#cdd9ec"), x0 - .42 - 35, gy - 30, -13).box(70, 60, 30, T_("#141a35", "#cdd9ec"), wand + .37 + 35, gy - 30, -13).box(30, 60, 6, T_("#141a35", "#cdd9ec"), 0, yU - 30, -TI / 2).box(70, .2, .3, kante, x0 - .42 - 35, gy + .0, 2.05).box(70, .2, .3, kante, wand + .37 + 35, gy + .0, 2.05);
    var ft = verlauf(8, 256, !WINTER ? T_([[0, "#1c3f45"], [.35, "#28594f"], [.75, "#35705a"], [1, "#3f7a5e"]], [[0, "#c5deb0"], [.35, "#b0d392"], [.75, "#9aca79"], [1, "#8cc069"]]) : T_([[0, "#232d66"], [.35, "#4a5aa3"], [.75, "#8fa1e0"], [1, "#b9c8ff"]], [[0, "#dbe7f7"], [.35, "#e9f1fb"], [.75, "#f7faff"], [1, "#ffffff"]])); [-1, 1].forEach(function (k) { var fm = new T.Mesh(new T.PlaneGeometry(70, 20), new T.MeshBasicMaterial({ map: ft })); fm.rotation.x = -Math.PI / 2; fm.position.set(k < 0 ? x0 - .42 - 35 : wand + .37 + 35, .06, -7.9); sc.add(fm); });
    for (i = 0; i < 26; i++) erd.box(.3 + rnd(i) * .7, .2 + rnd(i + 40) * .3, .1, i % 2 ? T_("#1d2549", "#bccadf") : T_("#0f1430", "#aebdd6"), (i % 2 ? -1 : 1) * (10.5 + rnd(i + 80) * 14) + 1.2, -.7 - rnd(i + 120) * 3.2, 2.02, 0, .04);
    [[-14.9, 2.3], [-17.6, 1.7], [15.2, 1.9], [18.4, 2.4], [21.6, 1.6], [-20.5, 2.3]].forEach(function (q, n) { var k = q[1], z = -1.5 - n % 3 * 1.7; erd.zyl(.12 * k, .14 * k, .5 * k, "#4a3428", q[0], .3 * k, z); for (var j = 0; j < 3; j++) { erd.add(new T.ConeGeometry((.78 - j * .19) * k, .85 * k, 10), WINTER ? "#1f5b52" : "#2c7a54", q[0], (.8 + j * .5) * k, z); if (WINTER) erd.add(new T.ConeGeometry((.56 - j * .15) * k, .5 * k, 10), "#eef4ff", q[0], (1.0 + j * .5) * k, z + .01); } });
    if (window.Feste) { var fe = Feste.passend(), dg = Feste.baue(fe.gross); dg.scale.setScalar(fe.gross === "baum" ? .92 : 1.05); dg.position.set(fe.gross === "blumen" ? -12.6 : -11.9, .12, .9); dg.rotation.y = .12; sc.add(dg); if (fe.kette) { var ke = Feste.kette(fe.kette, x0 - .3, wand + .3, oben + .44, .24, .3); sc.add(ke); } }
    [[-9.6, 0], [13.4, 0]].forEach(function (q) { erd.zyl(.05, .07, 2.6, "#3a4678", q[0], 1.4, .6).box(.34, .08, .34, "#3a4678", q[0], 2.72, .6); var k = new T.Mesh(new T.SphereGeometry(.17, 14, 10), new T.MeshBasicMaterial({ color: 0xffe2a0 })); k.position.set(q[0], 2.56, .6); sc.add(k); var h = schein("#ffdf9a", 3.4); h.position.set(q[0], 2.5, .7); sc.add(h); });
    sc.add(b.netz(matt), erd.netz(matt)); [[-19, 110, 27.5, 3, 1, T_("#1b2558", "#a9bce0")], [-30, 150, 37.5, 5, .6, T_("#172050", "#bccbe9")], [-42, 190, 47.5, 8, .35, T_("#141b45", "#cfdbf2")]].forEach(function (q) { var m = new T.Mesh(new T.PlaneGeometry(q[1], q[2]), new T.MeshBasicMaterial({ map: textur(stadt(q[3], q[4], q[5])), transparent: true, depthWrite: false })); m.position.set(0, q[2] / 2 - .6 - q[0] * -.02, q[0]); m.renderOrder = -2 + q[0] / 100; sc.add(m); });
    var hs = schein("#25c9d3", 17); hs.position.set(-.8, oben + 1.9, -3.5); hs.material.opacity = .28 * LAMPEN; sc.add(hs);
    var n = 420, p = new Float32Array(n * 3); for (i = 0; i < n; i++) { p[i * 3] = (rnd(i) - .5) * 90; p[i * 3 + 1] = rnd(i + 999) * 46 - 3; p[i * 3 + 2] = 1.2 + rnd(i + 555) * 14; } var sg = new T.BufferGeometry(); sg.setAttribute("position", new T.BufferAttribute(p, 3)); var fl = leinwand(32, 32), fc = fl.getContext("2d"), fr = fc.createRadialGradient(16, 16, 1, 16, 16, 15); fr.addColorStop(0, "#fff"); fr.addColorStop(1, "rgba(255,255,255,0)"); fc.fillStyle = fr; fc.fillRect(0, 0, 32, 32);
    schnee = new T.Points(sg, new T.PointsMaterial({ size: .2, map: textur(fl), transparent: true, opacity: .75, depthWrite: false })); schnee.visible = false; sc.add(schnee); sc.oben = oben; sc.wand = wand; sc.links = x0 - .42;
  }
  var lampe, logo, seil, schuessel, liftE, dachE, blase, mitKi = false, bulle = null;
  // ------------------------------------------------------------------ Der Bulle auf dem Dach: gruen, wenn die Bots zusammen im Plus sind, rot im Minus. Der Film beim Oeffnen (film.js) nimmt denselben
  var BULLE = { plus: { br: "#1fd873", dk: "#0c9a4c", he: "#7dffb4", hell: "#c9ffe0", horn: "#f4fff0", licht: "#2bff8a" }, minus: { br: "#ff4a50", dk: "#b8142a", he: "#ff9a8a", hell: "#ffd2c4", horn: "#fff4e6", licht: "#ff4d55" } };
  function bulleArt() { return window.NBHimmel && NBHimmel.bulleArt ? NBHimmel.bulleArt() : ""; }          // was er gerade traegt
  function zubehoer(g, art, plus, a, kx, ky) {
    var b = new Bausatz(), PI = Math.PI, i; function ei(f, r, sx, sy, sz, x, y, z, rz) { var q = new T.SphereGeometry(r, a, Math.round(a * .7)); q.scale(sx, sy, sz); b.add(q, f, x, y, z, 0, 0, rz || 0); }
    if (art === "nikolaus") { var ro = plus ? "#e3202f" : "#18a058"; for (i = 0; i < 9; i++) ei(ro, .3 * (1 - i * .095), 1, .8, .92, kx - .07 - i * i * .0085, ky + .3 + i * .062, 0); var kr = new T.TorusGeometry(.27, .072, 10, 28); kr.rotateX(PI / 2); kr.rotateZ(.1); b.add(kr, "#ffffff", kx - .05, ky + .27, 0); ei("#ffffff", .12, 1, 1, 1, kx - .64, ky + .74, 0); }
    else if (art === "muetze") { var m1_ = plus ? "#2458d8" : "#1fa8a0"; ei(m1_, .32, 1, .98, .94, kx - .06, ky + .22, 0); ei("#ffffff", .325, 1, .3, .95, kx - .06, ky + .36, 0); var k2 = new T.TorusGeometry(.29, .07, 10, 28); k2.rotateX(PI / 2); k2.rotateZ(.1); b.add(k2, "#ffffff", kx - .05, ky + .22, 0); ei("#ffcf3a", .13, 1, 1, 1, kx - .1, ky + .6, 0); }
    else if (art === "brille") { [-1, 1].forEach(function (s) { b.add(new T.CylinderGeometry(.165, .165, .05, 26), "#ffd23e", kx + .29, ky + .1, s * .215, 0, -s * .72, PI / 2).add(new T.CylinderGeometry(.14, .14, .07, 26), "#11152a", kx + .295, ky + .1, s * .22, 0, -s * .72, PI / 2).box(.44, .035, .03, "#ffd23e", kx + .02, ky + .14, s * .345); }); b.box(.05, .035, .16, "#ffd23e", kx + .37, ky + .13, 0); }
    else if (art === "hut") { b.zyl(.2, .27, .3, "#2f7a48", kx - .06, ky + .46, 0, 0, .08, 26).zyl(.47, .47, .045, "#2f7a48", kx - .05, ky + .32, 0, 0, .08, 30).zyl(.262, .272, .07, "#e9c15a", kx - .055, ky + .365, 0, 0, .08, 26); b.add(new T.ConeGeometry(.05, .46, 8), "#ffffff", kx - .16, ky + .7, .2, .1, 0, .4); }
    else if (art === "blume") { for (i = 0; i < 6; i++) ei(plus ? "#ff7fc0" : "#ffffff", .11, 1, 1, .55, kx - .1 + Math.cos(i * PI / 3) * .15, ky + .3 + Math.sin(i * PI / 3) * .15, .5); ei("#ffd23e", .1, 1, 1, .8, kx - .1, ky + .3, .56); }
    else { var s1 = plus ? "#ffb52e" : "#2f7be0"; var t1 = new T.TorusGeometry(.45, .115, 12, 34); t1.rotateY(PI / 2); t1.rotateZ(.38); b.add(t1, s1, .85, 1.24, 0).add(new T.BoxGeometry(.2, .62, .09), s1, .97, .84, .44, -.12, .25, .06).add(new T.BoxGeometry(.205, .08, .095), "#ffffff", .985, .66, .465, -.12, .25, .06); }
    g.add(b.netz(new T.MeshLambertMaterial({ vertexColors: true, emissive: 0xffffff, emissiveIntensity: T_(.14, .05) })));
  }
  function baueBulle(plus, fein, art) {
    var F = BULLE[plus ? "plus" : "minus"], b = new Bausatz(), g = new T.Group(), PI = Math.PI, a = fein ? 34 : 18, kx = 1.06, ky = 1.36, war = Bausatz.innen; Bausatz.innen = false;
    function ei(f, r, sx, sy, sz, x, y, z, rz) { var q = new T.SphereGeometry(r, a, Math.round(a * .7)); q.scale(sx, sy, sz); b.add(q, f, x, y, z, 0, 0, rz || 0); }
    ei(F.br, .56, 1.75, .92, .86, -.05, 1.02, 0); ei(F.br, .55, 1, 1.08, .94, .52, 1.12, 0); ei(F.dk, .4, 1.15, .86, .84, .5, 1.42, 0); ei(F.br, .5, 1, 1, .94, -.62, 1.04, 0); ei(F.he, .42, 1.7, .5, .8, 0, .72, 0); ei(F.br, .36, 1.05, 1, .86, kx, ky, 0); ei(F.dk, .25, 1, .7, .9, kx - .06, ky + .28, 0); ei(F.hell, .235, 1.05, .86, 1.08, kx + .3, ky - .17, 0); ei(F.br, .3, 1.2, .95, .8, kx - .28, ky - .1, 0, -.5);
    [-1, 1].forEach(function (s) {
      b.kugel(.034, F.dk, kx + .5, ky - .11, s * .1).kugel(.082, "#ffffff", kx + .235, ky + .1, s * .19).kugel(.045, "#11152a", kx + .3, ky + .1, s * .215).box(.2, .045, .1, F.dk, kx + .245, ky + .2, s * .2, 0, .015); ei(F.br, .13, .7, .5, 1.5, kx - .12, ky + .12, s * .42);
      var H_ = [[0, .22, .2, .1], [0, .28, .33, .09], [.03, .36, .43, .078], [.07, .47, .49, .064], [.12, .59, .5, .046], [.17, .7, .47, .022]], n = fein ? 26 : 12; for (var j = 0; j <= n; j++) { var p = j / n * (H_.length - 1), i = Math.min(H_.length - 2, Math.floor(p)), q = H_[i].map(function (v, k) { return v + (H_[i + 1][k] - v) * (p - i); }); b.kugel(q[3] * 1.12, F.horn, kx + q[0] - .02, ky + q[1] * 1.08, s * q[2] * 1.08); }
    });
    b.add(new T.CapsuleGeometry(.036, .5, 4, 8), F.br, -1.17, .96, 0, 0, 0, -.22); ei(F.dk, .09, .8, 1.5, .8, -1.24, .6, 0); var ri = new T.TorusGeometry(.085, .024, 8, 22); ri.rotateY(PI / 2); b.add(ri, "#ffd23e", kx + .53, ky - .24, 0);
    [[.52, 1, .05], [.52, -1, -.12], [-.68, 1, -.05], [-.68, -1, .1]].forEach(function (q) { b.add(new T.CapsuleGeometry(.155, .3, 5, 12), F.br, q[0], .62, q[1] * .27).add(new T.CapsuleGeometry(.1, .26, 5, 12), F.dk, q[0] + q[2] * .3, .3, q[1] * .27).zyl(.115, .135, .15, F.dk, q[0] + q[2] * .3, .08, q[1] * .27, 0, 0, 16); });
    Bausatz.innen = war; var m = new T.MeshLambertMaterial({ vertexColors: true, emissive: new T.Color(F.br), emissiveIntensity: T_(.42, .16) }); g.add(b.netz(m)); if (art) { var war2 = Bausatz.innen; Bausatz.innen = false; zubehoer(g, art, plus, a, kx, ky); Bausatz.innen = war2; }
    var c = leinwand(128, 128), k = c.getContext("2d"), v = k.createRadialGradient(64, 64, 2, 64, 64, 63); v.addColorStop(0, rgba(F.licht, .62)); v.addColorStop(.35, rgba(F.licht, .26)); v.addColorStop(1, rgba(F.licht, 0)); k.fillStyle = v; k.fillRect(0, 0, 128, 128); var sch = new T.Mesh(new T.PlaneGeometry(6.4, 5.2), new T.MeshBasicMaterial({ map: textur(c), transparent: true, depthWrite: false, blending: HELLE > .5 ? T.NormalBlending : T.AdditiveBlending })); sch.position.set(.1, 1.15, -.6); g.add(sch); g.glanz = sch; g.licht = F.licht; g.plus = !!plus;
    var dc = leinwand(64, 64), dg = dc.getContext("2d"), dv = dg.createRadialGradient(32, 32, 1, 32, 32, 31); dv.addColorStop(0, "rgba(255,255,255,.95)"); dv.addColorStop(1, "rgba(255,255,255,0)"); dg.fillStyle = dv; dg.fillRect(0, 0, 64, 64); var dampf = [-1, 1].map(function (s) { var q = new T.Mesh(new T.PlaneGeometry(.7, .7), new T.MeshBasicMaterial({ map: textur(dc), transparent: true, depthWrite: false })); q.visible = false; q.s = s; g.add(q); return q; });
    g.spring = function () { if (!g.los) g.los = 1; };                                      // zwei Spruenge und ein Schnauben
    g.takt = function (t) { var p = .5 + .5 * Math.sin(t * 2.1); if (g.los) { if (g.los === 1) { g.los = 2; g.t0 = t; g.y0 = g.position.y; } var u = (t - g.t0) / 1.5; if (u >= 1) { g.los = 0; g.position.y = g.y0; g.rotation.z = 0; dampf.forEach(function (q) { q.visible = false; }); } else { g.position.y = g.y0 + Math.abs(Math.sin(u * Math.PI * 2)) * (1 - u * .45) * .95 * g.scale.y; g.rotation.z = Math.sin(u * Math.PI * 4) * .13; dampf.forEach(function (q) { var v = Math.max(0, Math.min(1, u * 1.5 - .12)); q.visible = v > 0 && v < 1; q.position.set(kx + .62 + v * 1.25, ky - .14 + v * .22 + q.s * v * .16, .3 + q.s * .12); q.scale.setScalar(.35 + v * 1.7); q.material.opacity = Math.sin(v * Math.PI) * .9; }); } } sch.material.opacity = T_(.62, .72) + p * .3; m.emissiveIntensity = T_(.36, .12) + p * T_(.2, .12); }; g.takt(0); return g;
  }
  function setzeBulle(v) { var an = v !== null && v !== undefined && isFinite(v), plus = v >= -.004; if (bulle && (!an || bulle.plus !== plus)) { bulle.traverse(function (m) { if (m.geometry) m.geometry.dispose(); if (m.material) { if (m.material.map) m.material.map.dispose(); m.material.dispose(); } }); sc.remove(bulle); bulle = null; } if (an && !bulle) { bulle = baueBulle(plus, false, bulleArt()); bulle.scale.setScalar(1.16); bulle.position.set(-1, sc.oben + 2.95, -3.2); sc.add(bulle); } }
  function schein(f, r) { var c = leinwand(128, 128), g = c.getContext("2d"), q = g.createRadialGradient(64, 64, 2, 64, 64, 63); q.addColorStop(0, rgba(f, .55)); q.addColorStop(.4, rgba(f, .16)); q.addColorStop(1, rgba(f, 0)); g.fillStyle = q; g.fillRect(0, 0, 128, 128); var m = new T.Mesh(new T.PlaneGeometry(r, r), new T.MeshBasicMaterial({ map: textur(c), transparent: true, depthWrite: false, blending: T.AdditiveBlending })); m.visible = LAMPEN > .05; m.material.opacity = LAMPEN; return m; }
  function stadt(seed, licht, f) {
    var kl = Math.max(screen.width, screen.height) < 1000 ? .5 : 1, c = leinwand(4096 * kl, 1024 * kl), g = c.getContext("2d"), x = -20, i = 0, l = g.createLinearGradient(0, 0, 0, 1024); l.addColorStop(0, f); l.addColorStop(1, mix(f, T_("#3a4690", "#e6eefb"), .35)); g.scale(kl, kl);
    while (x < 4120) {
      i++; var w = 70 + rnd(seed * 91 + i) * 150, m = Math.abs(x + w / 2 - 2048) / 2048, h = 180 + rnd(seed * 57 + i) * (330 + m * 380), y = 1024 - h, a, b, st = rnd(i * 13 + seed); g.fillStyle = l; g.fillRect(x, y, w, h); g.fillStyle = T_("rgba(6,10,30,", "rgba(255,255,255,") + rnd(i + seed) * .35 + ")"; g.fillRect(x, y, w, h); g.fillStyle = l;
      if (st > .74) { g.fillRect(x + w * .3, y - 34, w * .4, 36); g.fillRect(x + w / 2 - 2, y - 96, 5, 64); } else if (st > .5) g.fillRect(x + w * .12, y - 16, w * .5, 18); else if (st < .16) { g.beginPath(); g.moveTo(x, y + 1); g.lineTo(x + w / 2, y - 54); g.lineTo(x + w, y + 1); g.fill(); }
      var sx_ = rnd(i * 5 + seed) > .5 ? 15 : 19, sy_ = rnd(i * 7 + seed) > .5 ? 21 : 27, dichte = .70 + rnd(i * 17 + seed) * .24;
      for (a = 9; a < w - 12; a += sx_) for (b = 14; b < h - 10; b += sy_) { var r = rnd(i * 77 + a * 3.1 + b * 7.7 + seed); if (r > dichte) { g.fillStyle = r > .975 ? "rgba(160,225,255," + .8 * licht + ")" : "rgba(255,212,138," + (.22 + rnd(a + b * 3 + i) * .6) * licht * (TAG && LAMPEN < .3 ? 1 : .25 + LICHT.lampen * .75) + ")"; g.fillRect(x + a, y + b, 7, 10); } } x += w + (rnd(i + 5) > .72 ? 22 : 2);
    } return c;
  }
  function maleBlase() {
    var c = leinwand(700, 280), g = c.getContext("2d"); g.fillStyle = "#ffffff"; rr(g, 12, 12, 676, 200, 62); g.fill(); g.beginPath(); g.moveTo(96, 200); g.lineTo(92, 268); g.lineTo(178, 204); g.closePath(); g.fill();
    g.fillStyle = "#0a1028"; g.font = "800 136px " + FONT; g.textAlign = "center"; g.textBaseline = "alphabetic"; g.fillText("Frag mich", 350, 160); return c;
  }
  function maleLogo() {
    var c = leinwand(1440, 320), g = c.getContext("2d"), F = '600 190px "Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif', x = 40, y = 226; g.font = F; g.textBaseline = "alphabetic"; var a = g.measureText("Necr").width, b = g.measureText("Bull").width, r = 52, ges = a + b + r * 2 + 44; x = (1440 - ges) / 2;
    var dunkel = !TAG && HELLE < .62, glut = LAMPEN > .3 && dunkel; (glut ? [[34, .5], [12, .9]] : [[0, 0]]).forEach(function (q) { g.shadowColor = "rgba(142,234,240," + q[1] + ")"; g.shadowBlur = q[0]; g.fillStyle = dunkel ? "#ffffff" : "#17204a"; g.fillText("Necr", x, y); g.fillText("Bull", x + a + r * 2 + 44, y); g.strokeStyle = dunkel ? "#25c9d3" : "#0f97a3"; g.shadowColor = "rgba(37,201,211," + q[1] + ")"; g.lineWidth = 20; var cx = x + a + r + 16, cy = y - 54; g.beginPath(); g.arc(cx, cy, r - 8, 0, 7); g.stroke(); g.lineWidth = 9; g.lineCap = "round"; g.beginPath(); g.moveTo(cx, cy - r - 34); g.lineTo(cx, cy - r + 2); g.moveTo(cx, cy + r - 2); g.lineTo(cx, cy + r + 34); g.stroke(); }); return c;
  }

  // ------------------------------------------------------------------ Kamera
  var FOV = 15, TAN = Math.tan(FOV / 2 * Math.PI / 180);
  var NAH = null;          // im eigenen Buero faehrt die Kamera an eine Stelle heran: [links, rechts]
  function kasten(id) { if (id && byId[id]) { var e = byId[id]; if (NAH && id === "buero") return { x0: NAH[0], x1: NAH[1], y0: e.y - .4, y1: e.y + FH + .02 }; return { x0: -W / 2 - .5, x1: W / 2 + SCH + .9, y0: e.y - .55, y1: e.y + FH + .1 }; } if (id === "logo") return { x0: -6.2, x1: 4.6, y0: sc.oben - .4, y1: sc.oben + 3.6 }; return { x0: sc.links - .6, x1: sc.wand + .9, y0: etagen[0].y - 1.0, y1: sc.oben + (bulle ? 6.1 : 3.6) }; }
  function einstellung(id, r) { var k = kasten(id), vh = cv.clientHeight, vw = cv.clientWidth, ppu = Math.min(r.w / (k.x1 - k.x0), r.h / (k.y1 - k.y0)); var my = r.y + r.h / 2, cy = (k.y0 + k.y1) / 2; if (id && byId[id]) { var fuss = my + (cy - etagen[0].y + .75) * ppu, grenze = r.u || r.y + r.h; if (fuss < grenze) my += Math.min(grenze - fuss, r.y + r.h - (k.y1 - k.y0) * ppu / 2 - my + (r.u ? r.u - r.y - r.h : 0)); } return { cx: (k.x0 + k.x1) / 2, cy: cy, d: vh / (2 * TAN * ppu), ox: r.x + r.w / 2 - vw / 2, oy: my - vh / 2 }; }
  function kameraSetzen(s) {
    var vw = cv.clientWidth, vh = cv.clientHeight, px = maus.sx * s.d * .035, py = maus.sy * s.d * .018; cam.aspect = vw / vh; cam.position.set(s.cx + px, s.cy + py, s.d); cam.lookAt(s.cx, s.cy, 0); cam.setViewOffset(vw, vh, -s.ox, -s.oy, vw, vh); cam.updateProjectionMatrix(); cam.updateMatrixWorld();
  }
  function ease(t) { return t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; }

  // ------------------------------------------------------------------ Schleife
  function bild(ts) {
    if (!laeuft) return; requestAnimationFrame(bild); if (document.hidden || pausiert && fahrt >= 1 && !dirty) { letzt = ts; return; }
    var dt = Math.min(.05, (ts - letzt) / 1000 || .016), roh = ts - letzt; if (roh < 15 && !dirty) return; letzt = ts; zeichne(dt);
    if (roh > 34) langsam++; else langsam = Math.max(0, langsam - .5); if (langsam > 45 && dpr > 1) { dpr = Math.max(1, dpr - .5); ren.setPixelRatio(dpr); langsam = 0; dirty = true; }
  }
  function zeichne(dt) {
    uhr += ruhig ? 0 : dt; if (fahrt < 1 && ziel) { fahrt = Math.min(1, fahrt + dt * 1000 / fahrtDauer); var k = ease(fahrt); jetzt = {}; ["cx", "cy", "ox", "oy"].forEach(function (q) { jetzt[q] = von[q] + (ziel[q] - von[q]) * k; }); jetzt.d = Math.exp(Math.log(von.d) + (Math.log(ziel.d) - Math.log(von.d)) * k); } else if (ziel) jetzt = ziel;
    maus.sx += (maus.x - maus.sx) * Math.min(1, dt * 4); maus.sy += (maus.y - maus.sy) * Math.min(1, dt * 4); kameraSetzen(jetzt);
    etagen.forEach(function (e) { var z = aktiv && aktiv !== e.id ? .62 : hover && hover !== e.id && !aktiv ? .22 : 0; e.schleier.material.opacity += (z - e.schleier.material.opacity) * Math.min(1, dt * 8 + (ruhig ? 1 : 0)); var gl = hover === e.id && !aktiv ? .10 : 0; e.glanz.material.opacity += (gl - e.glanz.material.opacity) * Math.min(1, dt * 10); });
    // Aufzug
    var sl = sc.oben - lift.position.y - 3.0; seil.scale.y = Math.max(.01, sl); seil.position.set(lift.position.x + .62, lift.position.y + 2.8 + sl / 2, -3.1);
    if (!ruhig) { var dy = lift.ziel - lift.position.y; if (Math.abs(dy) > .01) lift.position.y += Math.sign(dy) * Math.min(Math.abs(dy), dt * (aktiv ? 14 : 3.4)); else if (!aktiv) { lift.warte -= dt; if (lift.warte <= 0) { lift.ziel = etagen[Math.floor(Math.random() * etagen.length)].y; lift.warte = 3 + Math.random() * 5; } } }
    liftE.y = lift.position.y; fig.tick(ruhig ? 0 : dt); if (!ruhig) etagen.forEach(function (e) { if (e.takt && (!aktiv || aktiv === e.id || fahrt < 1)) e.takt(dt, uhr); });          // Stockwerke mit eigenem Leben (buero.js)
    var e = byId.welt; if (e && e.globus) e.globus.rotation.y = uhr * .35; e = byId.news; if (e && e.tickT) e.tickT.offset.x = uhr * .011; e = byId.risiko; if (e && e.zeiger) e.zeiger.forEach(function (z, i) { var v = Math.max(.03, Math.min(.97, (e.zeigerZiel || .2) * [1, .8, 1.15, .6][i] + Math.sin(uhr * 1.3 + i) * .015)); z.rotation.z = Math.PI * (.7 - v * 1.4); });
    e = byId.termine; if (e && e.uhren && (!e.uhrT || Date.now() - e.uhrT > 5000)) { e.uhrT = Date.now(); e.uhren.forEach(function (u, i) { try { var p = new Intl.DateTimeFormat("en-GB", { timeZone: e.uhrZ[i], hour: "2-digit", minute: "2-digit" }).format(new Date()).split(":"), h = +p[0], m = +p[1]; u[0].rotation.z = -(h % 12 + m / 60) * Math.PI / 6; u[1].rotation.z = -m * Math.PI / 30; } catch (x) { } }); }
    if (window.Feste && !ruhig) Feste.takt(uhr); if (lampe) lampe.visible = Math.sin(uhr * 3) > -.2; if (bulle) bulle.takt(uhr); if (schuessel) schuessel.rotation.y = Math.sin(uhr * .25) * .7; if (schnee.visible) { var a = schnee.geometry.attributes.position, i; for (i = 0; i < a.count; i++) { var y = a.getY(i) - dt * (1.1 + i % 5 * .22); if (y < -4) y = 43; a.setY(i, y); a.setX(i, a.getX(i) + Math.sin(uhr * .8 + i) * dt * .25); } a.needsUpdate = true; }
    if (opt.takt) opt.takt(ruhig ? 0 : dt, uhr); ren.render(sc, cam); dirty = false; if (opt.nachBild) opt.nachBild();
  }

  // ------------------------------------------------------------------ Treffer
  var ray = new T.Raycaster(), nd = new T.Vector2();
  function treffer(px, py) {
    var r = cv.getBoundingClientRect(); nd.set((px - r.left) / r.width * 2 - 1, -(py - r.top) / r.height * 2 + 1); ray.setFromCamera(nd, cam); var o = ray.ray.origin, d = ray.ray.direction, t = -o.z / d.z, x = o.x + d.x * t, y = o.y + d.y * t; if (bulle && !aktiv && Math.abs(x + 1) < 2.1 && y > sc.oben + 2.75 && y < sc.oben + 6) return "bulle"; if (x < sc.links || x > sc.wand + .4) return null; for (var i = 0; i < etagen.length; i++) if (y >= etagen[i].y - SL / 2 && y < etagen[i].y + FH - SL / 2) return etagen[i].id; return y > sc.oben - .2 && y < sc.oben + 3.4 ? "dach" : null;
  }
  function agentBei(px, py, id) {
    var r = cv.getBoundingClientRect(), b = null, bd = 1e9; fig.a.forEach(function (a) { if (!a.bot || a.e.id !== id) return; v1.set(a.x, a.e.y + (a.fest ? a.fest.y || 0 : 0) + 1.1, a.z).project(cam); var x = (v1.x + 1) / 2 * r.width + r.left, y = (1 - v1.y) / 2 * r.height + r.top, d = Math.hypot(x - px, (y - py) * .7); if (d < bd) { bd = d; b = a.bot; } }); return bd < (jetzt && jetzt.d ? cv.clientHeight / (2 * TAN * jetzt.d) * .62 : 20) ? b : null;
  }

  // Bausteine fuer die Raumstation der Aktien-Seite (station.js), damit es sie nur einmal gibt
  var teile = { FONT: FONT, hex: hex, mix: mix, edel: edel, rgba: rgba, leinwand: leinwand, textur: textur, rnd: rnd, rr: rr, Bausatz: Bausatz, Schirme: Schirme, schirmAtlas: schirmAtlas, verlauf: verlauf, tisch: tisch, monitor: monitor, pflanze: pflanze, topf: topf, toepfe: toepfe, winter: WINTER, uhrBauen: uhrBauen, globusTextur: globusTextur, schein: schein, dyn: dynamisch, Figuren: Figuren, bulle: baueBulle, bulleArt: bulleArt, maleLogo: maleLogo, maleBlase: maleBlase, ease: ease, T_: T_, U_: U_, lampen: LAMPEN, licht: LICHT, hell: HELLE, IH: IH, takt: function (u, r) { uhr = u; ruhig = r; } };

  return {
    teile: teile,
    start: function (o) {
      opt = o; cv = o.canvas; ruhig = !!o.ruhig; try { ren = new T.WebGLRenderer({ canvas: cv, antialias: true, alpha: true, powerPreference: "high-performance" }); } catch (e) { return false; }
      dpr = Math.min(window.devicePixelRatio || 1, 2); ren.setPixelRatio(dpr); ren.setClearColor(0, 0); sc = new T.Scene(); cam = new T.PerspectiveCamera(FOV, 1, 1, 400); sc.add(new T.HemisphereLight(0xdfe9ff, 0x3a3560, 1.75)); var k = new T.DirectionalLight(0xfff0d8, 1.9); k.position.set(-6, 14, 16); sc.add(k); var f = new T.DirectionalLight(0x9fb8ff, .7); f.position.set(10, 4, 12); sc.add(f);
      o.etagen.forEach(function (e, i) { var q = { id: e.id, nr: e.nr, name: e.name, wert: e.wert, farbe: e.farbe, y: (i - 1) * FH + (i ? 0 : 0) }; etagen.push(q); byId[e.id] = q; }); baue(); fig = new Figuren(64); sc.add(fig.g); this.daten(o.daten); this.groesse(); return true;
    },
    daten: function (d) {                                                                     // neue Zahlen, Tafeln und Agenten
      if (!d) return; d.werte && etagen.forEach(function (e) { var w = d.werte[e.id]; if (w !== undefined && w !== e.wert || d.neuMalen) { if (w !== undefined) e.wert = w; maleWand(e); } });
      if (d.bulle !== undefined) setzeBulle(d.bulle); if (d.podest) dynamisch.podest(byId.bots, d.podest); if (d.pokale !== undefined) dynamisch.pokale(byId.bots, d.pokale); if (d.chart) dynamisch.chart(byId.chart, d.chart); if (d.ticker) dynamisch.ticker(byId.news, d.ticker); if (d.kalender) dynamisch.kalender(byId.termine, d.kalender); if (d.ampel !== undefined) dynamisch.ampel(byId.welt, d.ampel); if (d.zeiger !== undefined) dynamisch.zeiger(byId.risiko, d.zeiger);
      if (d.bots) {
        var e = byId.trades, L = [], pu = 0, c = new T.Color(), seed = 11, sort = d.bots.slice().sort(function (a, b) { return (a.r === null) - (b.r === null); });
        sort.forEach(function (b, i) {
          var p = pu < 13 && (b.r !== null || pu < 11) ? e.pulte[pu] : null;
          if (p) { m0.makeTranslation(p.x, p.y + .47, p.z + .315); e.pultLed.setMatrixAt(pu, m0); e.pultLed.setColorAt(pu, c.set(b.r === null ? "#16244f" : b.r > 0 ? "#1c9a58" : b.r < 0 ? "#c4363c" : "#46558c")); if (b.r) { m0.makeRotationZ(b.r > 0 ? 0 : Math.PI); m0.setPosition(p.x, p.y + .47, p.z + .325); e.pultPf.setMatrixAt(pu, m0); } else e.pultPf.setMatrixAt(pu, NULLM); pu++; }
          L.push({ key: "b" + b.id, e: e, bot: b.id, seed: i * 3 + 7, x: -7 + i % 9 * 1.75, z: i % 2 ? -.9 : -.55, fest: p ? { x: p.x, y: p.y - .28, z: p.z - .5, ry: 0, art: "tippen" } : null });
        });
        for (; pu < 13; pu++) { var p = e.pulte[pu]; m0.makeTranslation(p.x, p.y + .47, p.z + .315); e.pultLed.setMatrixAt(pu, m0); e.pultLed.setColorAt(pu, c.set("#16244f")); e.pultPf.setMatrixAt(pu, NULLM); } e.pultLed.instanceMatrix.needsUpdate = e.pultPf.instanceMatrix.needsUpdate = true; if (e.pultLed.instanceColor) e.pultLed.instanceColor.needsUpdate = true;
        if (d.ki !== undefined) { mitKi = !!d.ki; blase.visible = mitKi; } if (mitKi) L.push({ key: "ki", e: dachE, seed: 24, x: 5.35, z: -1.1, fest: { x: 5.35, y: .3, z: -1.1, ry: .1, art: "winken" } });
        L.push({ key: "lift", e: liftE, seed: 4, x: lift.position.x, z: -2.3, fest: { x: lift.position.x, y: .1, z: -2.3, ry: 0, art: "stehen" } });
        [["archiv", 2], ["bots", 7], ["risiko", 5], ["chart", 5], ["news", 7], ["termine", 5], ["welt", 6]].forEach(function (q) { var e = byId[q[0]]; if (!e) return; for (var i = 0; i < q[1]; i++) { seed += 5; var p = e.plaetze[i % e.plaetze.length], po = e.id === "bots" && i > 3 ? e.podest[i - 4] : null; L.push({ key: q[0] + i, e: e, seed: seed, x: i < e.plaetze.length ? p.x : (rnd(seed) - .5) * 12, z: i < e.plaetze.length ? p.z : e.bahnen[0], fest: po ? { x: po[0], y: po[1], z: po[2], ry: 0, art: i === 4 ? "reden" : "stehen" } : i < e.plaetze.length && p.art === "tippen" ? { x: p.x, y: -.28, z: p.z, ry: 0, art: "tippen" } : null }); } }); if (opt.dazu) L = L.concat(opt.dazu(byId)); fig.setze(L); }
      dirty = true;
    },
    innen: function () { return { sc: sc, fig: fig, etagen: etagen, byId: byId, lift: lift, W: W, IH: IH, TI: TI, FH: FH, aktiv: function () { return aktiv; }, neu: function () { dirty = true; } }; },          // fuer leben.js
    bulle: function () { if (!bulle) return null; bulle.spring(); dirty = true; return bulle.plus; }, bulleOrt: function () { if (!bulle || !jetzt) return null; v1.set(-.4, sc.oben + 5.5, -3.2).project(cam); return { x: (v1.x + 1) / 2 * cv.clientWidth, y: (1 - v1.y) / 2 * cv.clientHeight }; },
    groesse: function () { ren.setSize(cv.clientWidth, cv.clientHeight, false); dirty = true; },
    geheZu: function (id, r, sofort, dauer) { aktiv = id && byId[id] ? id : null; var z = einstellung(id, r); if (sofort || ruhig || !jetzt) { ziel = jetzt = von = z; fahrt = 1; } else { von = jetzt; ziel = z; fahrt = 0; fahrtDauer = dauer || 950; } if (aktiv && lift) { lift.ziel = byId[id].y; if (ruhig) lift.position.y = lift.ziel; } dirty = true; },
    lauf: function () { if (!laeuft) { laeuft = true; letzt = performance.now(); requestAnimationFrame(bild); } },
    einzel: function (dt, n) { for (var i = 0; i < (n || 1); i++) zeichne(dt || .016); },
    pause: function (p) { pausiert = p; dirty = true; },
    maus: function (x, y) { maus.x = x; maus.y = y; }, hover: function (id) { if (hover !== id) { hover = id; dirty = true; } }, treffer: treffer, agentBei: agentBei,
    ort: function (id) { var e = byId[id]; v1.set(sc.wand + .4, e.y + IH / 2, 0).project(cam); var r = cv.getBoundingClientRect(), a = { x: (v1.x + 1) / 2 * r.width, y: (1 - v1.y) / 2 * r.height }; v1.set(sc.wand + .4, e.y + FH, 0).project(cam); a.h = Math.abs((1 - v1.y) / 2 * r.height - a.y) * 2; return a; },
    nah: function (x, b) { var l = -W / 2 - .45, r = W / 2 + .45; if (x === null || x === undefined) NAH = null; else { x = Math.max(l + b, Math.min(r - b, x)); NAH = [x - b, x + b]; } },
    fahrt: function () { return fahrt; }, etage: function (id) { return byId[id]; }, neu: function () { dirty = true; },
    punkt: function (id, x, y, z) { v1.set(x, byId[id].y + y, z).project(cam); var r = cv.getBoundingClientRect(); return { x: (v1.x + 1) / 2 * r.width + r.left, y: (1 - v1.y) / 2 * r.height + r.top }; },          // ein Punkt im Raum auf dem Bildschirm
    faerbe: function (id, f, name) {                                                               // ein Stockwerk bekommt eine andere Wandfarbe
      var e = byId[id]; e.farbe = f; if (name) e.name = name; maleWand(e); var neu = function (m, t) { if (m.material.map) m.material.map.dispose(); m.material.map = t; m.material.needsUpdate = true; }; neu(e.deckeM, verlauf(16, 128, [[0, mix(f, "#050818", .55)], [1, mix(f, "#050818", .74)]]));
      e.seiten.forEach(function (m, i) { neu(m, verlauf(128, 64, [[0, mix(f, "#050818", i ? .30 : .5)], [1, mix(f, "#050818", i ? .5 : .30)]], 1)); }); e.led.material.color.set(mix(f, "#ffffff", .15)); e.glanz.material.color.set(f); dirty = true;
    },
    info: function () { return { bilder: ren.info.render.frame, aufrufe: ren.info.render.calls, dreiecke: ren.info.render.triangles, texturen: ren.info.memory.textures, dpr: dpr }; },
    figur: function (key) { if (key === "ich") { var ik = window.Buero && Buero.kopf(); if (!jetzt || !ik) return null; v1.set(ik.x, byId.buero.y + ik.y, ik.z); } else if (!jetzt || !fig.kopf(key, v1)) return null; v1.project(cam); return { x: (v1.x + 1) / 2 * cv.clientWidth, y: (1 - v1.y) / 2 * cv.clientHeight }; }, redet: function (key) { fig.redet(key); dirty = true; },
    boden: function () { v1.set(0, 0, 0).project(cam); return (1 - v1.y) / 2 * cv.clientHeight; }, turm: function () { var a = {}; v1.set(sc.links, sc.oben, 0).project(cam); a.x0 = (v1.x + 1) / 2 * cv.clientWidth; a.y0 = (1 - v1.y) / 2 * cv.clientHeight; v1.set(sc.wand, 0, 0).project(cam); a.x1 = (v1.x + 1) / 2 * cv.clientWidth; a.y1 = (1 - v1.y) / 2 * cv.clientHeight; return a; },
    ortAgent: function (bot) { var a = fig.a.filter(function (q) { return q.bot === bot; })[0]; if (!a) return null; v1.set(a.x, a.e.y + (a.fest ? a.fest.y || 0 : 0) + 1.95, a.z).project(cam); var r = cv.getBoundingClientRect(); return { x: (v1.x + 1) / 2 * r.width, y: (1 - v1.y) / 2 * r.height }; }
  };
})();
