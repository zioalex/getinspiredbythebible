import { describe, expect, it } from "vitest";
import { buildMobileAppNodes } from "./appJsonLd";

const base = { name: "Vox Quieta", playStoreUrl: "https://play.example/app" };

describe("buildMobileAppNodes", () => {
  it("lists only Android before the iOS launch", () => {
    const nodes = buildMobileAppNodes({ ...base, appStoreUrl: null });
    expect(nodes.map((n) => n.operatingSystem)).toEqual(["Android"]);
  });

  it("adds a free iOS app once there is an App Store link, with no ratings", () => {
    const nodes = buildMobileAppNodes({
      ...base,
      appStoreUrl: "https://apps.apple.com/app/id1",
    });
    expect(nodes[1]).toEqual({
      "@type": "MobileApplication",
      name: "Vox Quieta",
      operatingSystem: "iOS, iPadOS",
      applicationCategory: "LifestyleApplication",
      offers: { "@type": "Offer", price: "0", priceCurrency: "USD" },
      installUrl: "https://apps.apple.com/app/id1",
    });
    expect(JSON.stringify(nodes)).not.toMatch(/aggregateRating|"review"/);
  });
});
