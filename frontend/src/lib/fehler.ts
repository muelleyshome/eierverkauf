/**
 * Verständliche deutsche Fehlertexte für Toasts und Fehlerzustände.
 * Einzige Stelle, die Axios-Fehler auswertet — nirgends `String(e)` anzeigen.
 */
import { isAxiosError } from "axios";

const NICHT_GEFUNDEN = 404;
const ZEITUEBERSCHREITUNG = new Set(["ECONNABORTED", "ETIMEDOUT"]);

function istObjekt(wert: unknown): wert is Record<string, unknown> {
  return typeof wert === "object" && wert !== null;
}

/** Feldnamen aus der Prüffehler-Liste von FastAPI (`[{loc: ["query", "von"], …}]`). */
function felderAusPrueffehlern(detail: unknown[]): string[] {
  const felder = detail.flatMap((eintrag) => {
    if (!istObjekt(eintrag) || !Array.isArray(eintrag.loc)) return [];
    const feld: unknown = eintrag.loc[eintrag.loc.length - 1];
    return typeof feld === "string" ? [feld] : [];
  });
  return [...new Set(felder)];
}

function textAusAntwort(status: number, daten: unknown): string {
  const detail = istObjekt(daten) ? daten.detail : undefined;
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail)) {
    const felder = felderAusPrueffehlern(detail);
    return felder.length > 0 ? `Ungültige Eingabe: ${felder.join(", ")}.` : "Ungültige Eingabe.";
  }
  return `Der Server meldet einen Fehler (Status ${status}).`;
}

export function fehlerText(fehler: unknown): string {
  if (!isAxiosError(fehler)) return "Unerwarteter Fehler in der Anwendung.";
  if (fehler.response) return textAusAntwort(fehler.response.status, fehler.response.data);
  if (fehler.code && ZEITUEBERSCHREITUNG.has(fehler.code)) {
    return "Der Server antwortet nicht rechtzeitig. Bitte später erneut versuchen.";
  }
  return "Der Server ist nicht erreichbar. Bitte Verbindung prüfen.";
}

export function istNichtGefunden(fehler: unknown): boolean {
  return isAxiosError(fehler) && fehler.response?.status === NICHT_GEFUNDEN;
}
