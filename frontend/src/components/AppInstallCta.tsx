"use client";

import { useEffect, useState } from "react";
import StoreBadges from "@/components/StoreBadges";
import {
  detectMobilePlatform,
  isIOSUserAgent,
  type MobilePlatform,
} from "@/lib/platformDetection";

interface AppInstallCtaProps {
  locale: string;
  iconAlt: string;
  ctaSub: string;
  iosCtaTitle: string;
  iosCtaBody: string;
  comingSoonCaption: string;
  appStoreAlt: string;
  playAlt: string;
  playStoreUrl: string;
  /** Null while the iPhone/iPad app is "coming soon". */
  appStoreUrl: string | null;
}

/**
 * Primary call to action on the /app story page: the store badges, ordered for
 * the visitor's platform. Before the iOS launch, iPhone visitors get the
 * disabled App Store badge and the web app "Add to Home Screen" instructions.
 *
 * The platform is detected client-side (rather than server-side via the
 * User-Agent request header) so that the page this renders inside of can stay
 * a fully static server component. The state defaults to "desktop" so the very
 * first render (server HTML and the client's hydration pass) always matches;
 * the iPhone/iPad variants swap in after the `useEffect` below runs.
 */
export default function AppInstallCta({
  locale,
  iconAlt,
  ctaSub,
  iosCtaTitle,
  iosCtaBody,
  comingSoonCaption,
  appStoreAlt,
  playAlt,
  playStoreUrl,
  appStoreUrl,
}: AppInstallCtaProps) {
  const [platform, setPlatform] = useState<MobilePlatform>("desktop");
  const [isIPhone, setIsIPhone] = useState(false);

  useEffect(() => {
    setPlatform(
      detectMobilePlatform(navigator.userAgent, navigator.maxTouchPoints),
    );
    setIsIPhone(isIOSUserAgent(navigator.userAgent));
  }, []);

  const showWebApp = isIPhone && !appStoreUrl;
  const badges = (
    <StoreBadges
      locale={locale}
      platform={platform}
      playStoreUrl={playStoreUrl}
      appStoreUrl={appStoreUrl}
      appStoreAlt={appStoreAlt}
      playAlt={playAlt}
      comingSoonCaption={comingSoonCaption}
      hidePlay={showWebApp}
    />
  );

  return (
    <div className="flex flex-col sm:flex-row sm:flex-wrap sm:items-center gap-4 p-5 bg-white border border-primary-100 rounded-xl mb-12">
      <img
        src="/app-icon.png"
        alt={iconAlt}
        width={64}
        height={64}
        className="w-16 h-16 rounded-2xl shrink-0"
      />
      <div className="flex-1">
        <p className="font-semibold text-primary-900">Vox Quieta</p>
        <p className="text-sm text-gray-500">{ctaSub}</p>
        {showWebApp && (
          <>
            <div className="mt-3 mb-4">{badges}</div>
            <p className="text-sm font-medium text-gray-800">{iosCtaTitle}</p>
            <p className="text-sm text-gray-600">{iosCtaBody}</p>
          </>
        )}
      </div>
      {!showWebApp && badges}
    </div>
  );
}
