import { describe, it, expect } from "vitest";
import { normalizeCrisisResources, usableWebUrl } from "./crisisResources";
import { crisisFixture } from "@/test/crisisFixtures";

const EMPTY = {
  kind: "self_harm",
  country: null,
  country_source: "none",
  emergency: null,
  lines: [],
  international_url: "",
  available_countries: [],
};

describe("normalizeCrisisResources (BITB-433)", () => {
  it.each([undefined, null, "oops", 5, [], true])(
    "turns %j into the empty card",
    (raw) => {
      expect(normalizeCrisisResources(raw)).toEqual(EMPTY);
    },
  );

  it("turns an empty object into the empty card", () => {
    expect(normalizeCrisisResources({})).toEqual(EMPTY);
  });

  it("keeps a valid payload unchanged", () => {
    expect(normalizeCrisisResources(crisisFixture)).toEqual(crisisFixture);
  });

  it("is lossy per field: one bad field does not drop the others", () => {
    const out = normalizeCrisisResources({
      kind: "bogus",
      country: 5,
      emergency: { number: "112" },
      lines: 5,
      international_url: 7,
      available_countries: ["IT", 3, "US"],
    });
    expect(out.kind).toBe("self_harm");
    expect(out.country).toBeNull();
    expect(out.emergency).toEqual({ number: "112" });
    expect(out.lines).toEqual([]);
    expect(out.international_url).toBe("");
    expect(out.available_countries).toEqual(["IT", "US"]);
  });

  it("keeps threat_to_others and drops blank / malformed emergency", () => {
    expect(normalizeCrisisResources({ kind: "threat_to_others" }).kind).toBe(
      "threat_to_others",
    );
    expect(
      normalizeCrisisResources({ emergency: { number: "  " } }).emergency,
    ).toBeNull();
    expect(
      normalizeCrisisResources({ emergency: { nope: 1 } }).emergency,
    ).toBeNull();
    expect(normalizeCrisisResources({ emergency: "112" }).emergency).toBeNull();
  });

  it("keeps lines with a string name and coerces optional fields", () => {
    const out = normalizeCrisisResources({
      lines: [
        { name: "A", phone: "116", sms: 5, hours: null, url: "https://a.org" },
        { phone: "1" },
        "junk",
        { name: 3 },
      ],
    });
    expect(out.lines).toEqual([
      { name: "A", phone: "116", sms: null, hours: null, url: "https://a.org" },
    ]);
  });
});

describe("usableWebUrl (BITB-433)", () => {
  it.each([
    ["https://example.org", "https://example.org"],
    ["http://example.org/x", "http://example.org/x"],
    ["HTTPS://example.org", "HTTPS://example.org"],
    ["  https://example.org  ", "https://example.org"],
  ])("accepts %j", (raw, expected) => {
    expect(usableWebUrl(raw)).toBe(expected);
  });

  it.each([
    "",
    "   ",
    "example.org",
    "javascript:alert(1)",
    "tel:112",
    "https://",
    "ht tp://x",
    "https:example.org",
    "ftp://example.org",
    null,
    undefined,
    5,
  ])("rejects %j", (raw) => {
    expect(usableWebUrl(raw)).toBeNull();
  });
});
