// NecroBull: Zusatzseite des Chef-Kontos (extra.html). Was auf ihr steht, liegt weder hier noch bei GitHub: Es kommt beim Hochladen als fertiges Paket vom Mac mit (Ordner privat/, ki_einrichten.sh).
// Fehlt das Paket, gibt es die Seite nicht, alles andere laeuft genauso.
//   extra_haupt.bin  das Paket fuer das Chef-Konto, schon gepackt. Der Dienst reicht es nur durch, das kostet keine Rechenzeit
//   extra_gast.bin   ein kleines Paket fuer die zweite Person einer Runde zu zweit, nur mit gueltigem Code (konto.js, tu: "runde")
//   extra_kopf.txt   {v: Fassung, n: Name im Menue, i: Zeichen im Menue}
import HAUPT from "./privat/extra_haupt.bin";
import GAST from "./privat/extra_gast.bin";
import KOPF from "./privat/extra_kopf.txt";

let K = null; try { const k = JSON.parse(KOPF); if (k && typeof k.v === "string" && k.n && HAUPT.byteLength > 100) K = k; } catch { }
export const extraDa = () => !!K, extraKopf = () => (K ? { v: K.v, n: K.n, i: K.i } : null);
export function extraPaket(gast, v, kopf) {                                    // v = welche Fassung das Geraet schon hat
  if (!K) return { fehler: "fehlt" }; if (v === K.v) return { gleich: 1, v: K.v };
  return new Response(gast ? GAST : HAUPT, { encodeBody: "manual", headers: kopf({ "Content-Type": "text/javascript; charset=utf-8", "Content-Encoding": "gzip", "X-Fassung": K.v }) });
}
