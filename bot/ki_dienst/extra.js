// NecroBull: Zusatzseite des Chef-Kontos (extra.html). Was auf ihr steht, liegt weder hier noch bei GitHub: Es kommt beim Hochladen als fertiges Paket vom Mac mit (Ordner privat/, ki_einrichten.sh).
// Fehlt das Paket, gibt es die Seite nicht, alles andere laeuft genauso.
//   extra_haupt.bin  das Paket fuer das Chef-Konto, schon gepackt. Der Dienst reicht es nur durch, das kostet keine Rechenzeit
//   extra_gast.bin   ein kleines Paket fuer die zweite Person einer Runde zu zweit, nur mit gueltigem Code (konto.js, tu: "runde")
//   extra_kopf.txt   {v: Fassung, n: Name im Menue, i: Zeichen im Menue}
//   extra_figuren.txt  besondere Figuren ab Nummer 24: {Nummer: {fuer: "c" Chef oder "m" zweite Person, n: Name, g: Gruss, farbe, bild: das Profilbild, rezept: so baut figur.js sie in 3D}}
import HAUPT from "./privat/extra_haupt.bin";
import GAST from "./privat/extra_gast.bin";
import KOPF from "./privat/extra_kopf.txt";
import FIGUREN from "./privat/extra_figuren.txt";

let K = null; try { const k = JSON.parse(KOPF); if (k && typeof k.v === "string" && k.n && HAUPT.byteLength > 100) K = k; } catch { }
export const extraDa = () => !!K, extraKopf = () => (K ? { v: K.v, n: K.n, i: K.i } : null);
export function extraPaket(gast, v, kopf) {                                    // v = welche Fassung das Geraet schon hat
  if (!K) return { fehler: "fehlt" }; if (v === K.v) return { gleich: 1, v: K.v };
  return new Response(gast ? GAST : HAUPT, { encodeBody: "manual", headers: kopf({ "Content-Type": "text/javascript; charset=utf-8", "Content-Encoding": "gzip", "X-Fassung": K.v }) });
}

// ---------------------------------------------------------------- besondere Figuren. Waehlen kann sie nur, wem sie gehoeren (konto.js). Ansehen kann sie jeder, zum Beispiel in der Abstimmung
let F = {}; try { const f = K ? JSON.parse(FIGUREN) : null; if (f && typeof f === "object") F = f; } catch { }
export const figurFuer = (r) => Object.keys(F).filter((n) => (F[n].fuer === "c" ? r.c : r.m)).map((n) => ({ f: +n, n: F[n].n, g: F[n].g || "" }));
export function figurZeig(u, kopf) {                                          // GET /figur?n=24 ist das Bild, mit &r=1 das Rezept
  const x = Object.hasOwn(F, u.searchParams.get("n") || "") ? F[u.searchParams.get("n")] : null, lang = { "Cache-Control": "public, max-age=86400" }; if (!x) return new Response(null, { status: 404, headers: kopf() });
  if (u.searchParams.get("r")) return new Response(JSON.stringify({ farbe: x.farbe, ...x.rezept }), { headers: kopf({ "Content-Type": "application/json; charset=utf-8", ...lang }) });
  if (!x.b) x.b = Uint8Array.from(atob(x.bild), (c) => c.charCodeAt(0)); return new Response(x.b, { headers: kopf({ "Content-Type": "image/webp", ...lang }) });
}
