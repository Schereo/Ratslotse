import { describe, expect, it } from "vitest";
import { darfAdmin, hatRecht } from "./rechte";

// Die Rechteprüfung der ganzen Oberfläche. Ein Fehler hier hat zwei Gestalten,
// und beide sind schlimm: jemanden aussperren, der darf — oder jemanden
// hereinlassen, der nicht darf.

describe("hatRecht", () => {
  it("erkennt ein vorhandenes Recht", () => {
    expect(hatRecht({ permissions: ["mandate"] }, "mandate")).toBe(true);
    expect(hatRecht({ permissions: ["admin", "mandate"] }, "admin")).toBe(true);
  });

  it("sagt nein zu einem Recht, das nicht dasteht", () => {
    expect(hatRecht({ permissions: ["mandate"] }, "admin")).toBe(false);
    expect(hatRecht({ permissions: [] }, "mandate")).toBe(false);
  });

  it("sagt nein, solange kein Konto da ist — auch beim Laden", () => {
    // Absicht: Ein kurz aufblitzender Link, den man gleich darauf nicht mehr
    // anklicken kann, ist schlechter als einer, der später erscheint.
    for (const u of [null, undefined, {}, { permissions: null }, { permissions: undefined }]) {
      expect(hatRecht(u as never, "mandate")).toBe(false);
    }
  });

  it("gibt immer einen echten Wahrheitswert zurück, nie undefined", () => {
    // `!!` steht aus einem Grund in der Funktion: `user?.permissions?.includes`
    // liefert sonst `undefined`, und ein `checked={undefined}` macht aus einem
    // kontrollierten Eingabefeld ein unkontrolliertes.
    expect(hatRecht(null, "mandate")).toBe(false);
    expect(typeof hatRecht(null, "mandate")).toBe("boolean");
  });

  it("prüft genau, nicht auf Teilzeichenketten", () => {
    expect(hatRecht({ permissions: ["mandate_readonly"] }, "mandate")).toBe(false);
    expect(hatRecht({ permissions: ["superadmin"] }, "admin")).toBe(false);
  });

  it("verlässt sich nicht auf einen Rollennamen", () => {
    // Der Gegenentwurf stand bis 09/2026 an sechs Stellen: `role === "admin"`.
    // Ein Konto mit der Rolle, aber ohne das Recht, darf hier nicht durch.
    expect(hatRecht({ role: "admin", permissions: [] } as never, "admin")).toBe(false);
  });
});

describe("darfAdmin", () => {
  it("hängt an seinem Recht, nicht an einem anderen", () => {
    expect(darfAdmin({ permissions: ["mandate", "council_tools"] })).toBe(false);
    expect(darfAdmin({ permissions: ["mandate", "admin"] })).toBe(true);
    expect(darfAdmin({ permissions: [] })).toBe(false);
  });
});

describe("darfWerkzeuge", () => {
  it("hängt am Recht council_tools und an keinem anderen", async () => {
    const { darfWerkzeuge } = await import("./rechte");
    expect(darfWerkzeuge({ permissions: ["council_tools"] })).toBe(true);
    expect(darfWerkzeuge({ permissions: ["mandate"] })).toBe(false);
    expect(darfWerkzeuge(null)).toBe(false);
  });
});
