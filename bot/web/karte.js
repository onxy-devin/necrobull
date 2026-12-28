/* Weltkarte mit Punkten: Landflaechen aus Natural Earth (gemeinfrei), auf eine Leinwand gezeichnet. Kein fremder Kartendienst, es geht nichts nach draussen.
   Verschieben (ein Finger seitwaerts, zwei Finger ueberall, Maus), Vergroessern (zwei Finger, + und -, Doppelklick, Strg und Mausrad), Antippen. */
var NBKarte = (function () {
  "use strict";
  var K = null, C, X, B = 0, H = 0, S = 1, LAND = null, laedt = null, O = {}, P = [], Z = { x: 10, y: -42, k: 6, da: false }, wahl = "", flug = null, dreckig = false, platz = null, gross = false, F = {}, start = null, merkY = 0;
  var GEBIET = [["mm", "Mittelmeer", -10.5, 37.2, 30, 46.6], ["au", "Mit dem Auto", 1.5, 19.5, 42.5, 55.8], ["eu", "Europa", -24.5, 41, 34, 69.5], ["ka", "Kanaren", -18.6, -12.9, 27, 33.6], ["ro", "Rotes Meer und Golf", 31.5, 60.5, 15, 30.5], ["as", "Asien", 66, 143, -11, 49], ["af", "Afrika", -26, 60, -36, 37], ["am", "Amerika", -128, -34, -53, 53], ["ka2", "Karibik", -90.5, -58.5, 9, 28], ["oz", "Australien und Südsee", 112, 179, -46, 9], ["we", "Ganze Welt", -172, 178, -54, 70]];
  var ruhig = window.matchMedia && matchMedia("(prefers-reduced-motion:reduce)").matches, D2R = Math.PI / 180, KMAX = 170, SCHRIFT = "Instrument Sans,system-ui,sans-serif";
  function my(la) { return -Math.log(Math.tan(Math.PI / 4 + la * D2R / 2)) / D2R; }          // Breite in die Kartenhoehe umrechnen (Mercator, nach unten wachsend)
  function klemm(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function esc(t) { return String(t).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }

  function land(J) {                                                                         // Zahlen auspacken: 1/100 Grad, jeweils als Unterschied zum Punkt davor
    LAND = J.l.map(function (l) {
      var p = new Path2D(), k = [999, 999, -999, -999], gr = null, ga = 0; l[1].forEach(function (r) { var x = 0, y = 0, a = 0, vx, vy, k2 = [999, 999, -999, -999]; for (var i = 0; i < r.length; i += 2) { x += r[i]; y += r[i + 1]; var u = x / 100, v = my(klemm(y / 100, -80, 83)); if (i) { p.lineTo(u, v); a += vx * v - u * vy; } else p.moveTo(u, v); vx = u; vy = v; if (u < k2[0]) k2[0] = u; if (u > k2[2]) k2[2] = u; if (v < k2[1]) k2[1] = v; if (v > k2[3]) k2[3] = v; } p.closePath(); for (i = 0; i < 2; i++) { k[i] = Math.min(k[i], k2[i]); k[i + 2] = Math.max(k[i + 2], k2[i + 2]); } if (Math.abs(a) > ga) { ga = Math.abs(a); gr = k2; } });
      return { l: l[0], p: p, k: k, g: gr };
    });
  }
  function lade() { if (LAND) return Promise.resolve(); if (!laedt) laedt = fetch(O.datei || "reisen/karte.json").then(function (r) { if (!r.ok) throw new Error("Karte " + r.status); return r.json(); }).then(function (J) { land(J); neu(); }, function (e) { laedt = null; if (K) K.querySelector(".kwarte").textContent = "Die Karte lädt gerade nicht. Die Liste darunter geht trotzdem."; throw e; }); return laedt; }

  function bauen() {
    K = document.createElement("div"); K.className = "weltkarte";
    K.innerHTML = '<div class="kleinwand"><canvas tabindex="0" role="img" aria-label="Weltkarte mit allen Zielen. Dieselben Ziele stehen darunter als Liste."></canvas><p class="kwarte" role="status">Die Karte wird geladen.</p><div class="kknopf"><button type="button" data-karte="rein" aria-label="Vergrößern">+</button><button type="button" data-karte="raus" aria-label="Verkleinern">\u2212</button></div><button type="button" class="kgross" data-karte="gross">Große Karte</button><p class="ktipp">Mit zwei Fingern verschieben und zoomen</p></div><div class="kgebiet" role="group" aria-label="Gebiet">' + GEBIET.map(function (g) { return '<button type="button" data-karte="gebiet:' + g[0] + '">' + g[1] + "</button>"; }).join("") + '</div><div class="kkarte" aria-live="polite" hidden></div>';
    C = K.querySelector("canvas"); X = C.getContext("2d");
    K.addEventListener("click", function (ev) { var b = ev.target.closest("[data-karte]"); if (!b) return; var q = b.getAttribute("data-karte").split(":"); if (q[0] === "rein") zoom(1.9); else if (q[0] === "raus") zoom(1 / 1.9); else if (q[0] === "gross") weit(!gross); else if (q[0] === "gebiet") gebiet(q[1]); else if (q[0] === "zu") { wahl = ""; karte(); neu(); } });
    C.addEventListener("pointerdown", function (e) { if (e.button) return; F[e.pointerId] = [e.offsetX, e.offsetY]; if (!start || Object.keys(F).length === 1) start = { x: e.offsetX, y: e.offsetY, weg: 0, n: 1 }; start.n = Math.max(start.n, Object.keys(F).length); try { C.setPointerCapture(e.pointerId); } catch (x) { } flug = null; });
    C.addEventListener("pointermove", function (e) {
      var f = F[e.pointerId]; if (!f) { if (e.pointerType === "mouse") C.style.cursor = (O.tippLand ? landBei(e.offsetX, e.offsetY) : treffer(e.offsetX, e.offsetY)) ? "pointer" : "grab"; return; } var l = Object.keys(F), a = l.map(function (i) { return F[i].slice(); }); F[e.pointerId] = [e.offsetX, e.offsetY]; var b = l.map(function (i) { return F[i]; });
      if (l.length === 1) { Z.x -= (b[0][0] - a[0][0]) / Z.k; Z.y -= (b[0][1] - a[0][1]) / Z.k; } else { var am = [(a[0][0] + a[1][0]) / 2, (a[0][1] + a[1][1]) / 2], bm = [(b[0][0] + b[1][0]) / 2, (b[0][1] + b[1][1]) / 2], q = Math.hypot(b[0][0] - b[1][0], b[0][1] - b[1][1]) / Math.max(12, Math.hypot(a[0][0] - a[1][0], a[0][1] - a[1][1])); Z.x -= (bm[0] - am[0]) / Z.k; Z.y -= (bm[1] - am[1]) / Z.k; um(q, bm[0], bm[1]); }
      if (start) start.weg = Math.max(start.weg, Math.hypot(e.offsetX - start.x, e.offsetY - start.y)); Z.g = ""; rand(); neu();
    });
    var los = function (e) { if (!F[e.pointerId]) return; delete F[e.pointerId]; if (e.type === "pointerup" && start && start.n === 1 && start.weg < 9) tippe(e.offsetX, e.offsetY); if (!Object.keys(F).length) start = null; }; C.addEventListener("pointerup", los); C.addEventListener("pointercancel", los);
    C.addEventListener("wheel", function (e) { if (!gross && !e.ctrlKey && !e.metaKey) return; e.preventDefault(); flug = null; um(Math.exp(-klemm(e.deltaY, -60, 60) * (e.ctrlKey ? .012 : .006)), e.offsetX, e.offsetY); Z.g = ""; rand(); neu(); }, { passive: false });
    C.addEventListener("dblclick", function (e) { if (!treffer(e.offsetX, e.offsetY)) zoom(2, e.offsetX, e.offsetY); });
    C.addEventListener("keydown", function (e) { var d = { ArrowLeft: [-60, 0], ArrowRight: [60, 0], ArrowUp: [0, -60], ArrowDown: [0, 60] }[e.key]; if (d) { Z.x += d[0] / Z.k; Z.y += d[1] / Z.k; Z.g = ""; rand(); neu(); } else if (e.key === "+") zoom(1.9); else if (e.key === "-") zoom(1 / 1.9); else return; e.preventDefault(); });
    document.addEventListener("keydown", function (e) { if (gross && e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); weit(false); } }, true);
    if (window.ResizeObserver) new ResizeObserver(function () { mass(); }).observe(K.querySelector(".kleinwand")); else addEventListener("resize", mass);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(neu);
  }
  function mass() { var w = C.parentNode.clientWidth, h = C.parentNode.clientHeight; if (!w || !h) return; S = Math.min(3, window.devicePixelRatio || 1); var anders = Math.abs(w - B) > 2 || Math.abs(h - H) > 2; B = w; H = h; C.width = Math.round(w * S); C.height = Math.round(h * S); if (anders && Z.g) hin(Z.g, true); else if (anders) rand(); neu(); }

  // ---------------------------------------------------------------- Ausschnitt
  function kmin() { return Math.max(B / 356, H / 300); }
  function rand() { Z.k = klemm(Z.k, kmin(), KMAX); Z.x = klemm(Z.x, -176, 179); Z.y = klemm(Z.y, my(72), my(-56)); }
  function um(q, x, y) { var k = klemm(Z.k * q, kmin(), KMAX); Z.x += (x - B / 2) * (1 / Z.k - 1 / k); Z.y += (y - H / 2) * (1 / Z.k - 1 / k); Z.k = k; }                              // Punkt unter dem Finger bleibt stehen
  function fliege(x, y, k, sofort) { k = klemm(k, kmin(), KMAX); if (sofort || ruhig || !Z.da) { Z.x = x; Z.y = y; Z.k = k; Z.da = true; flug = null; rand(); return neu(); } flug = { a: [Z.x, Z.y, Math.log(Z.k)], b: [x, y, Math.log(k)], t: performance.now(), d: 520 }; neu(); }
  function zoom(q, x, y) { var a = flug ? { x: flug.b[0], y: flug.b[1], k: Math.exp(flug.b[2]) } : Z, k = klemm(a.k * q, kmin(), KMAX), ux = a.x, uy = a.y; if (x !== undefined) { ux += (x - B / 2) * (1 / a.k - 1 / k); uy += (y - H / 2) * (1 / a.k - 1 / k); } Z.g = ""; fliege(ux, uy, k); }
  function passend(x0, x1, y0, y1, luft) { return Math.min((B - (luft || 0) * 2) / Math.max(.4, x1 - x0), (H - (luft || 0) * 2) / Math.max(.4, y1 - y0)); }
  function hin(id, sofort) { var g = GEBIET.filter(function (x) { return x[0] === id; })[0]; if (!g) return; Z.g = id; var a = my(g[5]), b = my(g[4]); fliege((g[2] + g[3]) / 2, (a + b) / 2, passend(g[2], g[3], a, b, 14), sofort); }
  function gebiet(id) { hin(id); marken(); }
  function marken() { Array.prototype.forEach.call(K.querySelectorAll(".kgebiet button"), function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-karte") === "gebiet:" + Z.g); }); }

  // ---------------------------------------------------------------- Zeichnen
  function neu() { if (dreckig || !K) return; dreckig = true; requestAnimationFrame(male); }
  function gruppen() {                                                                       // Punkte, die sich ueberlappen, werden zu einem Kreis mit Anzahl
    var r = 17 / Z.k, l = P.slice().sort(function (a, b) { return a.x - b.x || a.y - b.y; }), G = [], weg = {}; l.forEach(function (p) { if (weg[p.id]) return; var g = [p]; weg[p.id] = 1; l.forEach(function (q) { if (!weg[q.id] && Math.hypot(p.x - q.x, p.y - q.y) < r) { g.push(q); weg[q.id] = 1; } }); G.push(g); });
    var A = []; G.forEach(function (g) { if (g.length < 3) return g.forEach(function (p) { A.push({ p: p, x: p.x, y: p.y, r: klemm(5.5 + Math.log(Z.k / 5) * 1.3, 5, 9) }); }); var x = 0, y = 0; g.forEach(function (p) { x += p.x; y += p.y; }); g.sort(function (a, b) { return b.rang - a.rang; }); A.push({ g: g, p: g[0], x: x / g.length, y: y / g.length, r: 12 + Math.min(7, g.length * .3) }); }); return A;
  }
  function male() {
    dreckig = false; if (!B || !K.isConnected) return; var t = performance.now();
    if (flug) { var u = klemm((t - flug.t) / flug.d, 0, 1), e = u < .5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2; Z.x = flug.a[0] + (flug.b[0] - flug.a[0]) * e; Z.y = flug.a[1] + (flug.b[1] - flug.a[1]) * e; Z.k = Math.exp(flug.a[2] + (flug.b[2] - flug.a[2]) * e); if (u >= 1) { flug = null; rand(); } else neu(); }
    X.setTransform(S, 0, 0, S, 0, 0); X.fillStyle = "#0b1a3a"; X.fillRect(0, 0, B, H); if (!LAND) return;
    var x0 = Z.x - B / 2 / Z.k, x1 = Z.x + B / 2 / Z.k, y0 = Z.y - H / 2 / Z.k, y1 = Z.y + H / 2 / Z.k, sx = function (x) { return (x - Z.x) * Z.k + B / 2; }, sy = function (y) { return (y - Z.y) * Z.k + H / 2; };
    X.setTransform(S * Z.k, 0, 0, S * Z.k, S * (B / 2 - Z.x * Z.k), S * (H / 2 - Z.y * Z.k)); X.lineJoin = "round"; X.lineWidth = .9 / Z.k; X.strokeStyle = "#0b1a3a"; LAND.forEach(function (l) { if (l.k[0] > x1 || l.k[2] < x0 || l.k[1] > y1 || l.k[3] < y0) return; X.fillStyle = O.da && l.l && O.da[l.l] ? "#ffc531" : O.laender && O.laender[l.l] ? "#3d4f8c" : "#28335f"; X.fill(l.p); X.stroke(l.p); });
    X.setTransform(S, 0, 0, S, 0, 0); X.textBaseline = "middle"; X.lineJoin = "round"; var kisten = [], frei = function (k) { return k[0] > 2 && k[1] > 2 && k[2] < B - 2 && k[3] < H - 2 && !kisten.some(function (q) { return k[0] < q[2] && k[2] > q[0] && k[1] < q[3] && k[3] > q[1]; }); };
    var A = O.A = gruppen(); A.forEach(function (a) { a.sx = sx(a.x); a.sy = sy(a.y); a.da = a.sx > -30 && a.sx < B + 30 && a.sy > -30 && a.sy < H + 30; if (a.da) kisten.push([a.sx - a.r - 1, a.sy - a.r - 1, a.sx + a.r + 1, a.sy + a.r + 1]); }); kisten.push([B - 58, 0, B, 112], [0, 0, gross ? 0 : 118, gross ? 0 : 52]);
    var l = A.filter(function (a) { return a.da; }).sort(function (a, b) { return (b.p.id === wahl && !b.g) - (a.p.id === wahl && !a.g) || !!b.g - !!a.g || b.p.rang - a.p.rang; }), texte = [];
    l.forEach(function (a) {
      var oben = a.g ? "" : a.p.n, unten = a.g ? (O.gruppe ? O.gruppe(a.g) : "") : a.p.wert, eng = Z.k < 4.2, zwei = !a.g && !eng && unten, z = a.g ? [unten] : zwei ? [oben, unten] : [eng && unten ? unten : oben]; if (!z[0]) return; X.font = "650 13px " + SCHRIFT; var w = Math.max.apply(null, z.map(function (s) { return X.measureText(s).width; })) + 3, h = z.length * 15, r = a.r + 5;
      var orte = [[a.sx + r, a.sy - h / 2, "left"], [a.sx - r - w, a.sy - h / 2, "right"], [a.sx - w / 2, a.sy - r - h + 2, "center"], [a.sx - w / 2, a.sy + r - 1, "center"]], q = null; for (var i = 0; i < 4 && !q; i++) { var k = [orte[i][0], orte[i][1], orte[i][0] + w, orte[i][1] + h]; if (frei(k)) q = [orte[i], k]; } if (!q && a.p.id === wahl) q = [orte[0], [orte[0][0], orte[0][1], orte[0][0] + w, orte[0][1] + h]]; if (!q) return; kisten.push(q[1]); texte.push([z, q[0], w, a]);
    });
    if (Z.k > 7 && Z.k < 60 && O.laender) { X.font = "600 12.5px " + SCHRIFT; X.fillStyle = "rgba(190,205,255,.55)"; X.textAlign = "center"; LAND.forEach(function (q) { var n = O.laender[q.l]; if (!n || !q.g) return; X.fillStyle = O.da && O.da[q.l] ? "#3a2a00" : "rgba(190,205,255,.55)"; var u = sx((q.g[0] + q.g[2]) / 2), v = sy((q.g[1] + q.g[3]) / 2), w = X.measureText(n).width, k = [u - w / 2 - 3, v - 8, u + w / 2 + 3, v + 8]; if ((q.g[2] - q.g[0]) * Z.k > w * .8 && frei(k)) { X.fillText(n, u, v); kisten.push(k); } }); }
    A.slice().sort(function (a, b) { return (a.p.id === wahl) - (b.p.id === wahl); }).forEach(function (a) {
      if (!a.da) return; var an = !a.g && a.p.id === wahl; X.beginPath(); X.arc(a.sx, a.sy, a.r + (an ? 3 : 0), 0, 7); X.fillStyle = a.g ? "#f2f5ff" : a.p.farbe; X.fill(); X.lineWidth = an ? 3 : 1.6; X.strokeStyle = an ? "#ffffff" : "#0b1a3a"; X.stroke(); if (a.g) { X.font = "750 13px " + SCHRIFT; X.fillStyle = "#101838"; X.textAlign = "center"; X.fillText(a.g.length, a.sx, a.sy + .5); }
    });
    texte.forEach(function (q) { var z = q[0], o = q[1], xx = o[2] === "left" ? o[0] : o[2] === "right" ? o[0] + q[2] : o[0] + q[2] / 2; X.textAlign = o[2]; X.font = "650 13px " + SCHRIFT; X.lineWidth = 3.6; X.strokeStyle = "rgba(8,16,40,.9)"; z.forEach(function (s, i) { var yy = o[1] + 7.5 + i * 15; X.strokeText(s, xx, yy); X.fillStyle = z.length === 2 && i || q[3].g ? "#cdd8ff" : "#ffffff"; X.fillText(s, xx, yy); }); });
    marken();
  }

  // ---------------------------------------------------------------- Antippen und Karte zum Ziel
  function treffer(x, y) { var b = null, d = 24; (O.A || []).forEach(function (a) { if (!a.da) return; var e = Math.hypot(a.sx - x, a.sy - y) - a.r * .5; if (e < d) { d = e; b = a; } }); return b; }
  function landBei(x, y) {                                                                  // welches Land liegt unter dem Finger? Kleine Inseln trifft man auch knapp daneben
    if (!LAND) return ""; X.save(); X.setTransform(1, 0, 0, 1, 0, 0); var c = "", v = [[0, 0]], i; for (i = 0; i < 8; i++) v.push([Math.cos(i * .785) * 9, Math.sin(i * .785) * 9]); for (i = 0; i < v.length && !c; i++) { var u = Z.x + (x + v[i][0] - B / 2) / Z.k, w = Z.y + (y + v[i][1] - H / 2) / Z.k; LAND.some(function (l) { return [u, u - 360, u + 360].some(function (q) { if (l.l && q >= l.k[0] && q <= l.k[2] && w >= l.k[1] && w <= l.k[3] && X.isPointInPath(l.p, q, w)) { c = l.l; return true; } return false; }); }); } X.restore(); return c;
  }
  function tippe(x, y) {
    if (O.tippLand) { var la = landBei(x, y); if (la) O.tippLand(la); return; } var a = treffer(x, y); if (!a) { if (wahl) { wahl = ""; karte(); neu(); } return; }
    if (a.g) { var q = [999, 999, -999, -999]; a.g.forEach(function (p) { q[0] = Math.min(q[0], p.x); q[1] = Math.min(q[1], p.y); q[2] = Math.max(q[2], p.x); q[3] = Math.max(q[3], p.y); }); Z.g = ""; return fliege((q[0] + q[2]) / 2, (q[1] + q[3]) / 2, Math.max(Z.k * 1.6, passend(q[0], q[2], q[1], q[3], 60))); }
    waehle(a.p.id);
  }
  function waehle(id, nah) { wahl = id; karte(); var p = P.filter(function (q) { return q.id === id; })[0]; if (p && (nah || !drin(p))) fliege(p.x, p.y, Math.max(Z.k, nah ? 22 : Z.k)); neu(); }
  function drin(p) { var x = (p.x - Z.x) * Z.k + B / 2, y = (p.y - Z.y) * Z.k + H / 2; return x > 40 && x < B - 60 && y > 30 && y < H - (gross ? 210 : 30); }
  function karte() { var k = K.querySelector(".kkarte"), h = wahl && O.karte ? O.karte(wahl) : ""; k.hidden = !h; k.innerHTML = h ? h + '<button type="button" class="kzu" data-karte="zu" aria-label="Schließen"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5l14 14M19 5L5 19"/></svg></button>' : ""; if (O.nachKarte) O.nachKarte(k); }
  function weit(an) {
    if (an === gross) return; gross = an; var b = K.querySelector(".kgross"); if (an) { merkY = K.offsetHeight; if (platz) platz.style.height = merkY + "px"; document.body.appendChild(K); } K.classList.toggle("gross", an); document.documentElement.classList.toggle("kartegross", an); b.textContent = an ? "Fertig" : "Große Karte"; if (!an && platz) { platz.style.height = ""; platz.appendChild(K); } mass(); b.focus({ preventScroll: true });
  }

  return {
    zeige: function (wo, o) {                                                                // wo: leerer Platz in der Seite. o: orte [{id, n, la, lo, wert, farbe, rang}], laender {TR: "Türkei"}, karte(id), gruppe(liste)
      if (!K) bauen(); O = Object.assign({ A: [] }, o); platz = wo; P = o.orte.map(function (p) { return Object.assign({ x: p.lo, y: my(p.la) }, p); }); if (wahl && !P.some(function (p) { return p.id === wahl; })) wahl = ""; C.setAttribute("aria-label", O.sagt || "Weltkarte mit allen Zielen. Dieselben Ziele stehen darunter als Liste."); if (!gross && K.parentNode !== wo) wo.appendChild(K); mass(); if (!Z.da) hin(o.gebiet || "mm", true); karte(); K.querySelector(".kwarte").hidden = !!LAND; lade().then(function () { K.querySelector(".kwarte").hidden = true; neu(); }, function () { }); neu();
    },
    male: function (da) { O.da = da; neu(); }, landBei: landBei,
    klein: function () { if (gross) weit(false); }, gross: function () { return gross; }, zieht: function () { return Object.keys(F).length > 0; }, waehle: waehle, gebiet: gebiet,
    ort: function (id) { var a = (O.A || []).filter(function (a) { return a.g ? a.g.some(function (p) { return p.id === id; }) : a.p.id === id; })[0]; return a ? { x: a.sx, y: a.sy, g: a.g ? a.g.length : 0, da: a.da } : null; }, zustand: function () { return { x: Z.x, y: Z.y, k: Z.k, g: Z.g, wahl: wahl, flug: !!flug, land: LAND ? LAND.length : 0 }; }
  };
})();

/* Karte "Da waren wir": jedes Konto hat seine eigene. Gemerkt werden nur Laenderkuerzel (nb_orte), konto.js legt sie ins Fach des Kontos. */
var NBWaren = (function () {
  "use strict";
  var ALLE = "AD AE AF AG AI AL AM AO AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BW BY BZ CA CD CF CG CH CI CK CL CM CN CO CR CU CV CW CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GT GU GW GY HK HN HR HT HU ID IE IL IM IN IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TG TH TJ TL TM TN TO TR TT TV TW TZ UA UG US UY UZ VA VC VE VG VI VN VU WF WS XK YE YT ZA ZM ZW".split(" "), S = { v: 1, l: {} }, N = null, H = null, war = false;
  function namen() { if (N) return N; N = {}; var d = null; try { d = new Intl.DisplayNames(["de"], { type: "region" }); } catch (e) { } ALLE.forEach(function (k) { var n = k; try { n = d && d.of(k) || k; } catch (e) { } N[k] = n; }); return N; }
  function lies() { S = { v: 1, l: {} }; try { var x = JSON.parse(localStorage.getItem("nb_orte")); if (x && x.l && typeof x.l === "object") Object.keys(x.l).forEach(function (k) { if (x.l[k] && ALLE.indexOf(k) >= 0) S.l[k] = 1; }); } catch (e) { } }
  function merke() { try { localStorage.setItem("nb_orte", JSON.stringify(S)); } catch (e) { H.zettel("Dieser Browser speichert gerade nichts."); } }
  function liste() { var n = namen(); return Object.keys(S.l).sort(function (a, b) { return n[a].localeCompare(n[b], "de"); }); }
  function setz(k, an) { if (ALLE.indexOf(k) < 0) return; if (an) S.l[k] = 1; else delete S.l[k]; merke(); H.zettel(namen()[k] + (an ? " ist dabei." : " ist wieder weg.")); if (window.NBKarte) NBKarte.male(S.l); var t = document.getElementById("warenliste"); if (t) t.innerHTML = text(); }
  function satz() { var n = liste().length; return n ? "Du warst schon in " + (n === 1 ? "einem Land." : n + " Ländern.") : "Tippe die Länder an, in denen du schon warst."; }
  function anteil() { var n = liste().length, j = Math.round(195 / n); return n < 2 ? "" : n > 97 ? "Mehr als die halbe Welt!" : "Das ist etwa jedes " + (j < 3 ? "zweite" : j < 4 ? "dritte" : j + ".") + " Land der Welt."; }
  function text() {
    var l = liste(), n = namen(); return "<p>" + satz() + (l.length > 1 ? " " + anteil() : "") + "</p>" + (l.length ? '<div class="marken" role="group" aria-label="Deine Länder">' + l.map(function (k) { return '<button type="button" data-tu="o_weg:' + k + '" aria-label="' + H.esc(n[k]) + ' wieder herausnehmen">' + H.esc(n[k]) + H.I.xk + "</button>"; }).join("") + "</div>" : "");
  }
  function seite() {
    lies(); var n = namen(); return '<section class="kopfkarte waren"><div id="warenkarte"></div><p class="leise">Einmal antippen: da gewesen. Noch einmal: wieder weg.</p></section><section><h3>Deine Länder</h3><div id="warenliste">' + text() + '</div><label class="auswahl warenfeld"><span>Land dazu</span><input type="text" id="warenland" list="warenalle" placeholder="Name eintippen" autocomplete="off" autocorrect="off" spellcheck="false" enterkeyhint="done"></label><datalist id="warenalle">' + ALLE.map(function (k) { return '<option value="' + H.esc(n[k]) + '"></option>'; }).join("") + '</datalist></section><section class="taten"><a class="haupt klein2" href="#ziele/ueberraschung">Überrasch mich mit etwas Neuem</a></section><p class="klein">Diese Karte gehört nur zu deinem Konto. Andere sehen sie nicht, und jeder in der Familie hat seine eigene.</p>';
  }
  function nach() {
    var p = document.getElementById("warenkarte"), f = document.getElementById("warenland"); if (!p || !window.NBKarte) return;
    NBKarte.zeige(p, { datei: "reisen/karte.json", gebiet: "eu", laender: namen(), da: S.l, tippLand: function (k) { setz(k, !S.l[k]); }, orte: [], sagt: "Weltkarte zum Antippen der Länder. Darunter kannst du Länder auch eintippen." }); if (!war) { war = true; NBKarte.gebiet("eu"); }
    f.addEventListener("change", function () { var t = f.value.trim().toLowerCase(), n = namen(), k = ALLE.filter(function (x) { return n[x].toLowerCase() === t; })[0] || (t.length > 3 ? ALLE.filter(function (x) { return n[x].toLowerCase().indexOf(t) === 0; })[0] : ""); if (!t) return; if (!k) return H.zettel("Dieses Land kenne ich nicht. Nimm eins aus der Liste."); f.value = ""; setz(k, true); });
  }
  lies(); return { start: function (h) { H = h; }, seite: seite, nach: nach, satz: satz, war: function (k) { return !!S.l[k]; }, anzahl: function () { return liste().length; }, lies: lies, tu: function (k, v) { if (k === "o_weg") setz(v, false); }, name: function (k) { return namen()[k]; } };
})();
