import { fehlerText, istNichtGefunden } from "@/lib/fehler";

/** Daten gibt es nur im Zustand „bereit" — alte Zahlen können nie unter neuem Filter stehen. */
export type Ladezustand<T> =
  | { status: "laedt" }
  | { status: "bereit"; daten: T }
  | { status: "fehler"; text: string; nichtGefunden: boolean };

/** Startet eine Abfrage und meldet jeden Zustand; der Rückgabewert bricht die Meldungen ab. */
export function starteLaden<T>(
  laden: () => Promise<T>,
  melde: (zustand: Ladezustand<T>) => void,
): () => void {
  let abgebrochen = false;
  melde({ status: "laedt" });
  laden()
    .then((daten) => {
      if (!abgebrochen) melde({ status: "bereit", daten });
    })
    .catch((fehler: unknown) => {
      if (abgebrochen) return;
      console.error("Laden fehlgeschlagen", fehler);
      melde({ status: "fehler", text: fehlerText(fehler), nichtGefunden: istNichtGefunden(fehler) });
    });
  return () => {
    abgebrochen = true;
  };
}
