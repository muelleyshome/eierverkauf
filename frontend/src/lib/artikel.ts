/**
 * Anzeige-Labels für Artikel-Codes.
 *
 * Ergänzt die Verkaufseinheit in Klammern, wo der Code sie nicht schon
 * trägt. Muss synchron zu normiere_artikel() in data/importer.py bleiben.
 */
const ARTIKEL_EINHEIT: Record<string, string> = {
  "10er Kvp": "PACK",
  "6er Kvp": "PACK",
  "Lose 180": "stk",
  "Lose 20": "stk",
  "Lose unsortiert": "stk",
};

export function artikelLabel(code: string | null | undefined): string {
  if (!code) return "—";
  const einheit = ARTIKEL_EINHEIT[code];
  return einheit ? `${code} (${einheit})` : code;
}

/** Alle Codes, die normiere_artikel() vergibt — für „Artikel nicht gefunden". */
const ARTIKEL_CODES: ReadonlySet<string> = new Set([
  "10er Kvp",
  "10er Kvp (stk)",
  "6er Kvp",
  "6er Kvp (stk)",
  "Gewicht (kg)",
  "Lose 180",
  "Lose 20",
  "Lose unsortiert",
  "Sonstige",
]);

export function istBekannterArtikel(code: string): boolean {
  return ARTIKEL_CODES.has(code);
}
