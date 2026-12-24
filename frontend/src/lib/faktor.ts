/** Höchster Faktor „Eier pro PACK" — synchron zu MAX_FAKTOR in api/konfiguration_router.py. */
export const MAX_FAKTOR = 10_000;

/** Liest eine Faktor-Eingabe: `null` = leer (kein Faktor), `undefined` = ungültig. */
export function leseFaktor(eingabe: string): number | null | undefined {
  const text = eingabe.trim();
  if (text === "") return null;
  if (!/^\d+$/.test(text)) return undefined;
  const faktor = Number(text);
  return faktor <= MAX_FAKTOR ? faktor : undefined;
}
