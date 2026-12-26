/* NecroBull: Knopf "KI fragen" und das Gespraech (das Dach vom Haus, Farbe Weiss). Laeuft auf beiden Seiten.
   Was auf der Aktien-Seite anders ist, steht dort in NB.ki (aktien.js), hier heisst es K.
   Die Frage geht an unseren kleinen Dienst bei Cloudflare (bot/ki_dienst/worker.js), der kennt die Zahlen der Seite. Hier liegt kein Schluessel.
   Das Gespraech bleibt nur in diesem Browserfenster. */
(function () {
  "use strict";
  var NB = window.NB; if (!NB) return; var K = NB.ki || {}, IDS = Object.keys(NB.ET).join("|");
  var $ = function (s, r) { return (r || document).querySelector(s); }, breit = function () { return innerWidth >= 1000; }, finger = window.matchMedia && matchMedia("(pointer:coarse)").matches;
  // K.quelle(s) = der Text ueber die Aktie, aus dem die KI ihre Zahlen nehmen darf
  var knopf = $("#kiknopf"), fenster = $("#ki"), liste = $("#kiliste"), feld = $("#kifeld"), form = $("#kiform"), neu = $("#kineu"), laut = $("#kilaut");
  var SEITE = K.seite || "https://onxy-devin.github.io/necrobull/#ki", MERK = K.merk || "nb_ki", MAX = 400, WARTEN = 30000, offen = false, laeuft = null;
  var G = [];                                                                          // Gespraech: {r: "f" Frage oder "a" Antwort, t: Text, x: Fehler, an: schreibt noch}
  var LAEUFER = '<svg class="laeufer" viewBox="0 0 24 36" aria-hidden="true"><g class="bein"><rect x="8" y="22" width="3.6" height="12" rx="1.8"/></g><g class="bein zwei"><rect x="12.4" y="22" width="3.6" height="12" rx="1.8"/></g><rect x="6" y="11.5" width="12" height="14" rx="5" fill="#fff"/><circle cx="12" cy="6.4" r="5" fill="#f3c9a5"/><path d="M7 6a5 5 0 0 1 10-.4c-2.6.2-4.6-.5-6-2C10.400 5 9 5.900 7 6z" fill="#5a3820"/></svg>';

  // ------------------------------------------------------------ Wo ist der Besucher, was koennte er fragen?
  function ort() { return NB.Z.e ? NB.Z.e + (NB.Z.b ? "/" + NB.Z.b : "") : ""; }
  function vorschlaege() {
    if (K.vorschlaege) return K.vorschlaege();
    var e = NB.Z.e, b = NB.Z.b && NB.bot(NB.Z.b), n = b && b.n.replace(/ \(.*/, ""), minus = NB.gesamt().p < 0;
    if (b) return ["Wie handelt " + n + "?", b.off.length ? (b.off[0].d ? "Warum ist " + n + " gerade " + (b.off[0].d > 0 ? "Long" : "Short") + "?" : "Womit verdient " + n + " Geld?") : "Worauf wartet " + n + "?", "Wie gut war " + n + " im 10-Jahre-Test?"];
    return {
      trades: ["Welcher Trade läuft gerade am besten?", "Welcher Stop ist am nächsten dran?", "Was heißt Long und Short?"],
      bots: ["Welcher Bot ist vorn und warum?", "Welcher Bot war im 10-Jahre-Test am besten?", "Was macht der Münzwurf in der Liste?"],
      risiko: ["Was passiert, wenn BTC um 10 % fällt?", "Wie viel können die Bots gerade verlieren?", "Was ist ein Stop?"],
      chart: ["Welche Marke ist als Nächstes wichtig?", "Was sagt die 200-Tage-Linie gerade?"],
      news: ["Fass mir die Nachrichten kurz zusammen", "Welche Meldung ist für BTC am wichtigsten?"],
      termine: ["Welcher Termin kommt als Nächstes?", "Warum bewegt die Fed den Bitcoin?"],
      welt: ["Spricht gerade mehr für oder gegen BTC?", "Was bedeutet Angst und Gier?"],
      archiv: ["Warum sind die alten Regeln im Minus?", "Welche alte Regel war am besten?"]
    }[e] || ["Was ist gerade wichtig?", minus ? "Warum sind die Bots im Minus?" : "Womit verdienen die Bots gerade?", "Welcher Bot ist vorn?", "Was passiert, wenn BTC um 10 % fällt?"];
  }
  // Findet das passende Stockwerk, falls die KI keins nennt
  var WORTE = K.worte || [["termine", /termin|fed|inflation|cpi|arbeitsmarkt|zinsentscheid/i], ["news", /nachricht|meldung|news|schlagzeile/i], ["risiko", /risiko|verlier|hebel|fällt|steigt um|absturz|crash|bremse/i], ["welt", /weltlage|stimmung|angst und gier|dollar|börse|s&p|nasdaq|vix|funding|trend/i], ["archiv", /archiv|alte regel|15-minuten/i],
    ["trades", /trade|long|short|stop|einstieg|offen/i], ["bots", /bot|konto|konten|rangliste|gewinn|minus|plus|test/i], ["chart", /chart|marke|linie|kurs|hoch|tief/i]];
  function rate(t) { for (var i = 0; i < WORTE.length; i++) if (WORTE[i][1].test(t)) return WORTE[i][0]; return null; }

  // ------------------------------------------------------------ Text der KI aufbereiten (alles wird maskiert, nichts davon kann Programm werden)
  function sauber(t) {
    var e = null; t = t.replace(/<think>[\s\S]*?(<\/think>|$)/g, "").replace(new RegExp("\\[(" + IDS + "|keins)\\]", "gi"), function (m, x) { e = x.toLowerCase(); return ""; }).replace(/\[[a-zäöüß .\d]{0,14}\]/gi, "").replace(/\[[a-zäöüß .\d]{0,14}$/i, "");   // auch erfundene Zeichen wie [stock] nie zeigen
    return { t: t.replace(/^#+\s*/gm, "").replace(/[ \t]+$/gm, "").replace(/\n{3,}/g, "\n\n").trim(), e: e };
  }
  function html(t) {
    var schon = {}, nach = {}, N = K.namen ? K.namen() : {}; if (!K.namen) NB.D().bots.forEach(function (b) { N[b.n] = "#" + (b.off.length ? "trades/" : "bots/") + b.id; }); Object.keys(N).sort(function (a, b) { return b.length - a.length; }).forEach(function (n) { nach[NB.esc(n)] = N[n]; });
    var re = new RegExp("(^|[^\\wäöüÄÖÜß-])(" + (Object.keys(nach).length ? Object.keys(nach) : ["\u0000"]).map(function (n) { return n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }).join("|") + ")(?![\\wäöüß])", "g");
    var zeile = function (z) {
      return NB.esc(z).replace(re, function (m, v, n) { var h = nach[n]; if (schon[h]) return m; schon[h] = 1; return v + '<a href="' + h + '">' + n + "</a>"; })
        .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\*+/g, "").replace(/(^|[\s(>])-(?=\d)/g, "$1\u2212").replace(/(\d) (?=[$%€])/g, "$1\u00a0");
    }, h = "", ul = false;
    t.split(/\n+/).forEach(function (z) { var m = /^\s*[-•*–]\s+(.+)$/.exec(z); if (m) { h += (ul ? "" : "<ul>") + "<li>" + zeile(m[1]) + "</li>"; ul = true; } else { h += (ul ? "</ul>" : "") + "<p>" + zeile(z) + "</p>"; ul = false; } });
    return h + (ul ? "</ul>" : "");
  }
  function stock(e, wort) { var q = NB.ET[e]; return q && NB.Z.e !== e ? '<a class="kizu" href="#' + e + '" style="' + q.css + '"><i class="stock">' + q.nr + "</i>" + (wort || (K.wo ? K.wo(q) : q.nr === "K" ? "Im Keller" : "Im " + q.nr + ". Stock") + " ansehen") + "</a>" : ""; }
  function wiederAb() { var d = new Date(); d.setUTCHours(24, 0, 0, 0); return d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Berlin" }); }
  var FEHLER = {
    bremse: function () { return "Das war etwas zu schnell. Frag bitte in einer Minute noch einmal."; }, limit: function () { return "Die kostenlose KI hat für heute genug geantwortet. Ab " + wiederAb() + " Uhr geht es weiter."; },
    daten: function () { return "Die KI bekommt gerade keine frischen Zahlen. Versuch es in ein paar Minuten noch einmal."; }, netz: function () { return "Die KI ist gerade nicht erreichbar. Prüf dein Internet und versuch es noch einmal."; }, ki: function () { return "Die KI antwortet gerade nicht. Versuch es gleich noch einmal."; }
  };

  // ------------------------------------------------------------ Anzeigen
  function antwortHtml(a, i) {
    var s = sauber(a.t || ""), f = G[i - 1] ? G[i - 1].t : "", letzte = i === G.length - 1;
    if (a.x) return (s.t ? html(s.t) : "") + '<p class="kifehler">' + (FEHLER[a.x] || FEHLER.ki)() + "</p>" + (letzte && a.x !== "limit" ? '<button type="button" class="mehrzeigen" data-nochmal="1">Noch einmal fragen</button>' : "") + stock(rate(f) || K.erst || "trades", "Solange hier selbst nachsehen");
    if (!s.t) return '<p class="kiwarte">' + LAEUFER + "<span>" + (K.wartet || "Schaut im Haus nach") + "</span></p>";
    return html(s.t) + (a.an ? "" : stock(s.e === "keins" ? "" : s.e || rate(f + " " + s.t)));
  }
  function male() {
    neu.hidden = !G.length; fenster.classList.toggle("leer", !G.length);
    liste.innerHTML = G.length ? G.map(function (x, i) { return x.r === "f" ? '<p class="kifrage">' + NB.esc(x.t) + "</p>" : '<div class="kiantwort"' + (x.an ? ' aria-busy="true"' : "") + ">" + antwortHtml(x, i) + "</div>"; }).join("") :
      '<p class="kihallo">Was willst du wissen?</p><ul class="kivor">' + vorschlaege().map(function (v) { return '<li><button type="button" data-frag="' + NB.esc(v) + '">' + NB.esc(v) + "</button></li>"; }).join("") + "</ul>";
  }
  function maleLetzte() {                                                              // waehrend die KI schreibt, nur die letzte Antwort erneuern
    var el = liste.lastElementChild, i = G.length - 1; if (!el || !G[i] || G[i].r !== "a") return male();
    el.innerHTML = antwortHtml(G[i], i); if (G[i].an) el.setAttribute("aria-busy", "true"); else el.removeAttribute("aria-busy");
  }
  var gefragt = 0;
  function nachOben() {                                                                // die Frage steht oben, die Antwort waechst darunter, nichts springt beim Lesen
    var el = liste.lastElementChild, f = el && el.previousElementSibling; if (!f || !G.length) return;
    el.style.minHeight = Math.max(0, liste.clientHeight - f.offsetHeight - 54) + "px"; liste.scrollTop = f.offsetTop - liste.offsetTop - 18;
  }
  function neuMalen() { if (!G.length) return male(); var y = liste.scrollTop, h = liste.lastElementChild ? liste.lastElementChild.style.minHeight : ""; male(); liste.lastElementChild.style.minHeight = h; liste.scrollTop = y; }
  function sende() { $("#kisenden").disabled = !!laeuft || !feld.value.trim(); }
  function hoch() { feld.style.height = "auto"; feld.style.height = Math.min(132, feld.scrollHeight) + "px"; sende(); }
  function merke() { try { sessionStorage.setItem(MERK, JSON.stringify({ g: G.filter(function (x) { return !x.an; }).slice(-20), o: offen })); } catch (e) { } }

  // ------------------------------------------------------------ Fragen
  function paare(bis) { var p = []; for (var i = 0; i + 1 < bis; i++) if (G[i].r === "f" && G[i + 1].r === "a" && !G[i + 1].x) p.push({ r: "f", t: G[i].t }, { r: "a", t: sauber(G[i + 1].t).t.slice(0, 900) }); return p.slice(-6); }
  function lies(r, dazu) {                                                             // Datenstrom der KI: Zeilen mit "data: {...}"
    var teil = function (j) { var c = j.choices && j.choices[0], t = typeof j.response === "string" ? j.response : c && c.delta && typeof c.delta.content === "string" ? c.delta.content : c && c.message && typeof c.message.content === "string" ? c.message.content : ""; if (t) dazu(t); };
    var zeile = function (l) { if (l.slice(0, 5) !== "data:") return; l = l.slice(5).trim(); if (!l || l === "[DONE]") return; var j; try { j = JSON.parse(l); } catch (e) { return; } teil(j); };
    if (/json/.test(r.headers.get("Content-Type") || "")) return r.json().then(teil); if (!r.body || !r.body.getReader) return r.text().then(function (t) { t.split("\n").forEach(zeile); });
    var L = r.body.getReader(), dec = new TextDecoder(), rest = "";
    return (function weiter() { return L.read().then(function (q) { rest += dec.decode(q.value || new Uint8Array(0), { stream: !q.done }); var Z = rest.split("\n"); rest = q.done ? "" : Z.pop(); Z.forEach(zeile); if (!q.done) return weiter(); }); })();
  }
  function mische(a, b) { for (var k in b) a[k] = b[k]; return a; }
  function hole(f, a, verlauf, versuch) {
    var ab = window.AbortController ? new AbortController() : null, uhr = 0, wecker = function () { clearTimeout(uhr); uhr = setTimeout(function () { if (ab) ab.abort(); }, WARTEN); }, L = NB.live, jetzt = Date.now() / 1000; laeuft = { ab: ab, a: a }; a.t = ""; wecker(); sende();
    return fetch(NB.D().ki, { method: "POST", headers: { "Content-Type": "application/json" }, signal: ab ? ab.signal : undefined, body: JSON.stringify(mische({ frage: f, verlauf: verlauf, ort: ort(), versuch: versuch, kurs: L.px && jetzt - L.t < 120 ? Math.round(L.px) : undefined }, K.mit ? K.mit(f, G.slice(0, -2)) : {})) })
      .then(function (r) { if (!r.ok) return r.json().catch(function () { return {}; }).then(function (j) { throw { code: FEHLER[j.fehler] ? j.fehler : "ki" }; }); return lies(r, function (t) { if (a.weg) return; wecker(); a.t += t; maleLetzte(); }); })
      .then(function () { clearTimeout(uhr); if (a.weg) return; if (!sauber(a.t).t) { if (versuch < 2) return hole(f, a, verlauf, versuch + 1); throw { code: "ki" }; } fertig(a); }, function (e) { clearTimeout(uhr); if (a.weg) return; fertig(a, e && e.code || (e && e.name === "AbortError" ? "ki" : "netz")); })
      .catch(function (e) { if (!a.weg) fertig(a, e && e.code || "ki"); });
  }
  function fertig(a, x) { a.an = false; a.x = x; laeuft = null; maleLetzte(); sende(); merke(); laut.textContent = x ? (FEHLER[x] || FEHLER.ki)() : sauber(a.t).t; }
  function frage(f) {
    f = String(f).trim().slice(0, MAX); if (!f || laeuft) return; var v = paare(G.length), a = { r: "a", t: "", an: true }; G.push({ r: "f", t: f }, a); male(); feld.value = ""; hoch(); gefragt = Date.now(); if (finger) feld.blur(); nachOben(); laut.textContent = ""; hole(f, a, v, 0);
  }
  function nochmal() { var i = G.length - 2; if (laeuft || i < 0 || G[i].r !== "f") return; var f = G[i].t; G.length = i; frage(f); }
  function vonVorn() { if (laeuft) { laeuft.a.weg = true; if (laeuft.ab) laeuft.ab.abort(); laeuft = null; } G = []; male(); sende(); merke(); if (!finger) feld.focus(); }

  // ------------------------------------------------------------ Auf und zu
  function masse() {                                                                   // Platz ueber der Bildschirmtastatur, auch auf dem iPad quer
    var v = window.visualViewport, s = fenster.style; if (!v || !offen) { s.removeProperty("--kih"); s.removeProperty("--kiy"); return; } if (v.scale > 1.05) return; s.setProperty("--kih", v.height.toFixed(0) + "px"); s.setProperty("--kiy", v.offsetTop.toFixed(0) + "px"); if (Date.now() - gefragt < 1500) nachOben();
  }
  function sperre() { var zu = offen && !breit(); ["#kopf", "#tafel", "#start"].forEach(function (s) { var el = $(s); if (zu) el.setAttribute("inert", ""); else if (s !== "#start" || !NB.Z.e) el.removeAttribute("inert"); }); fenster.setAttribute("aria-modal", zu ? "true" : "false"); }
  function auf() {
    if (!NB.D().ki || K.braucht && !kann) return; if (/^(file|app):$/.test(location.protocol)) { window.open(SEITE, "_blank", "noopener"); return; }
    if (offen) { feld.focus(); return; } offen = true; if (!G.length) male(); fenster.hidden = false; document.body.classList.add("kiauf"); knopf.setAttribute("aria-expanded", "true"); masse(); sperre(); hoch(); if (G.length) nachOben(); if (finger) $("#kititel").focus({ preventScroll: true }); else feld.focus({ preventScroll: true }); merke();
  }
  function zu(ohneFokus) { if (!offen) return; offen = false; fenster.hidden = true; document.body.classList.remove("kiauf"); knopf.setAttribute("aria-expanded", "false"); masse(); sperre(); merke(); if (!ohneFokus) knopf.focus({ preventScroll: true }); }
  // Die Aktien-Seite braucht die neue Fassung des Dienstes. Kann er noch keine Aktien, bleibt der Knopf weg, statt Falsches zu antworten.
  var kann = null; function faehig() { if (!K.braucht || kann !== null || !NB.D().ki) return; kann = false; fetch(NB.D().ki).then(function (r) { return r.json(); }).then(function (j) { kann = !!(j && j.kann && j.kann.indexOf(K.braucht) >= 0); pruefe(); if (K.bereit) K.bereit(); }).catch(function () { setTimeout(function () { kann = null; faehig(); }, 60000); }); }
  function pruefe() { faehig(); var da = !!NB.D().ki && (!K.braucht || !!kann); knopf.hidden = !da; document.body.classList.toggle("mitki", da); if (!da) zu(true); }

  knopf.addEventListener("click", function () { if (offen) zu(); else auf(); });
  $("#kizu").addEventListener("click", function () { zu(); }); neu.addEventListener("click", vonVorn);
  form.addEventListener("submit", function (ev) { ev.preventDefault(); frage(feld.value); });
  feld.addEventListener("input", hoch); feld.addEventListener("keydown", function (ev) { if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) { ev.preventDefault(); frage(feld.value); } });
  fenster.addEventListener("click", function (ev) {
    var z = ev.target.closest ? ev.target : ev.target.parentNode, q = z.closest("[data-frag]"); if (q) { frage(q.getAttribute("data-frag")); return; } if (z.closest("[data-nochmal]")) { nochmal(); return; }
    if (z.closest("a[href^='#']") && !breit()) zu(true);                              // auf dem Handy erst das Gespraech schliessen, dann faehrt die Seite ins Stockwerk
  });
  addEventListener("keydown", function (ev) { if (ev.key === "Escape" && offen) { ev.stopImmediatePropagation(); ev.preventDefault(); zu(); } }, true);
  if (window.visualViewport) { visualViewport.addEventListener("resize", masse); visualViewport.addEventListener("scroll", masse); }
  addEventListener("resize", function () { if (offen) { masse(); sperre(); } });

  // Kurze Zusammenfassung zu einer Aktie. Kommt eine Zahl vor, die nicht in den Daten steht, oder ein Kaufrat, zeigen wir den Text nicht.
  var faz = {};
  function zahlenOk(t, q) { var Z = {}; (q.match(/\d+(?:[.,]\d+)*/g) || []).forEach(function (z) { Z[z] = 1; }); return (t.match(/\d+(?:[.,]\d+)*/g) || []).every(function (z) { return Z[z] || /^(1|2|3|6|12|200)$/.test(z); }); }
  function fazit(s) {
    var q = K.quelle && K.quelle(s), z = function (t) { var el = $("#kifazit p"), kasten = $("#kifazit"); if (!el || NB.Z.b !== s) return; kasten.hidden = !t; if (t) el.innerHTML = t; };          // immer frisch suchen, die Tafel kann inzwischen neu gezeichnet sein
    if (!K.braucht || !kann || !q) return; var f = faz[s]; if (f && f.q === q) { z(f.t && "<span>" + NB.esc(f.t) + "</span>"); return; } if (f && f.an) { z(LAEUFER_KLEIN); return; }
    faz[s] = { an: 1 }; z(LAEUFER_KLEIN); var t = ""; fetch(NB.D().ki, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ seite: "aktien", auftrag: "fazit", aktien: [s] }) }).then(function (r) { if (!r.ok) throw 0; return lies(r, function (x) { t += x; }); }).then(function () {
      t = sauber(t).t.replace(/\*+/g, "").replace(/\s+/g, " ").trim(); var gut = t.length > 60 && t.length < 900 && zahlenOk(t, q) && !/(solltest|musst|kannst) du[^.]{0,60}(kaufen|verkaufen)|jetzt kaufen|kaufempfehlung|klarer kauf|wird (sicher|bestimmt) steigen/i.test(t); faz[s] = { q: q, t: gut ? t : "" }; z(gut && "<span>" + NB.esc(t) + "</span>");
    }).catch(function () { delete faz[s]; z(""); });
  }
  var LAEUFER_KLEIN = '<span class="leise">Die KI liest gerade alles durch.</span>';

  try { var s = JSON.parse(sessionStorage.getItem(MERK) || "null"); if (s && s.g) { G = s.g.filter(function (x) { return x && (x.r === "f" || x.r === "a") && typeof x.t === "string"; }); male(); } } catch (e) { s = null; }
  pruefe(); window.NBKI = { auf: auf, zu: zu, pruefe: pruefe, ort: function () { if (offen) neuMalen(); }, offen: function () { return offen; }, frage: frage, fazit: fazit };
  if (location.hash === "#ki") { try { history.replaceState("", "", location.pathname + location.search); } catch (e) { } auf(); } else if (s && s.o && breit()) auf();
})();
