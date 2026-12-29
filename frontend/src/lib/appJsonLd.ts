/**
 * `MobileApplication` structured data for the store apps (BITB-539). Android is
 * always listed; iOS only once there is an App Store link. No ratings: we have
 * none to cite.
 */
export function buildMobileAppNodes({
  name,
  playStoreUrl,
  appStoreUrl,
}: {
  name: string;
  playStoreUrl: string;
  appStoreUrl: string | null;
}): Record<string, unknown>[] {
  const node = (operatingSystem: string, installUrl: string) => ({
    "@type": "MobileApplication",
    name,
    operatingSystem,
    applicationCategory: "LifestyleApplication",
    offers: { "@type": "Offer", price: "0", priceCurrency: "USD" },
    installUrl,
  });

  return [
    node("Android", playStoreUrl),
    ...(appStoreUrl ? [node("iOS, iPadOS", appStoreUrl)] : []),
  ];
}
