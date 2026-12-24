import { describe, expect, it } from "vitest";
import { AxiosError, AxiosHeaders } from "axios";
import { fehlerText, istNichtGefunden } from "./fehler";

function antwortFehler(status: number, data: unknown): AxiosError {
  const config = { headers: new AxiosHeaders() };
  return new AxiosError(`Request failed with status code ${status}`, "ERR_BAD_REQUEST", config, {}, {
    status,
    statusText: "",
    headers: {},
    config,
    data,
  });
}

describe("fehlerText", () => {
  it("zeigt die Meldung des Backends", () => {
    expect(fehlerText(antwortFehler(400, { detail: "Pflichtspalten fehlen: Datum" }))).toBe(
      "Pflichtspalten fehlen: Datum",
    );
  });

  it("fasst Prüffehler-Listen von FastAPI zusammen, ohne englische Texte zu zeigen", () => {
    const text = fehlerText(
      antwortFehler(422, {
        detail: [
          { loc: ["query", "von"], msg: "Input should be a valid date", type: "date_parsing" },
          { loc: ["body", 0, "faktor"], msg: "Input should be less than 10000", type: "less_than_equal" },
        ],
      }),
    );
    expect(text).toBe("Ungültige Eingabe: von, faktor.");
  });

  it.each([{}, "<html>Bad Gateway</html>", null, { detail: "" }])(
    "nennt ohne brauchbare Meldung den Status (%j)",
    (data) => {
      expect(fehlerText(antwortFehler(502, data))).toBe("Der Server meldet einen Fehler (Status 502).");
    },
  );

  it("erklärt eine fehlende Verbindung", () => {
    expect(fehlerText(new AxiosError("Network Error", "ERR_NETWORK"))).toBe(
      "Der Server ist nicht erreichbar. Bitte Verbindung prüfen.",
    );
  });

  it("erklärt eine Zeitüberschreitung", () => {
    expect(fehlerText(new AxiosError("timeout of 60000ms exceeded", "ECONNABORTED"))).toBe(
      "Der Server antwortet nicht rechtzeitig. Bitte später erneut versuchen.",
    );
  });

  it("bleibt bei unbekannten Fehlern verständlich", () => {
    expect(fehlerText(new TypeError("x is undefined"))).toBe("Unerwarteter Fehler in der Anwendung.");
  });
});

describe("istNichtGefunden", () => {
  it("erkennt nur Status 404", () => {
    expect(istNichtGefunden(antwortFehler(404, { detail: "Kunde nicht gefunden." }))).toBe(true);
    expect(istNichtGefunden(antwortFehler(500, {}))).toBe(false);
    expect(istNichtGefunden(new Error("404"))).toBe(false);
  });
});
