"use client";

import { useEffect, useState } from "react";
import { Smartphone, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import {
  appStoreUrl,
  launchBannerUntil,
  type AppStoreState,
} from "@/lib/appLinks";
import { detectMobilePlatform } from "@/lib/platformDetection";

export const launchBannerStorageKey = (phase: AppStoreState) =>
  `appLaunchBanner:${phase}`;

const actionClass =
  "px-3 py-1.5 text-sm font-medium text-white bg-teal-600 hover:bg-teal-700 rounded-lg transition-colors whitespace-nowrap";

/**
 * Dismissible homepage announcement of the iPhone/iPad app (BITB-539). The
 * dismissal is remembered per phase, so dismissing "coming soon" still lets the
 * launch message show once. Renders nothing until mounted: the dismissal and
 * the end date are only known in the browser.
 */
export default function AppLaunchBanner() {
  const t = useTranslations("AppLaunchBanner");
  const storeUrl = appStoreUrl();
  const phase: AppStoreState = storeUrl ? "live" : "coming-soon";
  const [visible, setVisible] = useState(false);
  const [isIOS, setIsIOS] = useState(false);

  useEffect(() => {
    let dismissed = false;
    try {
      dismissed = !!localStorage.getItem(launchBannerStorageKey(phase));
    } catch {
      // Storage blocked: show the banner, dismissal lasts for this view only.
    }
    const until = phase === "live" ? launchBannerUntil() : null;
    const expired = !!until && Date.now() > until.getTime();
    setVisible(!dismissed && !expired);
    setIsIOS(
      detectMobilePlatform(navigator.userAgent, navigator.maxTouchPoints) ===
        "ios",
    );
  }, [phase]);

  if (!visible) return null;

  const dismiss = () => {
    try {
      localStorage.setItem(launchBannerStorageKey(phase), "1");
    } catch {
      // See above.
    }
    setVisible(false);
  };

  const bold = (chunks: React.ReactNode) => <strong>{chunks}</strong>;

  return (
    <div
      data-testid="app-launch-banner"
      className="w-full max-w-lg mb-6 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 sm:gap-3 px-4 py-3 bg-teal-50 border border-teal-200 rounded-xl text-start"
    >
      <div className="flex items-center gap-3">
        <Smartphone className="w-5 h-5 text-teal-600 shrink-0" />
        <p className="text-sm text-teal-800">
          {t.rich(phase === "live" ? "live" : "comingSoon", { b: bold })}
        </p>
      </div>
      <div className="flex items-center gap-2 self-end sm:self-auto">
        {!storeUrl ? (
          <Link href="/app" className={actionClass}>
            {t("learnMore")}
          </Link>
        ) : isIOS ? (
          <a
            href={storeUrl}
            target="_blank"
            rel="noopener noreferrer"
            className={actionClass}
          >
            {t("getOnAppStore")}
          </a>
        ) : (
          <Link href="/app" className={actionClass}>
            {t("getOnAppStore")}
          </Link>
        )}
        <button
          type="button"
          onClick={dismiss}
          className="p-1.5 text-teal-600 hover:bg-teal-100 rounded-lg transition-colors"
          aria-label={t("dismiss")}
        >
          <X className="w-4 h-4" />
        </button>
      </div>
    </div>
  );
}
