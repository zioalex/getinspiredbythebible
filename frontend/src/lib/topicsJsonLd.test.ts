import { describe, expect, it } from "vitest";
import { safeJsonLd, topicJsonLd, topicsIndexJsonLd } from "./topicsJsonLd";

describe("topics JSON-LD (BITB-301)", () => {
  it("escapes < so a value can never close the script element", () => {
    const out = safeJsonLd({ name: "</script><b>" });
    expect(out).not.toContain("<");
    expect(JSON.parse(out).name).toBe("</script><b>");
  });

  it("builds a Home > Topics > Topic breadcrumb and one ListItem per verse", () => {
    const ld = JSON.parse(
      topicJsonLd({
        locale: "ar",
        slug: "grief",
        names: { home: "H", topics: "T" },
        topicName: "G",
        references: ["a 1:1", "b 2:2", "c 3:3"],
      }),
    );
    const [crumbs, list] = ld["@graph"];
    expect(crumbs.itemListElement.map((c: { name: string }) => c.name)).toEqual(
      ["H", "T", "G"],
    );
    expect(list.numberOfItems).toBe(3);
    expect(
      list.itemListElement.map((i: { position: number }) => i.position),
    ).toEqual([1, 2, 3]);
    expect(JSON.stringify(ld)).not.toContain("FAQPage");
  });

  it("builds only a breadcrumb for the index", () => {
    const ld = JSON.parse(topicsIndexJsonLd("en", { home: "H", topics: "T" }));
    expect(ld["@graph"]).toHaveLength(1);
    expect(ld["@graph"][0]["@type"]).toBe("BreadcrumbList");
  });
});
