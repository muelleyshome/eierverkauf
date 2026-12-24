import { describe, expect, it, vi } from "vitest";
import { AxiosError } from "axios";
import { Ladezustand, starteLaden } from "./ladezustand";

const abwarten = () => new Promise((fertig) => setTimeout(fertig, 0));

describe("starteLaden", () => {
  it("verwirft beim Start die alten Daten und liefert dann die neuen", async () => {
    const verlauf: Ladezustand<number>[] = [];
    starteLaden(() => Promise.resolve(7), (z) => verlauf.push(z));
    await abwarten();
    expect(verlauf).toEqual([{ status: "laedt" }, { status: "bereit", daten: 7 }]);
  });

  it("meldet einen Fehler mit verständlichem Text statt alter Daten", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const verlauf: Ladezustand<number>[] = [];
    starteLaden(() => Promise.reject(new AxiosError("Network Error", "ERR_NETWORK")), (z) => verlauf.push(z));
    await abwarten();
    expect(verlauf[1]).toEqual({
      status: "fehler",
      text: "Der Server ist nicht erreichbar. Bitte Verbindung prüfen.",
      nichtGefunden: false,
    });
  });

  it("ignoriert Antworten nach dem Abbrechen (Filter wurde schon wieder geändert)", async () => {
    const verlauf: Ladezustand<number>[] = [];
    const abbrechen = starteLaden(() => Promise.resolve(7), (z) => verlauf.push(z));
    abbrechen();
    await abwarten();
    expect(verlauf).toEqual([{ status: "laedt" }]);
  });
});
