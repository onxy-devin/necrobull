/* NecroBull: Regeln vom Mini-Spiel "Bullenlauf", ohne Grafik. Laeuft deshalb auch in den Tests (build/spiel/kern_test.mjs).
   Der Bulle rennt von selbst, man kann nur springen: kurz, lang oder in der Luft noch einmal. Loecher liegen auf ganzen Einheiten, weil der Weg aus Kerzen von je einer Einheit besteht. Alle Strecken in Einheiten, der Bulle ist knapp zwei lang. */
var NBLauf = (function () {
  "use strict";
  var G = 46, LEICHT = .56, V1 = 15.2, V2 = 13.8, TAKT = 1 / 120, VORAUS = 64, B = { x0: -.74, x1: .86, h: 1.32 };
  function zufall(s) { var a = s >>> 0; return function () { a = a + 0x6D2B79F5 | 0; var t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
  function tempo(w) { return 8.6 + 8.6 * (1 - Math.exp(-w / 1050)); }
  function neu(saat) { return { r: zufall(saat || Math.random() * 4294967296), t: 0, weg: 0, v: tempo(0), y: 0, vy: 0, da: true, luft: 0, spr: 0, halt: false, wunsch: 0, faellt: false, H: [], L: [], M: [], I: [], naechst: 24, ring: false, rakete: 0, schutz: 0, tot: false, extra: 0, reihe: 0, nr: 0, ringAb: 330, raketeAb: 620, letzte: "", ev: [], rest: 0 }; }

  // ---------------------------------------------------------------- Strecke: Muster, die man sicher schaffen kann. Jedes gibt zurueck, wie lang es ist
  function kerze(S, x, h) { S.H.push({ id: ++S.nr, a: "kerze", x: x, b: .37, u: 0, h: h, f: S.r() }); }
  function muenze(S, x, y) { S.M.push({ id: ++S.nr, x: x, y: y }); }
  function bogen(S, x, v, n, hoch) { var T = 2 * V1 / G; for (var i = 0; i < n; i++) { var k = (i + .5) / n, t = k * T; muenze(S, x + (k - .5) * v * T, .75 + V1 * t - G * t * t / 2 + (hoch || 0) * 4 * k * (1 - k)); } }
  var MUSTER = {
    eine: [0, 5, function (S, x, v) { kerze(S, x, .85 + S.r() * .55); if (S.r() < .7) bogen(S, x, v, 5); return 0; }],
    hohe: [70, 4, function (S, x, v) { kerze(S, x, 1.5 + S.r() * .35); if (S.r() < .7) bogen(S, x, v, 5, .3); return 0; }],
    zwei: [140, 4, function (S, x, v) { var h = .95 + S.r() * .4; kerze(S, x, h); kerze(S, x + .84, h * (.72 + S.r() * .5)); if (S.r() < .6) bogen(S, x + .42, v, 5, .2); return .84; }],
    treppe: [240, 4, function (S, x, v) { var n = 3 + (S.r() < .4 ? 1 : 0), i; for (i = 0; i < n; i++) kerze(S, x + i * .84, 2.05 - i * .46); if (S.r() < .8) bogen(S, x + n * .42 - .4, v, 6, 1.1); return (n - 1) * .84; }],
    loch: [170, 5, function (S, x, v) { var l = 3 + Math.floor(S.r() * Math.min(2.6, 1.2 + x / 900)); x = Math.round(x); S.L.push([x, x + l]); if (S.r() < .8) bogen(S, x + l / 2, v, 5); return l; }],
    lochkerze: [520, 3, function (S, x, v) { var l = 3; x = Math.round(x); S.L.push([x, x + l]); var z = x + l + v * .74; kerze(S, z, 1 + S.r() * .5); bogen(S, z, v, 4); return z - x; }],
    baer: [380, 4, function (S, x, v) { S.H.push({ id: ++S.nr, a: "baer", x: x + 3, b: .46, u: 0, h: 1.85, f: S.r() }); if (S.r() < .6) bogen(S, x, v, 5, .5); return 3; }],
    geier: [560, 3, function (S, x, v) { S.H.push({ id: ++S.nr, a: "geier", x: x, b: .42, u: 2.35, h: 3.2, f: S.r() }); for (var i = 0; i < 5; i++) muenze(S, x - 2.4 + i * 1.2, .7); return 0; }],
    geierreihe: [900, 2, function (S, x, v) { for (var j = 0; j < 3; j++) S.H.push({ id: ++S.nr, a: "geier", x: x + j * 2.4, b: .42, u: 2.35, h: 3.2, f: S.r() }); var z = x + 4.8 + v * .82; kerze(S, z, 1 + S.r() * .5); bogen(S, z, v, 5); return z - x; }],
    takt: [460, 3, function (S, x, v) { var d = v * 1.02; for (var i = 0; i < 3; i++) { kerze(S, x + i * d, .9 + S.r() * .7); bogen(S, x + i * d, v, 3); } return 2 * d; }],
    linie: [0, 2, function (S, x, v) { for (var i = 0; i < 6; i++) muenze(S, x + i * 1.15, .7); return 5.8; }],
    oben: [120, 2, function (S, x, v) { for (var i = 0; i < 5; i++) muenze(S, x + i * 1.1, 3.6 + Math.sin(i / 4 * Math.PI) * .7); return 4.4; }]
  };
  function fuelle(S) {
    while (S.naechst < S.weg + VORAUS) {
      var x = S.naechst, v = tempo(x), l = Object.keys(MUSTER).filter(function (k) { return MUSTER[k][0] <= x && k !== S.letzte; }), g = 0, z, k = l[0]; l.forEach(function (n) { g += MUSTER[n][1]; }); z = S.r() * g; for (var i = 0; i < l.length; i++) { z -= MUSTER[l[i]][1]; if (z <= 0) { k = l[i]; break; } }
      S.letzte = k; var ende = x + MUSTER[k][2](S, x, v), frei = v * (Math.max(1.02, 1.5 - x / 900) + S.r() * .55);
      if (x > S.ringAb) { S.I.push({ id: ++S.nr, a: "ring", x: ende + frei * .55, y: 1.6 + S.r() * 1.3 }); S.ringAb = x + 480 + S.r() * 260; } else if (x > S.raketeAb) { S.I.push({ id: ++S.nr, a: "rakete", x: ende + frei * .55, y: 1.9 + S.r() * 1.1 }); S.raketeAb = x + 900 + S.r() * 420; }
      S.naechst = ende + frei;
    }
    var w = S.weg - 26, da = function (o) { return o.x > w; }; S.H = S.H.filter(da); S.M = S.M.filter(da); S.I = S.I.filter(da); S.L = S.L.filter(function (l) { return l[1] > w; });
  }
  function boden(S) { for (var i = 0; i < S.L.length; i++) if (S.weg - .3 > S.L[i][0] && S.weg + .22 < S.L[i][1]) return false; return true; }

  // ---------------------------------------------------------------- Ein Schritt von einer 120stel Sekunde
  function hoch(S) { if (S.da || S.luft < .085 && S.spr === 0) { S.vy = V1; S.spr = 1; S.da = false; S.luft = 1; S.ev.push(["sprung"]); return true; } if (S.spr < 2 && !S.faellt) { S.vy = V2; S.spr = 2; S.ev.push(["doppel"]); return true; } return false; }
  function schritt(S) {
    var dt = TAKT, i, o; S.t += dt; if (S.tot) { S.tt += dt; S.vy -= G * dt; S.y += S.vy * dt; if (S.y < 0 && !S.imLoch) { S.y = 0; S.vy = Math.abs(S.vy) > 5 ? -S.vy * .3 : 0; } S.v *= 1 - dt * 5; S.weg += S.v * dt; return; }
    var vor = S.v * (S.rakete > 0 ? 1.75 : 1) * dt; S.weg += vor; S.v = tempo(S.weg); if (S.schutz > 0) S.schutz -= dt; if (S.wunsch > 0) S.wunsch -= dt;
    if (S.rakete > 0) { S.rakete -= dt; S.vy = 0; S.da = false; S.y += (4.1 + Math.sin(S.t * 3.2) * .35 - S.y) * Math.min(1, dt * 5); if (S.rakete <= 0) { S.rakete = 0; S.schutz = 1.7; S.spr = 1; S.luft = 1; S.H = S.H.filter(function (h) { return h.x < S.weg - 2 || h.x > S.weg + S.v * 1.7; }); S.L = S.L.filter(function (l) { return l[1] < S.weg - 2 || l[0] > S.weg + S.v * 1.7; }); S.ev.push(["raketeaus"]); } }
    else {
      S.vy -= G * (S.halt && S.vy > 0 ? LEICHT : 1) * dt; S.y += S.vy * dt; var b = boden(S);
      if (S.da) { if (b) { S.y = 0; S.vy = 0; S.luft = 0; } else { S.da = false; S.spr = 0; S.luft = 0; } } if (!S.da) S.luft += dt;
      if (!S.da && S.vy <= 0 && S.y <= 0 && !S.faellt) { if (b && S.y > -.55) { S.y = 0; S.vy = 0; S.da = true; S.spr = 0; S.luft = 0; S.ev.push(["landen"]); if (S.wunsch > 0) { S.wunsch = 0; hoch(S); } } else if (S.y < -.55) S.faellt = true; }
      if (S.faellt) { if (S.ring || S.schutz > 0) { S.vy = 19.5; S.faellt = false; S.spr = 1; if (S.ring) { S.ring = false; S.schutz = 1.6; S.ev.push(["gerettet"]); } } else if (S.y < -2.6) { ende(S, true); return; } }
    }
    for (i = 0; i < S.H.length; i++) {
      o = S.H[i]; if (o.weg) continue; if (o.a === "baer" && o.x - S.weg < 24) o.x -= 2.1 * dt; else if (o.a === "geier" && o.x - S.weg < 30) o.x -= 1.6 * dt; if (!o.vorbei && o.x + o.b < S.weg + B.x0) { o.vorbei = 1; if (o.a !== "kerze" && S.rakete <= 0) { S.extra += 15; S.ev.push(["ueber", o]); } }
      if (S.weg + B.x1 > o.x - o.b && S.weg + B.x0 < o.x + o.b && S.y + .1 < o.h && S.y + B.h > o.u) { if (S.rakete > 0) continue; if (S.schutz > 0) { if (o.a === "kerze") { o.weg = 1; S.ev.push(["krach", o]); } continue; } if (S.ring) { S.ring = false; S.schutz = 1.5; o.weg = 1; S.ev.push(["krach", o]); S.ev.push(["gerettet"]); continue; } o.schuld = 1; ende(S, false); return; }
    }
    for (i = 0; i < S.M.length; i++) { o = S.M[i]; if (o.weg) continue; if (o.x < S.weg - 1.4) { if (!o.verpasst) { o.verpasst = 1; S.reihe = 0; } continue; } var weit = S.rakete > 0 ? 1.5 : 1; if (Math.abs(o.x - S.weg) < .92 * weit && Math.abs(o.y - S.y - .72) < 1.05 * weit) { o.weg = 1; S.reihe++; S.extra += 10; S.ev.push(["muenze", o, S.reihe]); } }
    for (i = 0; i < S.I.length; i++) { o = S.I[i]; if (o.weg || Math.abs(o.x - S.weg) > 1.05 || Math.abs(o.y - S.y - .8) > 1.25) continue; o.weg = 1; if (o.a === "ring") { S.ring = true; S.ev.push(["ring", o]); } else { S.rakete = 4.2; S.faellt = false; S.ev.push(["rakete", o]); for (var j = 0; j < 26; j++) muenze(S, S.weg + 9 + j * 2.1, 4.8 + Math.sin(j * .55) * .9); } }
    if (S.naechst < S.weg + VORAUS - 8) fuelle(S);
  }
  function ende(S, loch) { S.tot = true; S.tt = 0; S.imLoch = loch; S.vy = loch ? S.vy : 9.5; S.ev.push(["ende", loch]); }
  function druecke(S) { S.halt = true; if (S.tot || S.rakete > 0) return; if (!hoch(S)) S.wunsch = .13; }
  function lass(S) { S.halt = false; }
  function lauf(S, dt) { S.rest = Math.min(.12, S.rest + dt); while (S.rest >= TAKT) { S.rest -= TAKT; schritt(S); } }
  function punkte(S) { return Math.floor(S.weg / 3) + S.extra; }
  return { neu: function (saat) { var S = neu(saat); fuelle(S); return S; }, lauf: lauf, schritt: schritt, druecke: druecke, lass: lass, punkte: punkte, tempo: tempo, TAKT: TAKT, B: B, MUSTER: MUSTER };
})();
