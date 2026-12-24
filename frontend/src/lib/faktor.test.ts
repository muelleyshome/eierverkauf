import { describe, expect, test } from "vitest";
import { leseFaktor } from "./faktor";

describe("leseFaktor", () => {
  test.each([
    ["", null],
    ["  ", null],
    ["0", 0],
    [" 180 ", 180],
    ["10000", 10000],
  ])("liest %j als %j", (eingabe, erwartet) => {
    expect(leseFaktor(eingabe)).toBe(erwartet);
  });

  test.each(["1.5", "1,5", "-3", "10001", "abc", "1e3"])("lehnt %j ab", (eingabe) => {
    expect(leseFaktor(eingabe)).toBeUndefined();
  });
});
