import { useCallback, useEffect, useState } from "react";
import { Ladezustand, starteLaden } from "@/lib/ladezustand";

export interface Laden<T> {
  zustand: Ladezustand<T>;
  erneut: () => void;
}

/**
 * Lädt Daten und lädt neu, sobald sich `laden` ändert — die Funktion daher
 * mit `useCallback` und den Filterwerten als Abhängigkeiten übergeben.
 */
export function useLaden<T>(laden: () => Promise<T>): Laden<T> {
  const [zustand, setZustand] = useState<Ladezustand<T>>({ status: "laedt" });
  const [versuch, setVersuch] = useState(0);
  useEffect(() => starteLaden(laden, setZustand), [laden, versuch]);
  const erneut = useCallback(() => setVersuch((v) => v + 1), []);
  return { zustand, erneut };
}
