import { BADGE_HEIGHT, GOOGLE_PLAY_PNG, badgeSrc } from "@/lib/storeBadges";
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

// The Google Play file is scaled so its artwork, not the file, is BADGE_HEIGHT.
const playHeight = Math.round(
  (BADGE_HEIGHT * GOOGLE_PLAY_PNG.height) / GOOGLE_PLAY_PNG.artworkHeight,
);
const playWidth = Math.round(
  (playHeight * GOOGLE_PLAY_PNG.width) / GOOGLE_PLAY_PNG.height,
);
const playInset = -(playHeight - BADGE_HEIGHT) / 2;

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
  // Plain <img>: the official artwork is served exactly as downloaded.
  const appStoreImage = (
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
      <img
        src={badgeSrc("google-play", locale)}
        alt={playAlt}
        width={playWidth}
        height={playHeight}
        style={{
          height: playHeight,
          width: "auto",
          maxWidth: "none",
          margin: playInset,
          objectFit: "contain",
        }}
      />
    </a>
  );

  return (
    <div className="flex flex-wrap items-start gap-3">
      {platform === "ios" ? [appStore, googlePlay] : [googlePlay, appStore]}
    </div>
  );
}
