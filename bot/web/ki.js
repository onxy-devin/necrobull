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
  var SEITE = K.seite || "https://onxy-devin.github.io/necrobull/krypto.html#ki", MERK = K.merk || "nb_ki", MAX = 400, WARTEN = 75000, offen = false, laeuft = null;
  var G = [];                                                                          // Gespraech: {r: "f" Frage oder "a" Antwort, t: Text, x: Fehler, an: schreibt noch}
  var LAEUFER = '<svg class="laeufer" viewBox="0 0 24 36" aria-hidden="true"><g class="bein"><rect x="8" y="22" width="3.6" height="12" rx="1.8"/></g><g class="bein zwei"><rect x="12.4" y="22" width="3.6" height="12" rx="1.8"/></g><rect x="6" y="11.5" width="12" height="14" rx="5" fill="#fff"/><circle cx="12" cy="6.4" r="5" fill="#f3c9a5"/><path d="M7 6a5 5 0 0 1 10-.4c-2.6.2-4.6-.5-6-2C10.400 5 9 5.900 7 6z" fill="#5a3820"/></svg>';

  // ------------------------------------------------------------ Krypto-Seite: Um welche Muenze geht es? Erst zaehlt, was in der Frage steht, sonst die Muenze, die gerade gewaehlt ist
  var MZ = NB.mz ? { btc: /\b(bitcoins?|btc)\b/i, eth: /\b(ethereums?|eth|ether)\b/i, sol: /\b(solanas?|sol)\b/i } : null;
  function genannt(f) { var u = NB.ueber() || {}; return Object.keys(MZ).filter(function (m) { return MZ[m].test(f) && (m === "btc" || u[m]); }); }
  function muenze(f) { if (!MZ) return null; var g = genannt(f); return g.length === 1 ? g[0] : NB.mz().id; }
  function fremd(f) { return MZ && muenze(f) !== NB.mz().id ? muenze(f) : null; }          // die Frage meint eine andere Muenze als die auf der Seite
  function mitMuenze(f, m, kurz) {                                                       // die KI liest das Wissen zu allen Muenzen, darum steht vor der Frage, welche gemeint ist
    if (!MZ || !m || m === "btc" && (NB.mz().id === "btc" || MZ.btc.test(f)) || genannt(f).length > 1) return f; var z = NB.muenzen[m], L = NB.live, da = !kurz && m === NB.mz().id && L.px && Date.now() / 1000 - L.t < 120;
    return ("Es geht um " + z.n + " (" + z.k + (da ? ", Kurs gerade " + NB.pr(L.px).replace(/\u00a0/g, " ") : "") + "). " + f).slice(0, MAX);
  }

  // ------------------------------------------------------------ Wo ist der Besucher, was koennte er fragen?
  function ort() { return NB.Z.e ? NB.Z.e + (NB.Z.b ? "/" + NB.Z.b : "") : ""; }
  function vorschlaege() {
    if (K.vorschlaege) return K.vorschlaege();
    var e = NB.Z.e, b = NB.Z.b && NB.bot(NB.Z.b), n = b && b.n.replace(/ \(.*/, ""), minus = NB.gesamt().p < 0, m = NB.mz ? NB.mz() : { id: "btc", k: "BTC", n: "Bitcoin" }, u = NB.ueber && NB.ueber() || {}, test = NB.D().bots.some(function (x) { return x.lz; }), nach = { btc: "eth", eth: "sol", sol: "btc" }[m.id];
    if (b) return ["Wie handelt " + n + "?", b.off.length ? (b.off[0].d ? "Warum ist " + n + " gerade " + (b.off[0].d > 0 ? "Long" : "Short") + "?" : "Womit verdient " + n + " Geld?") : "Worauf wartet " + n + "?", test ? "Wie gut war " + n + " im 10-Jahre-Test?" : "Wie viel hat " + n + " bisher verdient?"];
    return {
      trades: ["Welcher Trade läuft gerade am besten?", "Welcher Stop ist am nächsten dran?", "Was heißt Long und Short?"],
      bots: ["Welcher Bot ist vorn und warum?", test ? "Welcher Bot war im 10-Jahre-Test am besten?" : "Sind die Bots besser als einfach " + m.k + " halten?", "Was macht der Münzwurf in der Liste?"],
      risiko: ["Was passiert, wenn " + m.k + " um 10 % fällt?", "Wie viel können die Bots gerade verlieren?", "Was ist ein Stop?"],
      chart: ["Welche Marke ist als Nächstes wichtig?", "Was sagt die 200-Tage-Linie gerade?"],
      news: ["Fass mir die Nachrichten kurz zusammen", "Welche Meldung ist für " + m.k + " am wichtigsten?"],
      termine: ["Welcher Termin kommt als Nächstes?", m.id === "btc" ? "Warum bewegt die Fed den Bitcoin?" : "Warum bewegt die Fed " + m.n + "?"],
      welt: ["Spricht gerade mehr für oder gegen " + m.k + "?", "Was bedeutet Angst und Gier?"],
      buero: ["Wie baue ich einen eigenen Bot?", "Wie steht mein Bot?", "Was ist ein Stop?"],
      archiv: ["Warum sind die alten Regeln im Minus?", "Welche alte Regel war am besten?"]
    }[e] || ["Was ist gerade wichtig?", minus ? "Warum sind die Bots im Minus?" : "Womit verdienen die Bots gerade?", "Wie ist deine Meinung zu " + m.n + "?", nach === "btc" || u[nach] ? "Wie laufen die Bots bei " + NB.muenzen[nach].n + "?" : "Was passiert, wenn " + m.k + " um 10 % fällt?"];
  }
  // Findet das passende Stockwerk, falls die KI keins nennt
  var WORTE = K.worte || [["termine", /termin|fed|inflation|cpi|arbeitsmarkt|zinsentscheid/i], ["news", /nachricht|meldung|news|schlagzeile/i], ["risiko", /risiko|verlier|hebel|fällt|steigt um|absturz|crash|bremse/i], ["welt", /weltlage|stimmung|angst und gier|dollar|börse|s&p|nasdaq|vix|funding|trend/i], ["archiv", /archiv|alte regel|15-minuten/i],
    ["trades", /trade|long|short|stop|einstieg|offen/i], ["bots", /bot|konto|konten|rangliste|gewinn|minus|plus|test/i], ["chart", /chart|marke|linie|kurs|hoch|tief/i]];
  function rate(t) { for (var i = 0; i < WORTE.length; i++) if (WORTE[i][1].test(t)) return WORTE[i][0]; return null; }

  // ------------------------------------------------------------ Text der KI aufbereiten (alles wird maskiert, nichts davon kann Programm werden)
  function ohneGedanken(t) { return t.replace(/<think>[\s\S]*?(<\/think>|$)/g, "").replace(/<\|?channel\|?>\s*(thought|analysis)[\s\S]*?(<\|?channel\|?>|<channel\|>|$)/g, "").replace(/<\|[a-z_]+\|?>/g, ""); }          // Gedanken der KI gehoeren nicht zur Antwort
  function sauber(t) {
    var e = null; t = ohneGedanken(t).replace(new RegExp("\\[(" + IDS + "|keins)\\]", "gi"), function (m, x) { e = x.toLowerCase(); return ""; }).replace(/\[[a-zäöüß .\d]{0,14}\]/gi, "").replace(/\[[a-zäöüß .\d]{0,14}$/i, "");   // auch erfundene Zeichen wie [stock] nie zeigen
    return { t: t.replace(/^#+\s*/gm, "").replace(/[ \t]+$/gm, "").replace(/\n{3,}/g, "\n\n").trim(), e: e };
  }
  function html(t, l, ohne) {
    var schon = {}, nach = {}, N = K.namen ? K.namen() : {}; (l || []).forEach(function (x) { var q = K.zu && K.zu(x); if (q) N[q.n] = q.h; }); if (!K.namen && !ohne) NB.D().bots.forEach(function (b) { N[b.n] = "#" + (b.off.length ? "trades/" : "bots/") + b.id; }); Object.keys(N).sort(function (a, b) { return b.length - a.length; }).forEach(function (n) { nach[NB.esc(n)] = N[n]; });
    var re = new RegExp("(^|[^\\wäöüÄÖÜß-])(" + (Object.keys(nach).length ? Object.keys(nach) : ["\u0000"]).map(function (n) { return n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }).join("|") + ")(?![\\wäöüß])", "g");
    var zeile = function (z) {
      return NB.esc(z).replace(re, function (m, v, n) { var h = nach[n]; if (schon[h]) return m; schon[h] = 1; return v + '<a href="' + h + '">' + n + "</a>"; })
        .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\*+/g, "").replace(/(^|[\s(>])-(?=\d)/g, "$1\u2212").replace(/(\d) (?=[$%€])/g, "$1\u00a0");
    }, h = "", ul = false;
    t.split(/\n+/).forEach(function (z) { var m = /^\s*[-•*–]\s+(.+)$/.exec(z); if (m) { h += (ul ? "" : "<ul>") + "<li>" + zeile(m[1]) + "</li>"; ul = true; } else { h += (ul ? "</ul>" : "") + "<p>" + zeile(z) + "</p>"; ul = false; } });
    return h + (ul ? "</ul>" : "");
  }
  function stock(e, wort) { var q = NB.ET[e]; return q && NB.Z.e !== e ? '<a class="kizu" href="#' + e + '" style="' + q.css + '"><i class="stock">' + q.nr + "</i>" + (wort || (K.wo ? K.wo(q) : q.nr === "K" ? "Im Keller" : "Im " + q.nr + ". Stock") + " ansehen") + "</a>" : ""; }
  function umschalten(m, e) { var q = NB.ET[e] || NB.ET.bots; return '<button type="button" class="kizu" data-muenze="' + m + '" data-zu="' + (NB.ET[e] ? e : "") + '" style="' + q.css + '"><i class="stock">' + q.nr + "</i>Auf " + NB.muenzen[m].n + " umschalten</button>"; }
  function ansehen(l) { var v = K.vergleich && K.vergleich(l), q = NB.ET.analyse; return (v ? '<a class="kizu" href="' + v + '" style="' + q.css + '"><i class="stock">' + q.nr + "</i>Nebeneinander vergleichen</a>" : "") + l.slice(0, 3).map(ansehenEine).join(""); }
  function ansehenEine(s) { var q = K.zu && K.zu(s), e = NB.ET.analyse; return q && e && NB.Z.b !== s ? '<a class="kizu" href="' + q.h + '" style="' + e.css + '"><i class="stock">' + e.nr + "</i>" + NB.esc(q.n) + " ansehen</a>" : ""; }
  function nachfragen(l) {                                                                  // kurze Knoepfe unter der letzten Antwort, schon Gefragtes faellt weg
    if (!K.nach || !l || !l.length) return ""; var da = G.map(function (x) { return x.r === "f" ? roh(x.t) : ""; }), n = K.nach(l).filter(function (x) { return da.indexOf(roh(x)) < 0; }).slice(0, 3); return n.length ? '<ul class="kinach">' + n.map(function (v) { return '<li><button type="button" data-frag="' + NB.esc(v) + '">' + NB.esc(v) + "</button></li>"; }).join("") + "</ul>" : "";
  }
  function wiederAb() { var d = new Date(); d.setUTCHours(24, 0, 0, 0); return d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Berlin" }); }
  var FEHLER = {
    bremse: function () { return "Das war etwas zu schnell. Frag bitte in einer Minute noch einmal."; }, limit: function () { return "Das weiß nur die KI, und ihre kostenlosen Fragen für heute sind verbraucht. Ab " + wiederAb() + " Uhr ist sie wieder da. Diese Fragen beantworte ich dir auch jetzt:"; },
    daten: function () { return "Die KI bekommt gerade keine frischen Zahlen. Versuch es in ein paar Minuten noch einmal."; }, netz: function () { return "Die KI ist gerade nicht erreichbar. Prüf dein Internet und versuch es noch einmal."; }, ki: function () { return "Die KI antwortet gerade nicht. Versuch es gleich noch einmal."; }
  };

  // ------------------------------------------------------------ Anzeigen
  function wartetext(a) { var n = a.ab ? Math.round((Date.now() - a.ab) / 1000) : 0; return n < 4 ? (K.wartet || "Schaut im Haus nach") : "Denkt gründlich nach, " + n + "\u00a0Sekunden"; }
  setInterval(function () { var a = G[G.length - 1]; if (!offen || !a || !a.an || sauber(a.t || "").t) return; var el = $(".kiwarte span", liste); if (el) el.textContent = wartetext(a); }, 1000);
  function notiz(x, schon) { var l = x === "limit", g = x === "bremse" ? "Das ging der KI etwas zu schnell." : "Die KI ist gerade nicht erreichbar."; return schon ? "Antwort der Seite. " + (l ? "Die KI ist ab " + wiederAb() + " Uhr wieder da." : g) : (l ? "Die kostenlose KI ist für heute verbraucht und antwortet ab " + wiederAb() + " Uhr wieder." : g) + " Diese Antwort kommt direkt von der Seite, aus den gleichen Zahlen."; }
  function antwortHtml(a, i) {
    var s = sauber(a.t || ""), f = G[i - 1] ? G[i - 1].t : "", l = G[i - 1] && G[i - 1].l || [], letzte = i === G.length - 1;
    if (a.x) return (s.t ? html(s.t) : "") + '<p class="kifehler">' + (FEHLER[a.x] || FEHLER.ki)() + "</p>" + (letzte && a.x === "limit" ? '<ul class="kinach">' + vorschlaege().slice(0, 4).map(function (v) { return '<li><button type="button" data-frag="' + NB.esc(v) + '">' + NB.esc(v) + "</button></li>"; }).join("") + "</ul>" : letzte ? '<button type="button" class="mehrzeigen" data-nochmal="1">Noch einmal fragen</button>' : "") + stock(rate(f) || K.erst || "trades", "Solange hier selbst nachsehen");
    if (!s.t) return '<p class="kiwarte">' + LAEUFER + "<span>" + wartetext(a) + "</span></p>";
    var e = s.e === "keins" ? "" : s.e || rate(f + " " + s.t), fm = f && fremd(f); return html(s.t, l, fm) + (a.selbst ? '<p class="kinote">' + notiz(a.selbst, G.slice(0, i).some(function (x) { return x.selbst; })) + "</p>" : "") + (a.an ? "" : leseKnopf(i) + (K.link && f && K.link(f) || "") + (K.link && f && K.link(f) ? "" : K.karten ? K.karten(l, f) + (l.length ? "" : stock(e)) : l.length && (e === "analyse" || !e) ? ansehen(l) : fm ? umschalten(fm, e) : stock(e)) + (letzte && a.selbst && a.selbst !== "limit" ? '<button type="button" class="mehrzeigen" data-nochmal="1">Noch einmal die KI fragen</button>' : "") + (letzte ? nachfragen(l) : ""));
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
  function paare(bis) { var p = []; for (var i = 0; i + 1 < bis; i++) if (G[i].r === "f" && G[i + 1].r === "a" && !G[i + 1].x) p.push({ r: "f", t: mitMuenze(G[i].t, G[i].m, true) }, { r: "a", t: sauber(G[i + 1].t).t.slice(0, 900) }); return p.slice(-6); }
  function lies(r, dazu, lebt) {                                                             // Datenstrom der KI: Zeilen mit "data: {...}"
    var teil = function (j) { if (j.fehler) throw { code: FEHLER[j.fehler] ? j.fehler : "ki" }; if (j.puls && lebt) lebt(); var c = j.choices && j.choices[0], t = typeof j.response === "string" ? j.response : c && c.delta && typeof c.delta.content === "string" ? c.delta.content : c && c.message && typeof c.message.content === "string" ? c.message.content : "", d = c && c.delta; if (t) dazu(t); else if (lebt && d && (d.reasoning_content || d.reasoning)) lebt(); };
    var zeile = function (l) { if (l.slice(0, 5) !== "data:") return; l = l.slice(5).trim(); if (!l || l === "[DONE]") return; var j; try { j = JSON.parse(l); } catch (e) { return; } teil(j); };
    if (/json/.test(r.headers.get("Content-Type") || "")) return r.json().then(teil); if (!r.body || !r.body.getReader) return r.text().then(function (t) { t.split("\n").forEach(zeile); });
    var L = r.body.getReader(), dec = new TextDecoder(), rest = "";
    return (function weiter() { return L.read().then(function (q) { rest += dec.decode(q.value || new Uint8Array(0), { stream: !q.done }); var Z = rest.split("\n"); rest = q.done ? "" : Z.pop(); Z.forEach(zeile); if (!q.done) return weiter(); }); })();
  }
  function mische(a, b) { for (var k in b) a[k] = b[k]; return a; }
  function zusatz(f) { try { return K.mit ? K.mit(f, G.slice(0, -2)) : {}; } catch (e) { if (window.console) console.error(e); return {}; } }
  // Kleinigkeiten (Hallo, Danke, „Was ist ein Stop?“) stehen schon fertig auf der Seite. Dafuer wird keine KI verbraucht, und die Antwort ist sofort da.
  // Fragen zur Seite selbst (als App ablegen, hell und dunkel) sind auf allen drei Seiten gleich und brauchen keine KI
  function zurSeite(f) {
    var s = roh(f), app = /(als|eine|die|zur) app .*(iphone|ipad|handy|telefon|home|install|ablegen|legen|laden|lade|runterlad|herunterlad|bekomm|krieg|hol|mach|speicher)|(iphone|ipad|handy|telefon|home|seite|necrobull|install\w*|ablegen|laden|lade) .*(als app|eine app|die app|zur app)|home (bildschirm|screen)|homescreen|startbildschirm/;
    if (app.test(s) && !/(trade republic|scalable|broker|aktie)/.test(s)) return { t: window.NBAPP && NBAPP.app ? "Du nutzt die Seite gerade schon als App." : "So legst du die Seite auf diesem Gerät als App ab:\n" + (window.NBAPP ? NBAPP.text() : "") + "\nAuf der Startseite „Heute“ zeigt dir „NecroBull als App ablegen“ den Weg mit einem Pfeil.", e: "" };
    if (/(helle[nrsm]?|dunkle[nrsm]?|hell|dunkel) (modus|design|ansicht|hintergrund|farben)|dark ?mode|light ?mode|(nacht|tag|dunkel|hell)modus|(seite|hintergrund|alles|app) .*(heller|hell|dunkler|dunkel|weiss|weiß) /.test(s) && !/(aktie|chart|kerze|hotel|zimmer|bot )/.test(s)) return { t: "Das stellst du bei „Aussehen“ ein: Dunkel, Hell oder Automatisch. Am Handy steht es ganz unten auf jeder Startseite, am Computer ist es das Zeichen oben rechts. Die Wahl gilt für alle Seiten auf diesem Gerät.", e: "" };
    return null;
  }
  function sofort(f) {
    var zs = zurSeite(f); if (zs) return Promise.resolve(zs);
    if (NB.Z.b && /\b(er|ihn|ihm|der|dieser|hier)\b/i.test(f)) return Promise.resolve(null);
    return holeWissen(MZ ? muenze(f) : null).then(function (j) { var r = roh(f), t = null; (j.woerter || []).forEach(function (x) { x[0].split(/[?!]/).forEach(function (q) { q = roh(q); if (!t && q.length > 4 && r.indexOf(q) >= 0 && r.length <= q.length + 9) t = { t: x[1], e: x[2] || "" }; }); }); return t; }).catch(function () { return null; });
  }
  // Bitcoin-Seite: Die KI kennt je Bot nur eine Zeile. Der Absatz zum gefragten Bot, die Zahlen einer anderen Muenze und die fertige Antwort der Seite gehen als Auskunft im Verlauf mit.
  function beilage(f) {
    if (K.wissen || K.selbst) return Promise.resolve([]); var m = MZ ? muenze(f) : "btc", vor = G[G.length - 4], ff = vor && vor.r === "f" && roh(f).trim().split(" ").length < 6 && /^ (und|aber|warum|wieso|weshalb|auch|wieviel|wie viel|wann|seit) /.test(roh(f)) && !(MZ && genannt(f).length) ? f + " " + vor.t : f, z = m === "btc" ? null : NB.muenzen[m];
    return Promise.all([holeWissen(m).catch(function () { return null; }), ausWissen(f).catch(function () { return null; })]).then(function (x) {
      var j = x[0], a = x[1], P = [], da = {}, wort = z ? " zu " + z.n : "", dazu = function (t, s) { if (s && P.length < 4) P.push({ r: "f", t: "Auskunft der Seite" + wort + (t ? ", " + t : "") }, { r: "a", t: s.slice(0, 900) }); };
      if (j) ff.split(/ oder | und | vs\.? |, | als /).concat([ff]).forEach(function (q) { var id = botId(q, j); if (!id || da[id]) return; da[id] = 1; var i = j.lage.indexOf("\n## " + j.bots[id]); if (i < 0) return; dazu(j.bots[id], j.lage.slice(i + 4, (j.lage.indexOf("\n## ", i + 4) + 1 || j.lage.length + 1) - 1).split("\n# ")[0]); });
      if (a && a.t) dazu("", a.t); if (z && j) dazu("Lage", ["\n# " + z.n, "\n# Alle Bots", "\n# Rangliste"].map(function (k) { var i = j.lage.indexOf(k); return i < 0 ? "" : j.lage.slice(i + 1, j.lage.indexOf("\n# ", i + 3)).slice(0, 300); }).join("\n")); return P;
    }).catch(function () { return []; });
  }
  function hole(f, a, verlauf, versuch) {
    if (versuch) return holeAlt(f, a, verlauf, versuch); laeuft = { ab: null, a: a }; sende();
    return sofort(f).then(function (r) { if (a.weg) return; if (r) { a.t = r.t + (r.e ? "\n[" + r.e + "]" : ""); return fertig(a); } return beilage(f).then(function (b) { if (!a.weg) return holeAlt(f, a, b.concat(verlauf.slice(-(6 - b.length))), 0); }); });
  }
  function holeAlt(f, a, verlauf, versuch) {                                                  // K.vorab: die Seite sucht und rechnet erst selbst, die KI bekommt das Ergebnis dazu
    if (!K.vorab || versuch) return holeKi(f, a, verlauf, versuch); laeuft = { ab: null, a: a }; sende(); return K.vorab(f).catch(function () { }).then(function () { if (!a.weg) return holeKi(f, a, verlauf, 0); });
  }
  function holeKi(f, a, verlauf, versuch) {
    if (K.immer && !kann) { var nur = zusatz(f), vf = G[G.length - 2]; if (vf && vf.r === "f") { vf.l = nur.aktien || []; vf.b = NB.Z.b || ""; } laeuft = { ab: null, a: a }; return ohneKi(f, a, nur.aktien || [], "ki"); }          // der Dienst kennt diese Seite noch nicht: Die Seite antwortet selbst
    var ab = window.AbortController ? new AbortController() : null, uhr = 0, wecker = function () { clearTimeout(uhr); uhr = setTimeout(function () { if (ab) ab.abort(); }, WARTEN); }, L = NB.live, jetzt = Date.now() / 1000, mit = zusatz(f), fr = G[G.length - 2]; if (fr && fr.r === "f") { fr.l = mit.aktien || []; fr.b = NB.Z.b || ""; } laeuft = { ab: ab, a: a }; a.t = ""; wecker(); sende();
    return fetch(NB.D().ki, { method: "POST", headers: { "Content-Type": "application/json" }, signal: ab ? ab.signal : undefined, body: JSON.stringify(mische({ frage: mitMuenze(f, muenze(f)), verlauf: verlauf, ort: ort(), versuch: versuch, kurs: L.px && jetzt - L.t < 120 && !(MZ && NB.mz().id !== "btc") ? Math.round(L.px) : undefined }, mit)) })
      .then(function (r) { if (!r.ok) return r.json().catch(function () { return {}; }).then(function (j) { throw { code: FEHLER[j.fehler] ? j.fehler : "ki" }; }); return lies(r, function (t) { if (a.weg) return; wecker(); a.t += t; maleLetzte(); }, wecker); })
      .then(function () { clearTimeout(uhr); if (a.weg) return; if (!sauber(a.t).t) { if (versuch < 3) return holeKi(f, a, verlauf, versuch + 1); throw { code: "ki" }; } fertig(a); }, function (e) { clearTimeout(uhr); if (a.weg) return; return ohneKi(f, a, mit.aktien || [], e && e.code || (e && e.name === "AbortError" ? "ki" : "netz")); })
      .catch(function (e) { if (!a.weg) return ohneKi(f, a, mit.aktien || [], e && e.code || "ki"); });
  }
  // Die KI kann gerade nicht (Tageskontingent leer, kein Netz): Haeufige Fragen beantwortet die Seite selbst, mit den gleichen geprueften Zahlen.
  function ohneKi(f, a, l, x) {
    a.t = ""; return Promise.resolve(K.selbst ? K.selbst(f, l) : null).then(function (r) { return r || ausWissen(f); }).catch(function () { return null; }).then(function (r) {
      if (a.weg) return; if (!r || !r.t) return fertig(a, x); a.t = r.t + (r.e ? "\n[" + r.e + "]" : ""); a.selbst = x; fertig(a);
    });
  }
  var KURZ = {}; "aber alle als auch auf aus bei bin bist dann das dass dein deine dem den der des die dir doch du ein eine einen einer er es fuer gerade gib habe hab hast ich ihr im in ist ja jetzt kann kannst kein mal man mein mich mir mit nach nicht noch nur ob oder schon sein sich sie sind so soll sollte und uns vom von vor war was welche welcher welches wenn wer wie wird wo zu zum zur ueber um am an heute eigentlich denn denken sagen bedeutet bedeuten heisst heissen meint genau bitte erklaer erklaere erklaeren mir uns".split(" ").forEach(function (w) { KURZ[w] = 1; });
  function stamm(t) { return t.toLowerCase().replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss").replace(/[^a-z0-9]+/g, " ").trim().split(" ").filter(function (w) { return w.length > 1 && !KURZ[w]; }).map(function (w) { w = w === "btc" ? "bitcoin" : w; return w.length > 5 ? w.slice(0, 5) : w; }); }
  var WISSEN = {};
  function holeWissen(m) { var d = K.wissen || (m && m !== "btc" ? "ki-" + m + ".json" : "ki.json"); if (!WISSEN[d]) WISSEN[d] = fetch(d, { cache: "no-cache" }).then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (j) { if (j.lang) j.lage = j.lang; setTimeout(function () { delete WISSEN[d]; }, 300000); return j; }, function (e) { delete WISSEN[d]; throw e; }); return WISSEN[d]; }
  // Alle Muster weiter unten kennen nur die Woerter "Bitcoin" und "BTC". Bei einer anderen Muenze werden Frage und Wissen vorher umbenannt und die Antwort danach zurueck. Wo wirklich Bitcoin gemeint ist, steht solange ein Platzhalter.
  function alsBtc(t, z) { return t.replace(/Bitcoin/g, "\ue001").replace(/bitcoin/g, "\ue003").replace(/\bBTC\b/g, "\ue002").split(z.n).join("Bitcoin").replace(new RegExp("\\b" + z.k + "\\b", "g"), "BTC"); }
  function zurueck(t, z) { if (z) t = t.replace(/Bitcoin/g, z.n).replace(/\bBTC\b/g, z.k); return t.replace(/\ue001/g, "Bitcoin").replace(/\ue003/g, "bitcoin").replace(/\ue002/g, "BTC"); }
  function vergleich(l) {                                                               // mehrere Muenzen nebeneinander, aus dem kurzen Ueberblick der Seite
    var U = NB.ueber(), q = function (v, n) { return (v < 0 ? "-" : "+") + Math.abs(v).toFixed(n === undefined ? 1 : n).replace(".", ",") + " %"; }, kurs = function (v) { return v < 1000 ? v.toFixed(2).replace(".", ",") + " $" : String(Math.round(v)).replace(/(\d)(?=(\d{3})+$)/g, "$1.") + " $"; }; l = l.filter(function (m) { return U && U[m]; }); if (l.length < 2) return null;
    var B = l.slice().sort(function (a, b) { return U[b].eq / U[b].st - U[a].eq / U[a].st; }), H = l.filter(function (m) { return U[m].h !== null; }).sort(function (a, b) { return U[b].h - U[a].h; }), n = function (m) { return NB.muenzen[m].n; };
    return { e: "bots", t: "Hier steht es nebeneinander:\n" + l.map(function (m) { var x = U[m]; return "- " + n(m) + ": " + kurs(x.px) + (x.chg === null ? "" : ", in 24 Stunden " + q(x.chg)) + ", großer Trend " + (x.tr > 0 ? "aufwärts" : x.tr < 0 ? "abwärts" : "gemischt") + ". Die Bots stehen bei " + q(100 * (x.eq / x.st - 1)) + (x.h === null ? "" : ", einfach halten brachte " + q(x.h)); }).join("\n") +
      "\nAm besten handeln die Bots gerade " + n(B[0]) + "." + (H.length > 1 ? " Wer nur hält, lag seit dem Start mit " + n(H[0]) + " vorn." : "") + " Das kann sich schnell drehen. Alles ist Spielgeld, und welche Münze besser wird, weiß niemand." };
  }
  function ausWissen(f) {
    if (!MZ) return sucheWissen(f, null, null); var g = genannt(f), m = muenze(f), z = m === "btc" ? null : NB.muenzen[m], weit = m !== NB.mz().id;
    if (g.length > 1 || /\b(welche[rs]?|beste[rn]?|alle|drei|vergleiche?|andere[nr]?|jede)\b.{0,24}\b(m[uü]nzen?|coins?|kryptos?|kryptow[aä]hrung\w*)\b/i.test(f)) { var v = vergleich(g.length > 1 ? g : Object.keys(NB.muenzen)); if (v) return Promise.resolve(v); }
    return Promise.all([holeWissen(m), weit ? NB.daten(m).catch(function () { return null; }) : NB.D()]).then(function (x) {
      var j = z ? JSON.parse(alsBtc(JSON.stringify(x[0]), z)) : x[0]; return sucheWissen(z ? f.replace(new RegExp(MZ[m].source, "gi"), "Bitcoin") : f, j, x[1], weit);
    }).then(function (r) { if (r && r.t) r.t = zurueck(r.t, z); return r; });
  }
  function roh(t) { return " " + t.toLowerCase().replace(/[^a-z0-9äöüß]+/g, " ").trim() + " "; }
  function sucheWissen(f, fertigesWissen, DD, weit) {                                       // sucht unter den fertigen Antworten der Seite die, deren Frage am besten passt
    return (fertigesWissen ? Promise.resolve(fertigesWissen) : holeWissen()).then(function (j) {
      var w = stamm(f), L = (j.woerter || []).map(function (x) { return { f: x[0], t: x[1], e: x[2] || "", wort: 1 }; }), re = /Frage: (.+)\nAntwort: (.+)\n\[([a-z]+)\]/g, m, best = null; while ((m = re.exec(j.lage || ""))) L.push({ f: m[1], t: m[2], e: m[3] });
      L.forEach(function (q) { q.f.split(/[?!]/).forEach(function (teil) { if (!best && teil.trim() && roh(f).indexOf(roh(teil)) >= 0 && (K.selbst || !/^ (warum|wieso|weshalb) /.test(roh(f)) || /^ warum /.test(roh(teil)))) best = { p: 2, q: q }; }); });
      if (!K.selbst && !best) { var fr = ausFrage(f, j, L, DD, weit); if (fr) return fr; }
      var begriff = /\bwas (ist|sind|hei(ss|ß)t|bedeutet|meint)\b|erkl[aä]r|versteh|bedeutung/i.test(f) || w.length < 3;
      L.forEach(function (q) { if (q.wort && !begriff && /^Was (ist|sind|heißt|bedeutet)/.test(q.f)) return; q.f.split(/[?!]/).forEach(function (teil) { var z = stamm(teil); if (!z.length || !w.length) return; var n = w.filter(function (x) { return z.indexOf(x) >= 0; }).length, p = n / w.length * .65 + n / z.length * .35; if (n && (!best || p > best.p)) best = { p: p, q: q }; }); });
      var a = best && { t: best.q.t, e: best.q.e }; if (K.selbst) return a && best.p >= .5 ? a : null; return a && best.p >= .75 ? a : ausBot(f, j) || ausAbschnitt(f, j) || (a && best.p >= .5 ? a : null);
    });
  }
  // Bitcoin-Seite: Worum geht es? Jedes Muster fuehrt zu einer fertigen Antwort oder zu einem Stueck aus dem Wissenstext. Das erste, das passt, zaehlt.
  function rsi(K) { var g = 0, v = 0, i, d; if (K.length < 30) return null; for (i = 1; i <= 14; i++) { d = K[i] - K[i - 1]; if (d > 0) g += d; else v -= d; } g /= 14; v /= 14; for (; i < K.length; i++) { d = K[i] - K[i - 1]; g = (g * 13 + Math.max(d, 0)) / 14; v = (v * 13 + Math.max(-d, 0)) / 14; } return v ? 100 - 100 / (1 + g / v) : 100; }
  function ausFrage(f, j, L, DD, weit) {
    var schl = function (t) { return " " + t.toLowerCase().replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss").replace(/(\d)[.](\d{3})(?!\d)/g, "$1$2").replace(/(\d+) ?(k|tausend)\b/g, "$1000").replace(/[^a-z0-9%]+/g, " ").trim() + " "; }, s = schl(f), vor = G[G.length - 4];
    if (vor && vor.r === "f" && s.trim().split(" ").length <= 4 && /^ (und|aber|warum|wieso|weshalb|auch|heute|seit) /.test(s) && !/bitcoin|btc|bot/.test(s)) s = schl(f + " " + vor.t);          // "Und warum?" meint die Frage davor
    var l = "\n" + (j.lage || ""), T = function (k) { var i = l.indexOf("\n# " + k); if (i < 0) return ""; var e = l.indexOf("\n# ", i + 3); return l.slice(l.indexOf("\n", i + 1) + 1, e < 0 ? l.length : e).trim(); }, zeile = function (t, re) { return t.split("\n").filter(function (x) { return re.test(x); })[0] || ""; }, m,
      A = function (k) { var q = L.filter(function (x) { return x.f.indexOf(k) === 0; })[0]; return q ? { t: q.t, e: q.e } : null; }, R = function (t, e) { t = t.replace(/ {2,}/g, " ").trim(); return t ? { t: t, e: e } : null; }, alle = T("Alle Bots"), tag = zeile(alle, /letzten 24 Stunden/), woche = zeile(alle, /letzten 7 Tagen/), kurs = zeile(T("Bitcoin"), /^Kurs/), trend = zeile(T("Bitcoin"), /^Gro.er Trend/), halten = zeile(alle, /^Zum Vergleich/), offen = T("Offene Trades").split("\n")[0].replace(/ Der beste zuerst:$/, ""), grund = T("Warum das"), rang = T("Rangliste").split("\n"),
      tp = function (v) { return v < 1000 ? v.toFixed(2).replace(".", ",") + " $" : String(Math.round(v)).replace(/(\d)(?=(\d{3})+$)/g, "$1.") + " $"; }, zl = function (t) { return +t.replace(/\./g, "").replace(",", "."); },
      px = !weit && NB.live && NB.live.px && Date.now() / 1000 - NB.live.t < 120 ? NB.live.px : 0, live = px ? "BTC steht gerade bei " + tp(px) + "." : "", steht = kurs ? live ? live + kurs.replace(/^Kurs: [\d.,]+ \$\./, "") : kurs.replace(/^Kurs: ([\d.,]+ \$)\./, "BTC steht gerade bei $1.") : live;
    var warum = /(warum|wieso|weshalb|woran|wie kommt|grund) /.test(s), btc = /(bitcoin|btc|kurs|coin|markt|krypto) /.test(s), bots = / (bot|bots|konto|konten|strategie|strategien|trader|ihr|wir|euch|uns|die seite) /.test(s), ich = / (ich|man|mein|mir) /.test(s), id = botId(f, j);
    if (window.NBBuero && !weit) { var eb = NBBuero.auskunft(s, schl); if (eb) return R(eb, "buero"); }          // der eigene Bot des Besuchers: Den kennt nur diese Seite, nicht die KI
    if (/(muenzwurf|zufall) .*(besser|gut|was|warum)|(besser|gut|was|warum) .*(muenzwurf|zufall)/.test(s)) return A("Ist der Münzwurf"); if (id || / (alte|alten|alter|archiv|keller) |15 minuten/.test(s)) return null;
    var BB = DD && DD.bots || [], z1 = function (v, n) { return (v < 0 ? "-" : "+") + Math.abs(v).toFixed(n).replace(".", ","); };
    if (/(beste[rnsm]?|besten|schlechteste[rnsm]?|schlechtesten|groesste[rnsm]?|hoechste[rnsm]?) .{0,14}(trade|trades|einzelgewinn|geschaeft|geschaefte) /.test(s) && !/ (bot|bots) /.test(s) && BB.length) {
      var tr = [], uebel = /schlecht/.test(s) || /groesste/.test(s) && /verlust/.test(s); BB.forEach(function (b) { (b.tr || []).forEach(function (x) { tr.push([x[6], b.n, x]); }); }); tr.sort(function (a, b) { return uebel ? a[0] - b[0] : b[0] - a[0]; });
      if (tr.length > 2) return R((uebel ? "Das sind die schlechtesten" : "Das sind die besten") + " fertigen Trades:\n" + tr.slice(0, 3).map(function (t) { var x = t[2]; return "- " + t[1] + ": " + (x[1] > 0 ? "Long" : x[1] < 0 ? "Short" : "Kauf und Short zugleich") + " von " + tp(x[2]) + " auf " + tp(x[3]) + ", Ergebnis " + z1(x[6], 2) + " $, beendet am " + new Date(x[4] * 1000).toLocaleDateString("de-DE", { day: "numeric", month: "long", timeZone: "Europe/Berlin" }) + "."; }).join("\n") + "\nVon " + tr.length + " fertigen Trades waren " + (tr.filter(function (t) { return t[0] > 0; }).length || "keine") + " im Plus. Alles ist Spielgeld.", "trades");
    }
    if (/(welche[rsn]?|wer|wie viele) .*(im plus|im gruenen|im minus|im roten) /.test(s) && BB.length) {
      var rot = /(minus|roten) /.test(s), Q = BB.filter(function (b) { return rot ? b.p < -.005 : b.p > .005; }).sort(function (a, b) { return rot ? a.p - b.p : b.p - a.p; });
      return R((Q.length ? "Im " + (rot ? "Minus" : "Plus") + (Q.length === 1 ? " ist gerade 1" : " sind gerade " + Q.length) + " von " + BB.length + " Bots: " + Q.map(function (b) { return b.n + " " + z1(b.pc, 1) + " %"; }).join(", ") + "." : "Gerade ist kein Bot im " + (rot ? "Minus" : "Plus") + ".") + (Q.some(function (b) { return b.id === "muenze"; }) ? " Der Münzwurf entscheidet zufällig und dient nur zum Vergleich." : "") + " Alles ist Spielgeld.", "bots");
    }
    if (/ grid( bot| bots| strategie)? /.test(s) && !/ (spot|future|futures) /.test(s)) { var gr = BB.filter(function (b) { return b.id === "spotgrid" || b.id === "futgrid"; }); if (gr.length === 2) return R("Hier gibt es zwei Grid-Bots:\n" + gr.map(function (b) { return "- " + b.n + ": " + b.kurz + " Stand: " + (b.nt || Math.abs(b.pc) >= .05 ? z1(b.pc, 1) + " %, " : "") + (b.nt ? b.nt + (b.nt === 1 ? " fertiger Trade" : " fertige Trades") : "noch kein Trade") + "."; }).join("\n") + "\nFrag mich nach einem davon, dann erkläre ich ihn genauer.", "bots"); }
    if ((/(ueberkauft|ueberverkauft)/.test(s) || / rsi /.test(s)) && DD && DD.k1) { var rw = rsi(DD.k1.map(function (k) { return k[4]; })); if (rw !== null) return R("Der RSI misst von 0 bis 100, wie schnell der Kurs zuletzt gestiegen oder gefallen ist. Über 70 gilt als überkauft, unter 30 als überverkauft. Bei Bitcoin liegt er auf Tagesbasis gerade bei etwa " + Math.round(rw) + ". " + (rw >= 70 ? "BTC ist also schnell gestiegen, danach kommt oft eine Pause." : rw <= 30 ? "BTC ist also schnell gefallen, danach kommt oft eine Erholung." : "BTC ist also weder das eine noch das andere.") + " Allein ist das kein Signal zum Kaufen oder Verkaufen.", "kurs"); }
    if (/ (bullenmarkt|baerenmarkt|bullrun|bull run|bullen) /.test(s) && !/(was (ist|heisst|bedeutet)|erklaer)/.test(s)) { var gt = zeile(T("Weltlage"), /Gro.er Trend/).replace(/^- /, ""); return R("Wann der nächste Bullenmarkt kommt, weiß niemand. Viele sprechen davon, wenn BTC länger über seiner 200-Tage-Linie liegt. Stand jetzt: " + (gt || trend), "welt"); }
    if (/(wer|von wem|wem) .*(seite|website|webseite|projekt|bots) .*(gemacht|gebaut|programmiert|erstellt|entwickelt|betreibt|gehoert)|(wer|von wem|wem) (hat|betreibt|gehoert) .*(seite|website|webseite|projekt)/.test(s)) return R("Das ist ein privates Projekt zum Lernen. Alle Bots handeln nur mit Spielgeld, und die Seite verdient kein Geld.", "bots");
    if (/ (sicherste[nrsm]?|sichersten|ruhigste[nrsm]?|ruhigsten|risikoaermste[nrsm]?) |(wenigste|kleinste|geringste|niedrigste|am wenigsten)[nrsm]? risiko/.test(s) && /(bot|bots|strategie|strategien|regel|regeln|welche|welcher|trader) /.test(s)) { var SI = BB.filter(function (b) { return b.lz && b.lz.dd && b.id !== "muenze"; }).sort(function (a, b) { return a.lz.dd - b.lz.dd; }).slice(0, 3); if (SI.length === 3) return R("Ganz sicher ist keine. Im Test mit echten Kursen ab 2017 fielen diese Bots zwischendurch am wenigsten:\n" + SI.map(function (b) { return "- " + b.n + ": größter Rückgang " + Math.round(b.lz.dd) + " %, dafür " + z1(b.lz.pa, 1) + " % im Jahr"; }).join("\n") + "\nDer Test ist keine Garantie für die Zukunft.", "bots"); }
    if (/(warum|wieso|weshalb) .*(handel\w*|trade\w*|kauf\w*|macht|machen|passiert) .*(nicht|nichts|kein\w*) /.test(s) && !btc) { var nx = T("Nächste Einstiege").replace(/\.$/, "").split(/, (?=[A-ZÄÖÜ0-9])/).slice(0, 3); return R("Ein Bot handelt nur, wenn seine Regel zutrifft, sonst wartet er. " + offen + (nx[0] ? " Am nächsten an einem neuen Einstieg sind:\n" + nx.map(function (x) { return "- " + x; }).join("\n") : ""), "trades"); }
    var kj = px || zl((/([\d.,]+) \$/.exec(kurs) || [0, "0"])[1]);
    if ((m = / (?:auf|unter|ueber|bei|bis|zu) (\d{1,6}) (?!prozent|%)/.exec(s)) && /(wenn|falls|passiert|faellt|steigt|sinkt|crash|geht|waere)/.test(s) && +m[1] > kj * .1 && +m[1] < kj * 10) {
      var z = +m[1], ri = T("Risiko"), pu = [], re = /([\d.,]+) \$: ([+-]?[\d.]+) \$/g, r0 = zeile(ri, /^Das Gleiche/), x; while ((x = re.exec(r0))) pu.push([zl(x[1]), x[2]]); pu.sort(function (a, b) { return Math.abs(a[0] - z) - Math.abs(b[0] - z); });
      var jetzt = kj, st = zeile(ri, z < jetzt ? /^Fällt BTC, greifen/ : /^Steigt BTC, greifen/), weg = [], r2 = /([A-ZÄÖÜ0-9][^,:]*?) bei ([\d.,]+) \$/g; while ((x = r2.exec(st.replace(/^[^:]*: /, "")))) { var w2 = zl(x[2]); if (z < jetzt ? w2 >= z : w2 <= z) weg.push(x[1].trim()); }
      if (pu.length && Math.abs(pu[0][0] - z) < z * .04) return R("Springt BTC auf " + String(pu[0][0]).replace(".", ",").replace(/(\d)(?=(\d{3})+$)/g, "$1.") + " $, " + (/^-/.test(pu[0][1]) ? "verlieren" : "gewinnen") + " alle Konten zusammen etwa " + pu[0][1].replace(/^[+-]/, "") + " $ Spielgeld. " + (weg.length ? "Auf dem Weg dahin " + (weg.length > 1 ? "enden die Trades von " + weg.slice(0, -1).join(", ") + " und " + weg[weg.length - 1] : "endet der Trade von " + weg[0]) + " am Stop." : "Kein Stop greift auf dem Weg dahin.") + " Short-Trades verdienen, wenn der Kurs fällt, Long-Trades, wenn er steigt.", "risiko");
    }
    if (m && +m[1] >= 100 && kj && (+m[1] <= kj * .1 || +m[1] >= kj * 10) && /(wenn|falls|passiert|waere)/.test(s)) return R("BTC steht gerade bei " + tp(kj) + ". " + tp(+m[1]) + " ist so weit weg, dass sich das nicht sinnvoll rechnen lässt. Frag mich nach einem Kurs, der näher dran ist, oder nach 10 % rauf oder runter.", "risiko");
    if (/(wenn|falls) .*(faellt|steigt|abstuerzt|crash|sinkt|einbricht)|crash/.test(s)) return A("Was passiert, wenn BTC");
    if (/(prognose|vorhersage|kursziel|wie (hoch|weit) .*(bitcoin|btc|kurs|steig|fall|geht)|wo steht .* in |million|naechstes jahr|ende des jahres| 2027 | 2028 | 2030 |in \w+ (jahr|jahren|monat|monaten|woche|wochen)|zukunft|steigt (bitcoin|btc|er|es|der kurs)|faellt (bitcoin|btc|er|der kurs)|wird .*(steigen|fallen))/.test(s) && !bots && !warum) return A("Wo steht Bitcoin");
    if (/(soll|sollte|kann|lohnt|jetzt|zeitpunkt|besser) .*(kaufen|verkaufen|einsteigen|investieren|zugreifen)|(kaufen|verkaufen) oder|noch (einsteigen|rein)|bitcoin (kaufen|verkaufen)/.test(s) && !/ (bot|bots) /.test(s)) return A("Soll ich jetzt Bitcoin");
    if (/(meinung|haeltst|haltet|denkst|glaubst|findest|einschaetzung|was sagst du) /.test(s) && !bots) return A("Was ist deine Meinung");
    if (/(papertrad|spielgeld|echte[nmrs]? (geld|handel|trad)|echt (geld|handel)|simulation|simuliert)/.test(s) && /(unterschied|was ist|bedeutet|echt|heisst|erklaer|geld)/.test(s)) return R("Alles hier ist Papertrading: Die Bots rechnen mit echten Kursen, aber mit Spielgeld, jeder hat mit 1.000 $ angefangen. Gebühren und ein kleiner Aufschlag für schlechte Ausführung sind abgezogen. Echter Handel ist trotzdem härter: Große Orders bekommen schlechtere Preise, die Technik kann ausfallen, und mit eigenem Geld entscheidet man oft schlechter.", "bots");
    if (/(halten|hodl|hold|liegen lassen|einfach (kaufen|btc|bitcoin))/.test(s) && /(bot|bots|besser|oder|vergleich|statt|trader)/.test(s) || /(lohnt|bringt|taugt|funktioniert|rentiert|klappt) .{0,24}(das|es|die seite|die bots|ihr|was|etwas)|(das|es|die bots) .{0,14}(lohnt|bringt|taugt|funktioniert)|macht das sinn/.test(s) && !btc) { var te = A("Welcher Bot war im 10-Jahre-Test"), h2 = /(\+?-?[\d,]+ %)/.exec(halten), b2 = /also (-?\+?[\d,]+ %)/.exec(alle); return R("Seit dem Start am 5. Dezember liegen die Bots zusammen bei " + (b2 ? b2[1] : "etwa null") + ", einfach BTC halten brachte " + (h2 ? h2[1] : "mehr") + ". Drei Wochen sagen aber noch wenig. " + (te ? te.t.replace(/ Der Test ist keine Garantie.*$/, "") + " Die Bots schwanken im Test also viel weniger, garantiert ist nichts." : ""), "bots"); }
    if (/(heute|24 stunden|gestern|tag) /.test(s) && /(gewonn|gewinn|verlor|verlier|best|schlecht|vorn|plus|minus|verdien|lief|laeuft|gelaufen|gemacht)/.test(s) && !/(trades|wie viele|wieviele)/.test(s) && !(btc && !bots)) return R(tag, "bots");
    if (/(woche|7 tage|7 tagen|sieben tage) /.test(s) && /(gewonn|gewinn|verlor|verlier|best|schlecht|vorn|plus|minus|verdien|lief|laeuft|gelaufen|konten|bots)/.test(s) && !/(trades|wie viele)/.test(s)) return R(woche, "bots");
    if (/(wie viele|wieviele|anzahl|wie oft) .*(trade|gehandelt|handel|geschaeft|gekauft|verkauft|order)|(letzte[nrs]?|zuletzt|juengste[nr]?|fertige[nr]?|beendete[nr]?|abgeschlossene[nr]?|vergangene[nr]?) .{0,20}(trade|geschaeft|verkauf|kauf)|zuletzt .*(verkauft|gekauft|gehandelt|gemacht)|trades (heute|gestern|diese woche)/.test(s)) return R((zeile(grund, /^Bisher/).replace(/\. [\s\S]*$/, ".") || "") + " " + offen + "\nZuletzt beendet:\n" + T("Zuletzt beendet").split("\n").slice(0, 4).join("\n"), "trades");
    if (/(wann|naechste[rnsm]?) .*funding|funding .*(wann|zahlung|gerade|hoch|aktuell)/.test(s)) return R(zeile(T("Weltlage"), /^Nächste Funding/) + " " + zeile(T("Weltlage"), /^- Funding/).replace(/^- /, ""), "welt"); if (/(termin|termine|fed |zins|inflation|arbeitsmarkt|notenbank) /.test(s)) return null;
    if (/(wann|wo|bei welchem|ab welchem|ab wann|welche[rs]?) .*(kaufen|kauft|einsteigen|einstieg|einstiege|steigt .* ein|handeln|handelt|naechste|short|long)|naechste[rnsm]? (einstieg|einstiege|trade|trades|kauf|ausloeser|signal|signale|order)|worauf warten/.test(s) && !ich && !/(marke|linie|widerstand|unterstuetz|meldung|nachricht| stop )/.test(s)) return R("Das sind die nächsten Einstiege, der nächste zuerst:\n" + T("Nächste Einstiege").replace(/\.$/, "").split(/, (?=[A-ZÄÖÜ0-9])/).slice(0, 5).map(function (x) { return "- " + x; }).join("\n"), "trades");
    if (warum && /(nichts|wenig|wenige|kein|keine|keinen|wartet|warten|pause|kaum|nicht handel|nicht kauf|still|steht)/.test(s) && (bots || !btc)) return R(zeile(grund, /^Weil der/) + " " + zeile(grund, /^Im Markt stecken/), "bots");
    if (warum && /(minus|verlust|verlier|verlor|rot |schlecht|nicht gut|weniger|plus|gewinn|gut )/.test(s) && !(btc && !bots)) return A("Warum sind die Bots") || A("Womit verdienen");
    if ((/(am meisten|am staerksten|groesste[nr]?|die meisten?) .*(verlor|verlust|verlier|minus)|schlechteste[nrs]?|schlechtesten|verlierer|letzte[nr]? platz|ganz hinten/.test(s) || /welche[rs]? .*(verliert|verloren|im minus)/.test(s)) && (m = /Der Reihe nach: (.+)\.$/.exec(rang[0] || ""))) { var P = m[1].split(/, (?=\d+\. )/).map(function (x) { return x.replace(/^\d+\. /, ""); }), le = P.slice(-3).reverse(), n1 = le[0].replace(/ [+-][\d,]+ %$/, ""), bi = Object.keys(j.bots || {}).filter(function (i) { return j.bots[i].indexOf(n1) === 0; })[0], ab = bi ? l.slice(l.indexOf("\n## " + j.bots[bi])) : "", ft = (/\nFertige Trades: (.+)/.exec(ab) || [])[1] || ""; return R("Am schlechtesten steht gerade " + le[0].replace(/ ([+-])/, " mit $1") + ", davor " + le.slice(1).join(" und ") + "." + (ft && ab.indexOf("\nFertige Trades") < ab.indexOf("\n## ", 5) ? " Bisher hat " + n1 + " " + ft.replace(/^(\d+), /, function (x, n) { return n + (n === "1" ? " fertigen Trade, " : " fertige Trades, "); }).replace("davon 0 mit Gewinn", "davon keiner mit Gewinn") : "") + " Alles ist Spielgeld.", "bots"); }
    if (/(rangliste|ranking|reihenfolge|tabelle|liste der bots|alle bots|welche bots|bestenliste)/.test(s)) return R(rang.join("\n"), "bots");
    if (/(beste[nrsm]?|besten|fuehrt|vorn|vorne|erste[nr]? platz|sieger|gewinner|meisten (gewonnen|verdient|gewinn)|gewinnt|staerkste[nr]?)/.test(s) && (bots || !btc)) { if (/(test|jahre|lang|frueher|historisch)/.test(s)) return A("Welcher Bot war im 10-Jahre-Test") || A("Gibt es einen langen Test"); var v1 = A("Welcher Bot ist vorn"), v2 = A("Welcher Bot war im 10-Jahre-Test"); return v1 ? R(v1.t + (v2 && (m = /war (.+? am besten: [+-][\d,]+ % im Jahr)/.exec(v2.t)) ? " Im langen Test von 2017 bis 2026 war " + m[1] + "." : ""), "bots") : v2; }
    if ((warum || /was ist (los|passiert|da los)/.test(s)) && btc) { var W = T("Weltlage"), ge = W.slice(W.indexOf("Spricht dagegen")).split("\n").slice(1, 5).filter(function (x) { return /^- /.test(x) && !/Trend/.test(x); }), fu = W.split("\n").slice(1, 5).filter(function (x) { return /^- /.test(x); }), hoch = /(steigt|gestiegen|steigen|hoch|rauf|plus|gewinnt)/.test(s) && !/tief|runter|faellt|gefallen/.test(s), wi = zeile(T("Nachrichten"), /^Am wichtigsten/), auf = function (x) { return x.replace(/^- /, "").replace(/: .*?, (?=[A-ZÄÖÜ])/, ": "); }; return R("Den genauen Grund kennt niemand. " + steht + " " + trend + " " + ((hoch ? fu : ge)[0] ? (hoch ? "Dafür" : "Dagegen") + " spricht gerade auch: " + auf((hoch ? fu : ge)[0]) : "") + " " + wi.replace(/^Am wichtigsten davon: /, "Die wichtigste Meldung: "), "welt"); }
    if (/(wie (steht|hoch|viel|teuer) .*(bitcoin|btc|kurs)|was kostet|aktuelle[rn]? (kurs|preis)|(kurs|preis) (von|gerade|jetzt|heute)|wo steht (bitcoin|btc|der kurs)|was ist (mit|bei) (bitcoin|btc) $|(und|was macht) (bitcoin|btc) $|bitcoin (kurs|preis))/.test(s)) return R(steht + " " + trend, "chart");
    if (/(erklaer|was ist|wie funktioniert|worum geht|was kann|was macht|was zeigt|wozu|wofuer|wie benutz) .*(seite|webseite|website|projekt|necrobull|haus)|was ist das hier|^ hilfe $|was kann ich (hier )?fragen/.test(s)) return R("Hier handeln 19 Bots mit Spielgeld nach bekannten Regeln, jeder mit 1.000 $. Du siehst, welcher Bot wie gut läuft, welche Trades offen sind und was gerade für oder gegen steigende Bitcoin-Kurse spricht. Jedes Stockwerk zeigt ein Thema, tipp einfach darauf. Der Kurs ist live, die Bots werden etwa alle 5 Minuten neu gerechnet. Eine Anlageberatung ist das nicht.", "bots");
    if (/(wie oft|wann) .*(aktualis|neu gerechnet|update|erneuert)|wie aktuell|wie alt|stand der zahlen/.test(s)) return R(T("Zeit"), "bots");
    if (/(gebuehr|gebuehren) /.test(s)) return R((/Gebühren bisher [\d,.]+ \$/.exec(alle) || ["Gebühren"])[0] + " für alle Bots zusammen, sie sind in jedem Ergebnis schon abgezogen. Viele kleine Trades kosten viel: Darum lagen die alten 15-Minuten-Regeln im Keller fast alle im Minus.", "bots");
    if (/(dominanz|marktkapital|kryptomarkt|altcoin|altcoins|ethereum|eth |solana|xrp|dogecoin|andere (coins|kryptos))/.test(s)) return R((NB.ueber && NB.ueber() ? "Die Seite kennt \ue001, Ethereum und Solana genau, umschalten kannst du oben. " : "Die Seite kennt nur Bitcoin genau. ") + zeile(T("Weltlage"), /^Ganzer Kryptomarkt/), "welt");
    if (/(wie (laeuft|laufen|laeufts|sieht|geht|stehts|steht es|stehen|ist (der stand|die lage|es))|uebersicht|zusammenfass|status |stand der dinge|was gibt es (heute |gerade )?neues|was (ist|war) (heute |gerade |jetzt )*(los|wichtig|neu)|neuigkeiten|lagebericht|ueberblick|kurz und knapp)/.test(s)) { var te2 = T("Termine").split("\n")[0] || "", wl = T("Weltlage"), n3 = /Spricht für steigende Kurse \((\d+)\)/.exec(wl), n4 = /Spricht dagegen \((\d+)\)/.exec(wl); return R(steht + " " + trend.replace(/ Der Kurs liegt.*$/, "") + "\n" + (zeile(alle, /^19 Bots|^\d+ Bots, jeder/).replace(/^.*?Zusammen haben sie jetzt/, "Alle Bots zusammen haben") + " " + tag) + "\n" + offen + (n3 && n4 ? "\nIn der Weltlage sprechen " + n3[1] + " Zeichen für steigende Kurse und " + n4[1] + " dagegen." : "") + (te2 ? " Der nächste große Termin: " + te2.replace(/^- /, "").replace(/ \(in (\d+) Tagen\).*$/, " (in $1 Tagen).") : ""), "bots"); }
    if (/(wie viel|wieviel) (geld|gewinn|dollar|euro)|kontostand|gesamt|insgesamt|zusammen/.test(s) && !btc) return R(alle.split("\n").slice(0, 3).join(" "), "bots");
    return null;
  }
  function botId(f, j) {
    var B = j.bots || {}, x = roh(f).replace(/ funding.?bot /, " arbitrage "); return Object.keys(B).filter(function (i) { return x.indexOf(roh(B[i].replace(/ \(.*/, ""))) >= 0; })[0] || Object.keys(B).filter(function (i) { var w = roh(B[i]).trim().split(" ")[0]; return w.length > 4 && !/^(klassischer|ausbruch|signal)$/.test(w) && x.indexOf(" " + w + " ") >= 0; })[0] || NB.Z.b && B[NB.Z.b] && /\b(er|ihn|ihm|sein|seine|der bot|dieser bot|hier)\b/i.test(f) && NB.Z.b || null;
  }
  // Bitcoin-Seite: Frage zu einem Bot. Die Antwort steht in seinem Absatz.
  function ausBot(f, j) {
    var B = j.bots || {}, id = botId(f, j); if (!id) return null;
    var n = B[id].replace(/ \(.*/, ""), i = j.lage.indexOf("\n## " + B[id]), a = i < 0 ? "" : j.lage.slice(i + 1, (j.lage.indexOf("\n## ", i + 4) + 1 || j.lage.length + 1) - 1).split("\n# ")[0], z = function (k) { var m = new RegExp("^" + k + ": (.+)$", "m").exec(a); return m ? m[1] : ""; }, so = z("So handelt er"), test = / Test: (.+)$/.exec(so), offen = z("Offen"), dann = z("Als Nächstes"), leer = !offen || /^gerade nichts/.test(offen); if (!a) return null;
    so = so.replace(/ (Test: .+|Kein langer Test\.)$/, ""); var wartet = dann ? n + " " + dann : "";
    return { e: "bots", t: /test|jahre?n?\b/i.test(f) ? (test ? "Mit den gleichen Regeln und echten Kursen von 2017 bis Dezember 2026 kam für " + n + " heraus: " + test[1] : "Für " + n + " gibt es keinen langen Test.") : /wartet|wann|n[aä]chste/i.test(f) ? wartet : /warum|wieso|long|short|offen|trade|stop/i.test(f) ? (leer ? n + " hat gerade keinen Trade offen. " + wartet : "Bei " + n + " läuft gerade: " + offen + " " + wartet) + (/warum|wieso/i.test(f) && /Einstieg: (.+?) (Ausstieg|Risiko|Stop): /.exec(so) ? " Seine Regel für den Einstieg: " + RegExp.$1 : "") : /handelt|funktion|arbeitet|strateg|regel|was macht|was ist|verdient|erkl/i.test(f) ? n + ": " + so : n + " hat " + (z("Konto") || "noch 1.000 $.") + " " + (leer ? "Gerade ist kein Trade offen. " : "Offen ist: " + offen + " ") + wartet };
  }
  // Bitcoin-Seite: sonst der passende Abschnitt aus dem Wissenstext
  function ausAbschnitt(f, j) {
    var l = "\n" + (j.lage || ""), T = function (k) { var i = l.indexOf("\n# " + k); if (i < 0) return ""; var e = l.indexOf("\n# ", i + 3); return l.slice(l.indexOf("\n", i + 1) + 1, e < 0 ? l.length : e).trim(); }, z = function (t, re) { var m = re.exec(t); return m ? m[1] : ""; }, P = function (t, n) { return t.split("\n").filter(function (x) { return x.indexOf("- ") === 0; }).slice(0, n).join("\n"); }, r = T("Risiko"), o = T("Offene Trades"), k = T("Bitcoin"), w = T("Weltlage"), a, b;
    if (/stop/i.test(f)) { a = z(r, /Fällt BTC, greifen diese Stops der Reihe nach: (.+? bei [\d.,]+ \$)/); b = z(r, /Steigt BTC, greifen diese Stops der Reihe nach: (.+? bei [\d.,]+ \$)/); if (a || b) return { t: (a ? "Fällt BTC, greift zuerst der Stop von " + a + ". " : "") + (b ? "Steigt BTC, greift zuerst der Stop von " + b + "." : ""), e: "trades" }; }
    if (/trades?\b|offen/i.test(f) && o) { a = o.split("\n"); b = (a[1] || "").replace(/\.$/, "").split(/, (?=[A-ZÄÖÜ0-9])/); return { t: a[0].replace(/ Der beste zuerst:$/, "") + (b.length > 1 ? " Am besten läuft " + b[0] + ", am schlechtesten " + b[b.length - 1] + "." : ""), e: "trades" }; }
    if (/verlier|verlust|risiko/i.test(f) && r) return { t: r.split("\n")[0] + " " + z(r, /^(Regeln: .+?\. .+?\.) /m), e: "risiko" };
    if (/marke|linie|widerstand|unterst[uü]tz|chart|\bkurs\b|wo steht/i.test(f) && k) return { t: k.split("\n").filter(function (x) { return /^(Kurs|Großer Trend|Marken)/.test(x); }).map(function (x) { return /^Marken/.test(x) ? x.split(", ").slice(0, 3).join(", ").replace(/\.$/, "") + "." : x; }).join(" "), e: "chart" };
    if (/nachricht|meldung|news|schlagzeile/i.test(f) && (a = T("Nachrichten"))) return { t: "Das sind die neuesten Meldungen:\n" + P(a, 4) + (z(a, /^(Am wichtigsten davon: .+)$/m) ? "\n" + z(a, /^(Am wichtigsten davon: .+)$/m) : ""), e: "news" };
    if (/termin|\bfed\b|inflation|zins|arbeitsmarkt/i.test(f) && (a = T("Termine"))) return { t: "Das kommt als Nächstes:\n" + P(a, 3), e: "termine" };
    if (/alte[nr]? |archiv|keller|15.minuten/i.test(f) && (a = T("Archiv"))) return { t: a.replace(/\n/g, " "), e: "archiv" };
    if (/weltlage|spricht|daf[uü]r|dagegen|stimmung/i.test(f) && w) { a = w.slice(w.indexOf("Spricht für")); b = a.slice(a.indexOf("Spricht dagegen")); return { t: "Für steigende Kurse spricht:\n" + P(a.slice(0, a.indexOf("Spricht dagegen")), 3) + "\nDagegen spricht:\n" + P(b.slice(0, (b.indexOf("Neutral") + 1 || b.length + 1) - 1), 3), e: "welt" }; }
    if (/pokal|vitrine|(beste[rn]?|sieger|gewinner).{0,24}(monat|januar|februar|märz|april|\bmai\b|juni|juli|august|september|oktober|november|dezember)/i.test(f) && (a = T("Pokal"))) return { t: a.split("\n").slice(1, 4).join("\n"), e: "bots" };
    if (/bots?\b|konto|konten|verdien|ergebnis|minus|plus/i.test(f) && (a = T("Alle Bots"))) return { t: a.split("\n").slice(0, 4).join(" "), e: "bots" };
    return null;
  }
  function fertig(a, x) { a.an = false; a.x = x; laeuft = null; maleLetzte(); sende(); merke(); laut.textContent = x ? (FEHLER[x] || FEHLER.ki)() : sauber(a.t).t; if (a.laut && offen) vorlesen(G.indexOf(a)); }
  function frage(f) {
    f = String(f).trim().slice(0, MAX); if (!f || laeuft) return; var v = paare(G.length), a = { r: "a", t: "", an: true, ab: Date.now(), laut: perStimme }; perStimme = false; stille(); G.push({ r: "f", t: f, m: muenze(f) || undefined }, a); male(); feld.value = ""; hoch(); gefragt = Date.now(); if (finger) feld.blur(); nachOben(); laut.textContent = ""; hole(f, a, v, 0);
  }
  function nochmal() { var i = G.length - 2; if (laeuft || i < 0 || G[i].r !== "f") return; var f = G[i].t; G.length = i; frage(f); }
  function vonVorn() { stille(); if (laeuft) { laeuft.a.weg = true; if (laeuft.ab) laeuft.ab.abort(); laeuft = null; } G = []; male(); sende(); merke(); if (!finger) feld.focus(); }

  // ------------------------------------------------------------ Sprechen und Vorlesen: macht alles der Browser, wir schicken keinen Ton irgendwohin
  var Erk = window.SpeechRecognition || window.webkitSpeechRecognition, SPR = window.SpeechSynthesisUtterance && window.speechSynthesis, hoert = null, liest = null, perStimme = false, frei = false, hinweisUhr = 0, unten = $("#kiform p"), untenText = unten ? unten.textContent : "", mikro = null, TON = '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M3 7.500v5h3l4 3.500v-12l-4 3.500zM13 7.200a4 4 0 0 1 0 5.600M15.300 4.900a7.200 7.200 0 0 1 0 10.200"/></svg>', AUS = '<svg viewBox="0 0 20 20" class="voll" aria-hidden="true"><rect x="5" y="5" width="10" height="10" rx="2"/></svg>';
  function unterFeld(t, lang) { if (!unten) return; clearTimeout(hinweisUhr); unten.textContent = t || untenText; unten.classList.toggle("wach", !!t); if (t && lang) hinweisUhr = setTimeout(function () { unterFeld(""); }, lang); }
  var MIKROFEHLER = { "not-allowed": "Das Mikrofon ist für diese Seite gesperrt. Erlaub es in den Einstellungen des Browsers.", "service-not-allowed": "Die Spracherkennung ist aus. Auf dem iPhone braucht sie Siri oder die Diktierfunktion. Das Mikrofon auf deiner Tastatur geht auch.", "no-speech": "Ich habe nichts gehört. Tippe noch einmal auf das Mikrofon.", "audio-capture": "Ich finde kein Mikrofon.", "network": "Die Spracherkennung ist gerade nicht erreichbar. Prüf dein Internet.", "language-not-supported": "Dieser Browser versteht hier kein Deutsch." };
  function mikroAn(an) { if (!mikro) return; mikro.classList.toggle("an", an); mikro.setAttribute("aria-pressed", an ? "true" : "false"); mikro.setAttribute("aria-label", an ? "Fertig gesprochen" : "Frage sprechen"); feld.placeholder = an ? "Ich höre zu" : "Deine Frage"; }
  function entsperre() { if (!SPR || frei) return; frei = true; try { var u = new SpeechSynthesisUtterance(" "); u.volume = 0; u.lang = "de-DE"; SPR.speak(u); } catch (e) { } }          // das iPhone liest nur vor, wenn vorher einmal getippt wurde
  function hoere() {
    if (hoert) { try { hoert.stop(); } catch (e) { } return; } if (laeuft) return; stille(); entsperre();
    var r = new Erk(), text = "", fehl = "", aus = false, uhr = 0, ende = function () { if (aus) return; aus = true; clearTimeout(uhr); hoert = null; mikroAn(false); if (r.weg) return unterFeld(""); if (text) { unterFeld(""); perStimme = !!SPR; frage(text.charAt(0).toUpperCase() + text.slice(1)); } else unterFeld(MIKROFEHLER[fehl] || (fehl === "aborted" ? "" : MIKROFEHLER["no-speech"]), 9000); };
    r.lang = "de-DE"; r.interimResults = true; r.continuous = false; r.maxAlternatives = 1;
    r.onresult = function (ev) { var t = "", f = false; for (var i = 0; i < ev.results.length; i++) { t += ev.results[i][0].transcript; f = f || ev.results[i].isFinal; } text = t.replace(/\s+/g, " ").trim().slice(0, MAX); feld.value = text; hoch(); clearTimeout(uhr); uhr = setTimeout(function () { try { r.stop(); } catch (e) { } setTimeout(ende, 1200); }, f ? 900 : 3500); };
    r.onerror = function (ev) { fehl = ev.error || "network"; if (fehl !== "no-speech") setTimeout(ende, 300); }; r.onend = ende;
    try { r.start(); } catch (e) { return unterFeld(MIKROFEHLER["service-not-allowed"], 9000); } hoert = r; mikroAn(true); unterFeld("Sprich jetzt. Tippe noch einmal, wenn du fertig bist."); uhr = setTimeout(function () { try { r.stop(); } catch (e) { } setTimeout(ende, 1200); }, 12000);
  }
  function vorlesbar(t) {                                                                 // Zeichen und Abkuerzungen so schreiben, wie man sie spricht
    return t.replace(/^\s*[-•*–]\s+(.+?)[.:]?$/gm, "$1.").replace(/\*+/g, "").replace(/[„“”"]/g, "").replace(/S&P/g, "S und P").replace(/&/g, " und ").replace(/(\d)\.(?=\d{3}(?!\d))/g, "$1").replace(/(^|[\s(])[\u2212-](?=\d)/g, "$1minus ").replace(/(^|[\s(])\+(?=\d)/g, "$1plus ").replace(/[\u00a0\u202f]/g, " ").replace(/ ?%/g, " Prozent").replace(/ ?€/g, " Euro").replace(/ ?\$/g, " Dollar").replace(/\bBTC\b/g, "Bitcoin").replace(/\bETH\b/g, "Ethereum").replace(/\bSOL\b/g, "Solana").replace(/\bMio\./g, "Millionen").replace(/\bMrd\./g, "Milliarden").replace(/\bStd\./g, "Stunden").replace(/\bca\./g, "circa").replace(/\bz\. ?B\./g, "zum Beispiel").replace(/(\d) m\b/g, "$1 Meter").replace(/(\d) km\b/g, "$1 Kilometer").replace(/\bKI\b/g, "K I").replace(/\bKGV\b/g, "K G V").replace(/\bRSI\b/g, "R S I").replace(/\bVIX\b/g, "Vix").replace(/ {2,}/g, " ").trim();
  }
  function stimme() {
    var l = (SPR.getVoices() || []).filter(function (v) { return /^de/i.test(v.lang); }), wert = function (v) { return (/premium|enhanced|erweitert|natural|neural|siri/i.test(v.name + v.voiceURI) ? 6 : 0) + (/google deutsch/i.test(v.name) ? 4 : 0) + (/anna|petra|markus|viktor|yannick|helena|martin/i.test(v.name) ? 3 : 0) - (/eloquence|grandma|grandpa|eddy|flo\b|reed|rocko|sandy|shelley/i.test(v.name + v.voiceURI) ? 9 : 0) + (/de-de/i.test(v.lang) ? 1 : 0); };
    return l.sort(function (a, b) { return wert(b) - wert(a); })[0] || null;
  }
  function stille() { if (!SPR || liest === null) return; var i = liest; liest = null; try { SPR.cancel(); } catch (e) { } zeigeLesen(i); }
  function zeigeLesen() { [].forEach.call(document.querySelectorAll("#ki [data-lesen]"), function (b) { var an = liest === +b.getAttribute("data-lesen"); b.classList.toggle("an", an); b.innerHTML = (an ? AUS : TON) + (an ? "Stopp" : "Vorlesen"); }); }
  function leseKnopf(i) { return SPR ? '<button type="button" class="kilesen' + (liest === i ? " an" : "") + '" data-lesen="' + i + '">' + (liest === i ? AUS + "Stopp" : TON + "Vorlesen") + "</button>" : ""; }
  function vorlesen(i) {
    var a = G[i]; if (!SPR || !a || a.r !== "a" || a.an) return; stille(); var t = vorlesbar(a.x ? (FEHLER[a.x] || FEHLER.ki)() : sauber(a.t || "").t), S = [], v = stimme(); if (!t) return;
    (t.match(/[^.!?:\n]+(?:[.,](?=\d)[^.!?:\n]*)*[.!?:\n]*/g) || [t]).forEach(function (s) { s = s.trim(); if (!s) return; if (S.length && (S[S.length - 1] + " " + s).length < 180) S[S.length - 1] += " " + s; else S.push(s); });          // kurze Stuecke, lange Texte brechen sonst mittendrin ab
    liest = i; S.forEach(function (s, n) { var u = new SpeechSynthesisUtterance(s); u.lang = "de-DE"; if (v) u.voice = v; u.rate = 1.03; if (n === S.length - 1) u.onend = u.onerror = function () { if (liest === i) { liest = null; zeigeLesen(); } }; SPR.speak(u); }); zeigeLesen();
  }
  if (Erk && form) {
    mikro = document.createElement("button"); mikro.id = "kimikro"; mikro.type = "button"; mikro.innerHTML = '<svg viewBox="0 0 20 20" aria-hidden="true"><rect x="7" y="2" width="6" height="10" rx="3"/><path d="M4 9.500a6 6 0 0 0 12 0M10 15.500V18"/></svg>'; form.insertBefore(mikro, $("#kisenden")); form.classList.add("mitmikro"); mikroAn(false); mikro.addEventListener("click", hoere);
    if (SPR && SPR.getVoices) SPR.getVoices();                                          // manche Browser laden die Stimmen erst nach der ersten Frage danach
  }

  // ------------------------------------------------------------ Auf und zu
  function masse() {                                                                   // Platz ueber der Bildschirmtastatur, auch auf dem iPad quer
    var v = window.visualViewport, s = fenster.style; if (!v || !offen) { s.removeProperty("--kih"); s.removeProperty("--kiy"); return; } if (v.scale > 1.05) return; s.setProperty("--kih", v.height.toFixed(0) + "px"); s.setProperty("--kiy", v.offsetTop.toFixed(0) + "px"); if (Date.now() - gefragt < 1500) nachOben();
  }
  function sperre() { var zu = offen && !breit(); ["#kopf", "#tafel", "#start"].forEach(function (s) { var el = $(s); if (zu) el.setAttribute("inert", ""); else if (s !== "#start" || !NB.Z.e) el.removeAttribute("inert"); }); fenster.setAttribute("aria-modal", zu ? "true" : "false"); }
  function auf() {
    if (!NB.D().ki || K.braucht && !kann && !K.immer) return; if (/^(file|app):$/.test(location.protocol)) { window.open(SEITE, "_blank", "noopener"); return; }
    if (offen) { feld.focus(); return; } offen = true; if (!laeuft) male(); fenster.hidden = false; document.body.classList.add("kiauf"); knopf.setAttribute("aria-expanded", "true"); masse(); sperre(); hoch(); if (G.length) nachOben(); if (finger) $("#kititel").focus({ preventScroll: true }); else feld.focus({ preventScroll: true }); merke();
  }
  function zu(ohneFokus) { if (!offen) return; offen = false; stille(); if (hoert) { hoert.weg = true; hoert.abort(); } fenster.hidden = true; document.body.classList.remove("kiauf"); knopf.setAttribute("aria-expanded", "false"); masse(); sperre(); merke(); if (!ohneFokus) knopf.focus({ preventScroll: true }); }
  // Die Aktien-Seite braucht die neue Fassung des Dienstes. Kann er noch keine Aktien, bleibt der Knopf weg, statt Falsches zu antworten. Die Reise-Seite (K.immer) antwortet dann selbst.
  var kann = null, spaeter = false; function faehig() { if (!K.braucht || kann !== null || !NB.D().ki) return; kann = false; fetch(NB.D().ki).then(function (r) { return r.json(); }).then(function (j) { kann = !!(j && j.kann && j.kann.indexOf(K.braucht) >= 0); tiefKann = !!(j && j.kann && j.kann.indexOf("tief") >= 0); ladeListe(); pruefe(); if (K.bereit) K.bereit(); if (kann && spaeter) { spaeter = false; auf(); } }).catch(function () { setTimeout(function () { kann = null; faehig(); }, 60000); }); }
  function pruefe() { faehig(); var da = !!NB.D().ki && (!K.braucht || !!kann || !!K.immer); knopf.hidden = !da; document.body.classList.toggle("mitki", da); if (!da) zu(true); }

  knopf.addEventListener("click", function () { if (offen) zu(); else auf(); });
  $("#kizu").addEventListener("click", function () { zu(); }); neu.addEventListener("click", vonVorn);
  form.addEventListener("submit", function (ev) { ev.preventDefault(); frage(feld.value); });
  feld.addEventListener("input", hoch); feld.addEventListener("keydown", function (ev) { if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) { ev.preventDefault(); frage(feld.value); } });
  fenster.addEventListener("click", function (ev) {
    var z = ev.target.closest ? ev.target : ev.target.parentNode, q = z.closest("[data-frag]"), le = z.closest("[data-lesen]"); if (le) { var nr = +le.getAttribute("data-lesen"); entsperre(); if (liest === nr) stille(); else vorlesen(nr); return; } if (q) { frage(q.getAttribute("data-frag")); return; } if (z.closest("[data-nochmal]")) { nochmal(); return; }
    if (z.closest("a[href^='#'],[data-muenze]") && !breit()) zu(true);                              // auf dem Handy erst das Gespraech schliessen, dann faehrt die Seite ins Stockwerk
  });
  addEventListener("keydown", function (ev) { if (ev.key === "Escape" && offen) { ev.stopImmediatePropagation(); ev.preventDefault(); zu(); } }, true);
  if (window.visualViewport) { visualViewport.addEventListener("resize", masse); visualViewport.addEventListener("scroll", masse); }
  addEventListener("resize", function () { if (offen) { masse(); sperre(); } });

  // ================================================================ Gruendliche Pruefung einer Aktie: fuenf Rollen in drei Runden, das dauert ein paar Minuten.
  // Der Dienst merkt sich das Ergebnis, darum bekommt es der naechste Besucher sofort. PR[Kuerzel:Klasse] = {e: Ergebnis} oder {an: laeuft} oder {x: Grund}
  var ROLLEN = [["zahlen", "Zahlen", "liest alle Zahlen und sucht Widersprüche"], ["meldungen", "Meldungen", "trennt Wichtiges von Rauschen"], ["chancen", "Chancen", "sammelt die besten Gründe"], ["risiken", "Risiken", "greift jeden Grund an"], ["leitung", "Leitung", "wägt alles ab"]], PR = {}, LI = {}, schlange = [], tiefKann = false, leer = false;
  var HAKEN = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.500 6.500 12 13 4.500"/></svg>', STRICH = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8"/></svg>', AUGE = '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6"/><path d="M8 4.700V8l2.400 1.600"/></svg>';
  function dauer(n) { var m = Math.floor(n / 60), k = Math.round(n % 60); return (m ? m + (m === 1 ? " Minute" : " Minuten") : "") + (m && k ? " " : "") + (k || !m ? k + (k === 1 ? " Sekunde" : " Sekunden") : ""); }
  function wann(t) { var d = new Date(t * 1000), h = new Date(), o = { timeZone: "Europe/Berlin", day: "numeric", month: "long" }, a = d.toLocaleDateString("de-DE", o); return (a === h.toLocaleDateString("de-DE", o) ? "heute" : "am " + a) + " um " + d.toLocaleTimeString("de-DE", { timeZone: "Europe/Berlin", hour: "2-digit", minute: "2-digit" }) + " Uhr"; }
  function punkteHtml(l, art, zeichen) { return l && l.length ? '<ul class="punkte ' + art + '">' + l.map(function (t) { return "<li>" + zeichen + "<span>" + NB.esc(t) + "</span></li>"; }).join("") + "</ul>" : ""; }
  function wage(name, n, art) { return '<div class="' + art + '"><span>' + name + "</span><b>" + n + "<small> von 10</small></b><i><u style=\"width:" + 10 * n + '%"></u></i></div>'; }
  function ergebnisHtml(e) {
    var d = K.daten && K.daten(e.s), ver = d && e.px > 0 && d.px > 0 ? 100 * (d.px / e.px - 1) : 0, alt = Date.now() / 1000 - e.t;
    return "<h3>Gründliche KI-Prüfung</h3>" + (e.kurz ? '<p class="kikurz">' + NB.esc(e.kurz) + "</p>" : "") + '<div class="kiwage">' + wage("Gründe dafür", e.chance, "gut") + wage("Gefahr", e.risiko, "schlecht") + "</div><p>" + NB.esc(e.fazit) + "</p>" + (Math.abs(ver) >= 3 ? '<p class="achtung">' + AUGE + "<span>Seit der Prüfung hat sich der Kurs um " + (ver > 0 ? "+" : "\u2212") + Math.abs(ver).toFixed(1).replace(".", ",") + "\u00a0% bewegt.</span></p>" : "") +
      (e.dafuer.length ? "<h4>Das spricht am meisten dafür</h4>" + punkteHtml(e.dafuer, "pro", HAKEN) : "") + (e.dagegen.length ? "<h4>Das ist die größte Gefahr</h4>" + punkteHtml(e.dagegen, "con", STRICH) : "") + (e.achten.length ? "<h4>Darauf achten</h4>" + punkteHtml(e.achten, "acht", AUGE) : "") +
      (e.rollen && e.rollen.length ? '<details class="mehrda"><summary>So hat das Team gearbeitet</summary>' + e.rollen.map(function (r) { return "<h4>" + NB.esc(r.name) + '</h4><ul class="ruhige">' + r.t.split("\n").map(function (z) { z = z.replace(/^[\s\-•*]+/, "").trim(); return z ? "<li>" + NB.esc(z) + "</li>" : ""; }).join("") + "</ul>"; }).join("") + "</details>" : "") +
      '<p class="klein">Für eine Haltedauer von ' + (K.dauer && K.dauer[e.k] || "1 bis 3 Monaten").replace(/Monate$/, "Monaten") + ", geprüft " + wann(e.t) + ". " + e.mal + " Schritte, " + dauer(e.dauer) + " Arbeit. " + e.zahlen + " Zahlen mit den Daten verglichen" + (e.weg ? ", " + e.weg + (e.weg === 1 ? " Punkt" : " Punkte") + " gestrichen" : "") + (e.daten ? ". Datenlage: " + NB.esc(e.daten) : "") + ". Die KI kann sich irren. Keine Anlageberatung.</p>" + (alt > 3 * 3600 && !leer ? '<button type="button" class="mehrzeigen" data-kitief="neu">Noch einmal prüfen</button>' : "");
  }
  function laufHtml(p) { var n = Math.round((Date.now() - p.ab) / 1000); return "<h3>Gründliche KI-Prüfung</h3><p class='leise'>Fünf Rollen arbeiten in drei Runden und denken jeweils erst nach. Das dauert ein paar Minuten, du kannst solange weiterlesen.</p><ol class='kischritte'>" + ROLLEN.map(function (r) { var z = p.r[r[0]]; return '<li class="' + (z === 2 ? "da" : z === 1 ? "an" : "") + '"><i>' + (z === 2 ? HAKEN : "") + "</i><span><b>" + r[1] + "</b> " + r[2] + "</span></li>"; }).join("") + "</ol><p class='klein' data-kiuhr='1'>" + dauer(n) + "</p>"; }
  function leerHtml(x) { return "<h3>Gründliche KI-Prüfung</h3><p class='leise'>" + (x === "limit" ? "Das kostenlose Tageskontingent der KI ist für heute verbraucht. Ab " + wiederAb() + " Uhr geht es weiter." : x ? "Das hat gerade nicht geklappt. Versuch es in ein paar Minuten noch einmal." : "Fünf Rollen prüfen nacheinander Zahlen, Meldungen, Chancen und Risiken und wägen am Ende ab. Das dauert ein paar Minuten.") + "</p>" + (x === "limit" ? "<p class='kurzfazit' hidden></p>" : "<button type='button' class='haupt klein2' data-kitief='los'>" + (x ? "Noch einmal versuchen" : "Jetzt gründlich prüfen") + "</button>"); }
  function maleTief(s, k) {                                                             // immer frisch suchen, die Tafel kann inzwischen neu gezeichnet worden sein
    var el = $("#kitief"), p = PR[s + ":" + k]; if (el && NB.Z.b === s && K.klasse() === k) { var auf = $("details", el), offenWar = auf && auf.open; el.hidden = !kann; el.innerHTML = !tiefKann ? "<h3>Das sagt die KI dazu</h3><p class='kurzfazit'></p><p class='klein'>Die KI fasst nur zusammen, was auf dieser Seite steht. Sie kann sich irren.</p>" : p && p.e ? ergebnisHtml(p.e) : p && p.an ? laufHtml(p.an) : p && p.wartet ? "<h3>Gründliche KI-Prüfung</h3><p class='leise'>Diese Aktie ist gleich dran, die KI prüft gerade eine andere.</p>" : p && p.x !== undefined ? leerHtml(p.x) : "<h3>Gründliche KI-Prüfung</h3><p class='leise'>Schaut nach, ob es schon eine Prüfung gibt.</p>"; if (offenWar && (auf = $("details", el))) auf.open = true; if (!tiefKann || p && p.x === "limit") fazit(s); }
    zeigeStand();
  }
  function stand(s) {
    if (!tiefKann) return ""; var k = K.klasse(), p = PR[s + ":" + k], e = p && p.e, l = LI[s + ":" + k] || LI[s + ":mittel"] || LI[s + ":lang"] || LI[s + ":kurz"]; if (p && p.an) return '<i class="puls"></i>KI prüft gerade, Schritt ' + Math.min(5, 1 + ROLLEN.filter(function (r) { return p.an.r[r[0]] === 2; }).length) + " von 5"; if (p && p.wartet) return "KI-Prüfung kommt gleich";
    var c = e ? e.chance : l && l.c, r = e ? e.risiko : l && l.r; return c ? "KI: Gründe " + c + ", Gefahr " + r + " von 10" : "";
  }
  function zeigeStand() {
    [].forEach.call(document.querySelectorAll("[data-kis]"), function (x) { var h = stand(x.getAttribute("data-kis")); if (x.innerHTML !== h) x.innerHTML = h; });
    var z = $("[data-kilauf]"), an = Object.keys(PR).filter(function (q) { return PR[q].an; }).map(function (q) { return K.name(q.split(":")[0]); }), n = Object.keys(PR).filter(function (q) { return PR[q].wartet; }).length; if (z) z.textContent = an.length ? "Die KI prüft gerade " + (an.length > 1 ? an.slice(0, -1).join(", ") + " und " : "") + an[an.length - 1] + " gründlich" + (n ? ", danach noch " + n + (n === 1 ? " Aktie." : " Aktien.") : ".") + " Das dauert ein paar Minuten." : leer && tiefKann ? "Die KI hat ihr Tageskontingent verbraucht. Ab " + wiederAb() + " Uhr prüft sie weiter." : "";
  }
  setInterval(function () { var u = $("[data-kiuhr]"), p = NB.Z.b && K.klasse && PR[NB.Z.b + ":" + K.klasse()]; if (u && p && p.an) u.textContent = dauer(Math.round((Date.now() - p.an.ab) / 1000)); }, 1000);
  function frageStand(s, k) { var q = s + ":" + k; if (PR[q]) return Promise.resolve(PR[q]); PR[q] = {}; return fetch(NB.D().ki + "/pruefung?s=" + encodeURIComponent(s) + "&k=" + k).then(function (r) { return r.ok ? r.json() : null; }, function () { return null; }).then(function (e) { if (!PR[q].an && !PR[q].e) PR[q] = e && e.fazit && e.t >= NB.D().kiab ? { e: e } : { x: "" }; maleTief(s, k); return PR[q]; }); }
  function starte(s, k, neu) {
    var q = s + ":" + k, p = PR[q] = { an: { ab: Date.now(), r: {} } }, uhr = 0, ab = window.AbortController ? new AbortController() : null, wecker = function () { clearTimeout(uhr); uhr = setTimeout(function () { if (ab) ab.abort(); }, 60000); }, aus = null, x = "ki"; maleTief(s, k); wecker();
    var nimm = function (j) { wecker(); if (j.s && p.an) { p.an.r[j.s] = j.da ? 2 : 1; maleTief(s, k); } if (j.fertig) aus = j.fertig; else if (j.fazit) aus = j; if (j.fehler) x = j.fehler; };
    return fetch(NB.D().ki, { method: "POST", headers: { "Content-Type": "application/json" }, signal: ab ? ab.signal : undefined, body: JSON.stringify({ seite: "aktien", auftrag: "tief", aktien: [s], klasse: k, neu: neu ? 1 : 0 }) }).then(function (r) {
      if (!r.ok) return r.json().catch(function () { return {}; }).then(nimm); if (/json/.test(r.headers.get("Content-Type") || "")) return r.json().then(nimm);
      var zeile = function (l) { if (l.slice(0, 5) !== "data:") return; try { nimm(JSON.parse(l.slice(5))); } catch (e) { } }; if (!r.body || !r.body.getReader) return r.text().then(function (t) { t.split("\n").forEach(zeile); });
      var L = r.body.getReader(), dec = new TextDecoder(), rest = ""; return (function weiter() { return L.read().then(function (z) { rest += dec.decode(z.value || new Uint8Array(0), { stream: !z.done }); var Z = rest.split("\n"); rest = z.done ? "" : Z.pop(); Z.forEach(zeile); if (!z.done) return weiter(); }); })();
    }).catch(function () { }).then(function () { clearTimeout(uhr); if (aus) { PR[q] = { e: aus }; LI[q] = { c: aus.chance, r: aus.risiko }; } else { PR[q] = { x: x }; if (x === "limit") leer = true; } maleTief(s, k); return PR[q]; });
  }
  function tief(el, s, k) { if (!NB.D().ki || !kann) { el.hidden = true; return; } maleTief(s, k); if (tiefKann) frageStand(s, k); }
  var GLEICH = 3, arbeiter = 0;                                                         // nach einer Suche: alle Fundstuecke der Reihe nach, drei gleichzeitig
  function reihe(l, k) {
    if (!tiefKann) return; l.forEach(function (s) { var q = s + ":" + k; if (!PR[q] || PR[q].x !== undefined) { PR[q] = { wartet: 1 }; schlange.push([s, k]); } }); zeigeStand();
    for (var n = Math.min(GLEICH, arbeiter + schlange.length), i = 0; arbeiter < n; i++) { arbeiter++; setTimeout(weiter, 1200 * i); }          // kurz versetzt, damit der Dienst richtig mitzaehlt
  }
  function weiter() {
    var n = schlange.shift(); if (!n) { arbeiter--; zeigeStand(); return; } var q = n[0] + ":" + n[1]; if (PR[q] && !PR[q].wartet) return weiter(); delete PR[q];
    frageStand(n[0], n[1]).then(function (p) { if (p.e || p.an) return p; if (leer) { PR[q] = { x: "limit" }; maleTief(n[0], n[1]); return PR[q]; } return starte(n[0], n[1]); }).then(weiter, weiter);
  }
  document.addEventListener("click", function (ev) { var b = ev.target.closest && ev.target.closest("[data-kitief]"), s = NB.Z.b; if (!b || !s) return; starte(s, K.klasse(), b.getAttribute("data-kitief") === "neu"); });
  function ladeListe() { if (tiefKann) fetch(NB.D().ki + "/pruefungen").then(function (r) { return r.json(); }).then(function (j) { (j.l || []).forEach(function (x) { if (x.t >= NB.D().kiab) LI[x.s + ":" + x.k] = x; }); zeigeStand(); }).catch(function () { }); }

  // Kurze Zusammenfassung in vier Saetzen, solange die gruendliche Pruefung nicht geht. Kommt eine Zahl vor, die nicht in den Daten steht, oder ein Kaufrat, zeigen wir den Text nicht.
  var faz = {};
  function zahlenOk(t, q) { var Z = {}; (q.match(/\d+(?:[.,]\d+)*/g) || []).forEach(function (z) { Z[z] = 1; }); return (t.match(/\d+(?:[.,]\d+)*/g) || []).every(function (z) { return Z[z] || /^(1|2|3|6|12|200)$/.test(z); }); }
  function fazit(s) {
    var q = K.quelle && K.quelle(s), z = function (t) { var el = $("#kitief .kurzfazit"); if (!el || NB.Z.b !== s) return; el.hidden = !t; if (!tiefKann) $("#kitief").hidden = !t; if (t) el.innerHTML = t; };
    if (!K.braucht || !kann || !q) return z(""); var f = faz[s]; if (f && f.q === q) { z(f.t && "<span>" + NB.esc(f.t) + "</span>"); return; } if (f && f.an) { z(LAEUFER_KLEIN); return; }
    faz[s] = { an: 1 }; z(LAEUFER_KLEIN); var t = ""; fetch(NB.D().ki, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ seite: "aktien", auftrag: "fazit", aktien: [s] }) }).then(function (r) { if (!r.ok) throw 0; return lies(r, function (x) { t += x; }); }).then(function () {
      t = sauber(t).t.replace(/\*+/g, "").replace(/\s+/g, " ").trim(); var gut = t.length > 60 && t.length < 900 && zahlenOk(t, q) && !/(solltest|musst|kannst) du[^.]{0,60}(kaufen|verkaufen)|jetzt kaufen|kaufempfehlung|klarer kauf|wird (sicher|bestimmt) steigen/i.test(t); faz[s] = { q: q, t: gut ? t : "" }; z(faz[s].t && "<span>" + NB.esc(faz[s].t) + "</span>");
    }).catch(function () { delete faz[s]; z(""); });
  }
  var LAEUFER_KLEIN = '<span class="leise">Die KI liest gerade alles durch.</span>';

  try { var s = JSON.parse(sessionStorage.getItem(MERK) || "null"); if (s && s.g) { G = s.g.filter(function (x) { return x && (x.r === "f" || x.r === "a") && typeof x.t === "string"; }); male(); } } catch (e) { s = null; }
  pruefe(); window.NBKI = { auf: auf, zu: zu, pruefe: pruefe, ort: function () { if (offen) neuMalen(); }, offen: function () { return offen; }, frage: frage, tief: tief, reihe: reihe, stand: stand, PR: PR, ergebnis: function (s, k) { var p = PR[s + ":" + k]; return p && p.e || null; } };
  if (location.hash === "#ki") { try { history.replaceState("", "", location.pathname + location.search); } catch (e) { } if (K.braucht && !kann) spaeter = true; auf(); } else if (s && s.o && breit()) { if (K.braucht && !kann) spaeter = true; auf(); }
})();
