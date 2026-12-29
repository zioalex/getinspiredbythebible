import { BADGE_HEIGHT, badgeSrc, googlePlayLayout } from "@/lib/storeBadges";
import type { MobilePlatform } from "@/lib/platformDetection";

export interface StoreBadgesProps {
  locale: string;
  platform: MobilePlatform;
  playStoreUrl: string;
  /** Null while the app is "coming soon": the App Store badge is disabled. */
  appStoreUrl: string | null;
  appStoreAlt: string;
  playAlt: string;
  comingSoonCaption: string;
  /** iPhone visitors get no Google Play badge before the iOS launch. */
  hidePlay?: boolean;
}

const linkClass =
  "inline-flex rounded-lg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600";

export default function StoreBadges({
  locale,
  platform,
  playStoreUrl,
  appStoreUrl,
  appStoreAlt,
  playAlt,
  comingSoonCaption,
  hidePlay = false,
}: StoreBadgesProps) {
  const play = googlePlayLayout(locale);
  const appStoreImage = (
    // eslint-disable-next-line @next/next/no-img-element -- official artwork, served unmodified
    <img
      src={badgeSrc("app-store", locale)}
      alt={appStoreAlt}
      width={144}
      height={BADGE_HEIGHT}
      style={{ height: BADGE_HEIGHT, width: "auto" }}
      className={appStoreUrl ? undefined : "grayscale opacity-[.35]"}
    />
  );

  const appStore = appStoreUrl ? (
    <a
      key="app-store"
      href={appStoreUrl}
      target="_blank"
      rel="noopener noreferrer"
      className={linkClass}
    >
      {appStoreImage}
    </a>
  ) : (
    <div key="app-store" className="flex flex-col items-start gap-1">
      <span aria-disabled="true" className="inline-flex">
        {appStoreImage}
      </span>
      <span className="text-xs text-gray-600">{comingSoonCaption}</span>
    </div>
  );

  const googlePlay = hidePlay ? null : (
    <a
      key="google-play"
      href={playStoreUrl}
      target="_blank"
      rel="noopener noreferrer"
      className={linkClass}
    >
      <span className="block overflow-hidden" style={play.frame}>
        {/* eslint-disable-next-line @next/next/no-img-element -- official artwork, served unmodified */}
        <img
          src={badgeSrc("google-play", locale)}
          alt={playAlt}
          width={Math.round(play.image.width)}
          height={Math.round(play.image.height)}
          style={{ ...play.image, display: "block", maxWidth: "none" }}
        />
      </span>
    </a>
  );

  return (
    // The gap also gives each badge its clear space (a quarter of its height).
    <div className="flex flex-wrap items-start gap-4">
      {/* The working link comes first: Apple leads only once it is live. */}
      {platform === "ios" && appStoreUrl
        ? [appStore, googlePlay]
        : [googlePlay, appStore]}
    </div>
  );
}
