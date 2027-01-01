import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { existsSync, readFileSync } from "fs";
import { join } from "path";
import enMessages from "../../messages/en.json";

// Mock next-intl server functions used in server components
vi.mock("next-intl/server", () => ({
  getTranslations: vi.fn().mockImplementation(({ namespace }) => {
    const ns = enMessages[namespace as keyof typeof enMessages] as Record<
      string,
      string
    >;
    return Promise.resolve((key: string, params?: Record<string, string>) => {
      let value = ns?.[key] ?? key;
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          value = value.replace(`{${k}}`, v);
        });
      }
      return value;
    });
  }),
  setRequestLocale: vi.fn(),
}));

// Mock legalDocs to avoid fs/git calls in tests
vi.mock("@/lib/legalDocs", () => ({
  getLegalDocContent: vi.fn(
    (basename: string) =>
      `# ${basename === "privacy-policy" ? "Privacy Policy" : "Terms of Service"}\n\nTest content.`,
  ),
  getLegalDocDate: vi.fn(() => new Date("2026-04-20")),
}));

// Mock remark-gfm
vi.mock("remark-gfm", () => ({ default: () => {} }));

// Mock react-markdown to render children as plain text
vi.mock("react-markdown", () => ({
  default: ({ children }: { children: string }) => (
    <div data-testid="markdown">{children}</div>
  ),
}));

// Mock next-intl navigation
vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children }: { href: string; children: React.ReactNode }) => (
    <a href={href}>{children}</a>
  ),
}));

// Minimal wrapper to provide intl context
function IntlWrapper({ children }: { children: React.ReactNode }) {
  return (
    <NextIntlClientProvider locale="en" messages={enMessages}>
      {children}
    </NextIntlClientProvider>
  );
}

describe("Privacy page", () => {
  it("renders the Privacy Policy heading from i18n", async () => {
    const { default: PrivacyPage } =
      await import("@/app/[locale]/privacy/page");
    const jsx = await PrivacyPage({
      params: Promise.resolve({ locale: "en" }),
    });
    render(<IntlWrapper>{jsx}</IntlWrapper>);
    expect(
      screen.getByRole("heading", { name: /privacy policy/i }),
    ).toBeTruthy();
  });
});

describe("Terms page", () => {
  it("renders the Terms of Service heading from i18n", async () => {
    const { default: TermsPage } = await import("@/app/[locale]/terms/page");
    const jsx = await TermsPage({ params: Promise.resolve({ locale: "en" }) });
    render(<IntlWrapper>{jsx}</IntlWrapper>);
    expect(
      screen.getByRole("heading", { name: /terms of service/i }),
    ).toBeTruthy();
  });
});

// Verify that a localized file exists for every non-English locale so the
// legal pages never silently fall back to English for a translated locale.
const legalDir = join(process.cwd(), "public", "legal");
const nonEnglishLocales = [
  "ar",
  "de",
  "es",
  "fr",
  "hi",
  "it",
  "ko",
  "pt",
  "ru",
  "zh",
];

describe("Localized legal documents", () => {
  for (const locale of nonEnglishLocales) {
    it(`privacy-policy.${locale}.md exists`, () => {
      expect(existsSync(join(legalDir, `privacy-policy.${locale}.md`))).toBe(
        true,
      );
    });

    it(`terms-of-service.${locale}.md exists`, () => {
      expect(existsSync(join(legalDir, `terms-of-service.${locale}.md`))).toBe(
        true,
      );
    });
  }
});

// BITB-353: the policy must name Azure AI Content Safety (moderation failover
// hop that receives message text) in prose and in the third-party table.
describe("privacy policy discloses Azure AI Content Safety (BITB-353)", () => {
  const allLocales = ["en", ...nonEnglishLocales];

  for (const locale of allLocales) {
    const file =
      locale === "en" ? "privacy-policy.md" : `privacy-policy.${locale}.md`;
    const raw = readFileSync(join(legalDir, file), "utf8");

    describe(locale, () => {
      it("has lastUpdated >= 2026-12-04", () => {
        const m = raw.match(/^lastUpdated:\s*(\d{4}-\d{2}-\d{2})\s*$/m);
        expect(m).not.toBeNull();
        expect(m![1] >= "2026-12-04").toBe(true);
      });

      it("mentions Azure AI Content Safety in a prose bullet", () => {
        expect(raw).toMatch(/^- \*\*Azure AI Content Safety/m);
      });

      it("has an Azure AI Content Safety row in the third-party table", () => {
        expect(raw).toMatch(/^\|\s*Azure AI Content Safety/m);
      });
    });
  }
});

// BITB-309: the policy must name OpenAI (moderation fallback) and state its
// 30-day abuse-monitoring retention honestly, in every language.
describe("privacy policy discloses OpenAI moderation (BITB-309)", () => {
  const allLocales = ["en", ...nonEnglishLocales];
  const OPENAI_URL = "https://openai.com/enterprise-privacy/";

  for (const locale of allLocales) {
    const file =
      locale === "en" ? "privacy-policy.md" : `privacy-policy.${locale}.md`;
    const raw = readFileSync(join(legalDir, file), "utf8");

    describe(locale, () => {
      it("has lastUpdated >= 2026-11-11", () => {
        const m = raw.match(/^lastUpdated:\s*(\d{4}-\d{2}-\d{2})\s*$/m);
        expect(m).not.toBeNull();
        expect(m![1] >= "2026-11-11").toBe(true);
      });

      it("links OpenAI privacy page in prose and table", () => {
        expect(raw.split(OPENAI_URL).length - 1).toBeGreaterThanOrEqual(2);
      });

      it("still links OpenRouter and Microsoft", () => {
        expect(raw).toContain("https://openrouter.ai/privacy");
        expect(raw).toContain("https://privacy.microsoft.com");
      });

      it("states the 30-day retention in the paragraph with the OpenAI link", () => {
        const paragraph = raw
          .split(/\n\s*\n/)
          .find((p) => p.includes(OPENAI_URL) && !p.startsWith("|"));
        expect(paragraph).toBeDefined();
        expect(paragraph).toContain("30");
      });

      it("has an OpenAI row in the third-party table", () => {
        expect(raw).toMatch(/^\|\s*OpenAI\s*\|/m);
      });
    });
  }

  it("en: the old blanket no-retention claim is gone", () => {
    const raw = readFileSync(join(legalDir, "privacy-policy.md"), "utf8");
    expect(raw).not.toContain("not retained by the provider beyond");
  });
});

// BITB-326: blocked messages ARE stored (up to 30 days) once capture is on, so the two
// "chat messages are not stored" bullets must carve them out in every language -- a
// blanket "not stored" next to a "blocked messages are kept" bullet is a contradiction.
describe("privacy policy carves blocked messages out of 'not stored' (BITB-326)", () => {
  const chatLabel: Record<string, string> = {
    en: "Chat messages",
    it: "Messaggi della chat",
    de: "Chat-Nachrichten",
    es: "Mensajes del chat",
    fr: "Messages de chat",
    pt: "Mensagens do chat",
    ru: "Сообщения в чате",
    zh: "聊天消息",
    ko: "채팅 메시지",
    ar: "رسائل الدردشة",
    hi: "चैट संदेश",
  };
  const blockedPhrase: Record<string, string> = {
    en: "blocked by our safety system",
    it: "bloccati dal nostro sistema di sicurezza",
    de: "Sicherheitssystem",
    es: "bloqueados por nuestro sistema de seguridad",
    fr: "bloqués par notre système de sécurité",
    pt: "bloqueadas pelo nosso sistema de segurança",
    ru: "заблокированных нашей системой безопасности",
    zh: "被我们的安全系统拦截",
    ko: "안전 시스템에 의해 차단된",
    ar: "يحجبها نظام السلامة لدينا",
    hi: "सुरक्षा प्रणाली",
  };

  for (const locale of Object.keys(chatLabel)) {
    const file =
      locale === "en" ? "privacy-policy.md" : `privacy-policy.${locale}.md`;
    const raw = readFileSync(join(legalDir, file), "utf8");
    // A bullet runs from "- **Label**" to the next bullet or blank line.
    const bullets = raw
      .split(/\n(?=- |\s*\n)/)
      .filter((b) => b.trimStart().startsWith(`- **${chatLabel[locale]}**`));

    it(`${locale}: both chat-message bullets name the blocked-message exception`, () => {
      expect(bullets).toHaveLength(2);
      for (const b of bullets) expect(b).toContain(blockedPhrase[locale]);
    });

    it(`${locale}: the GDPR rights section covers blocked-message records`, () => {
      // Once capture is on, "we collect no personally identifiable information, so clearing
      // local history fulfils most requests" is no longer the whole story.
      const rights = raw
        .split(/^## /m)
        .find(
          (sec) =>
            sec.includes("GDPR") ||
            sec.includes("RGPD") ||
            sec.includes("DSGVO") ||
            sec.includes("<privacy@voxquieta.org>"),
        );
      expect(rights).toBeDefined();
      expect(rights).toContain(blockedPhrase[locale]);
      expect(rights).toContain("30");
    });

    it(`${locale}: has lastUpdated >= 2026-11-16`, () => {
      const m = raw.match(/^lastUpdated:\s*(\d{4}-\d{2}-\d{2})\s*$/m);
      expect(m![1] >= "2026-11-16").toBe(true);
    });
  }
});

// BITB-532: the church finder passes the typed place to disciplestoday.org, app bug reports carry
// device details, and the iOS app asks before sharing chat text; all in every language.
describe("privacy policy discloses the church finder, bug reports and iOS permission (BITB-532)", () => {
  const settingsPath: Record<string, string> = {
    en: "Settings > AI processing",
    it: "Impostazioni > Elaborazione con IA",
    de: "Einstellungen > KI-Verarbeitung",
    es: "Configuración > Procesamiento con IA",
    fr: "Paramètres > Traitement par IA",
    pt: "Definições > Processamento por IA",
    ru: "Настройки > Обработка с помощью ИИ",
    zh: "设置 > AI 处理",
    ko: "설정 > AI 처리",
    ar: "الإعدادات > المعالجة بالذكاء الاصطناعي",
    hi: "सेटिंग्स > AI प्रोसेसिंग",
  };
  const deviceModel: Record<string, string> = {
    en: "device model",
    it: "modello del dispositivo",
    de: "Gerätemodell",
    es: "modelo del dispositivo",
    fr: "modèle de l'appareil",
    pt: "modelo do dispositivo",
    ru: "модель устройства",
    zh: "设备型号",
    ko: "기기 모델",
    ar: "طراز جهازك",
    hi: "डिवाइस का मॉडल",
  };

  const bugReport: Record<string, RegExp> = {
    en: /bug report/i,
    it: /segnalazion[ei] di bug/i,
    de: /Fehlerbericht/,
    es: /informes? de error/i,
    fr: /rapports? de bug/i,
    pt: /relatórios? de erro/i,
    ru: /отчёт\S* об ошибк/i,
    zh: /错误报告/,
    ko: /버그 신고/,
    ar: /(تقرير|تقارير) (ال)?(خطأ|أخطاء)/,
    hi: /बग रिपोर्ट/,
  };

  for (const locale of Object.keys(settingsPath)) {
    const file =
      locale === "en" ? "privacy-policy.md" : `privacy-policy.${locale}.md`;
    const lines = readFileSync(join(legalDir, file), "utf8").split("\n");

    describe(locale, () => {
      it("names disciplestoday.org in a bullet and in the third-party table", () => {
        const named = lines.filter((l) =>
          l.includes("https://disciplestoday.org"),
        );
        expect(named).toHaveLength(2);
        expect(named[0]).toMatch(/^- \*\*/);
        expect(named[1]).toMatch(/^\|\s*Disciples Today\s*\|/);
        expect(named[1]).toContain(
          "https://disciplestoday.org/privacy-policy/",
        );
      });

      it("says app bug reports store the device model for 90 days", () => {
        const bullet = lines.find(
          (l) =>
            l.startsWith("- **") &&
            l.includes(deviceModel[locale]) &&
            !l.includes("Crashlytics"),
        );
        expect(bullet).toBeDefined();
        expect(bullet).toMatch(/(?<!\d)90(?!\d)/);
      });

      it("covers bug reports in the email exception, retention and deletion rights", () => {
        const mentions = lines
          .join("\n")
          .split(/\n(?=- |\s*\n)/)
          .filter((block) => bugReport[locale].test(block));
        // Collected bullet, email exception, retention bullet, IP address bullet (BITB-565),
        // GDPR paragraph.
        expect(mentions).toHaveLength(5);
      });

      it("says where to withdraw the permission for AI services", () => {
        const paragraph = lines.find((l) => l.includes(settingsPath[locale]));
        expect(paragraph).toBeDefined();
        expect(paragraph).toContain("iPad");
      });

      it("has lastUpdated >= 2026-12-28", () => {
        const m = lines.join("\n").match(/^lastUpdated:\s*(\S+)\s*$/m);
        expect(m![1] >= "2026-12-28").toBe(true);
      });
    });
  }
});

// BITB-329: feedback text, contact-form data and the SMTP2GO notification e-mails are stored /
// sent, so the policy must disclose them with the retention numbers (30 / 90 / 90 days) in every
// language. The backend test api/tests/test_feedback_retention.py ties the same numbers to the
// settings defaults.
describe("privacy policy discloses feedback, contact form and SMTP2GO (BITB-329)", () => {
  const feedbackLabel: Record<string, string> = {
    en: "Feedback",
    it: "Feedback",
    de: "Feedback",
    es: "Valoraciones y comentarios",
    fr: "Retours et évaluations",
    pt: "Feedback",
    ru: "Отзывы",
    zh: "反馈",
    ko: "피드백",
    ar: "الملاحظات",
    hi: "फ़ीडबैक",
  };
  const contactLabel: Record<string, string> = {
    en: "Contact form",
    it: "Modulo di contatto",
    de: "Kontaktformular",
    es: "Formulario de contacto",
    fr: "Formulaire de contact",
    pt: "Formulário de contato",
    ru: "обратной связи",
    zh: "联系表单",
    ko: "문의 양식",
    ar: "نموذج التواصل",
    hi: "संपर्क फ़ॉर्म",
  };
  const messageIdPhrase: Record<string, string> = {
    en: "message identifier",
    it: "identificativo del messaggio",
    de: "Nachrichten-ID",
    es: "identificador del mensaje",
    fr: "identifiant du message",
    pt: "identificador da mensagem",
    ru: "идентификатор сообщения",
    zh: "消息标识符",
    ko: "메시지 식별자",
    ar: "معرّف الرسالة",
    hi: "संदेश आईडी",
  };
  const identityPhrase: Record<string, string> = {
    en: "not linked to your identity",
    it: "alla tua identità",
    de: "deiner Identität",
    es: "a tu identidad",
    fr: "votre identité",
    pt: "à sua identidade",
    ru: "вашей личностью",
    zh: "您的身份",
    ko: "귀하의 신원",
    ar: "بهويتك",
    hi: "आपकी पहचान",
  };
  // The conversation-history paragraph must carve out the rated message/reply (not "never
  // uploaded" without exception), and the GDPR paragraph must accept a date/time as an
  // identifier (users cannot see a message id).
  const historyExceptionPhrase: Record<string, string> = {
    en: "except a message and reply you choose to rate",
    it: "salvo un messaggio e la relativa risposta",
    de: "ausgenommen eine Nachricht und Antwort",
    es: "salvo un mensaje y su respuesta",
    fr: "sauf un message et sa réponse",
    pt: "exceto uma mensagem e a resposta",
    ru: "за исключением сообщения и ответа",
    zh: "但您选择评价的消息及回应除外",
    ko: "평가하기로 선택한 메시지와 답변은 예외",
    ar: "باستثناء الرسالة والرد",
    hi: "सिवाय उस संदेश और उत्तर के",
  };
  const dateTimePhrase: Record<string, string> = {
    en: "approximate date and time",
    it: "data e l'ora approssimative",
    de: "Datum und ungefähre Uhrzeit",
    es: "fecha y hora aproximadas",
    fr: "date et l'heure approximatives",
    pt: "data e a hora aproximadas",
    ru: "приблизительные дату и время",
    zh: "大致日期和时间",
    ko: "대략적인 날짜와 시간",
    ar: "التاريخ والوقت التقريبيين",
    hi: "अनुमानित तिथि और समय",
  };
  // The 30 / 90 day numbers as the policy quotes them, per language (digits + unit).
  const SMTP2GO_URL = "https://www.smtp2go.com/privacy/";

  for (const locale of Object.keys(feedbackLabel)) {
    const file =
      locale === "en" ? "privacy-policy.md" : `privacy-policy.${locale}.md`;
    const raw = readFileSync(join(legalDir, file), "utf8");
    const bullets = (label: string) =>
      raw
        .split(/\n(?=- |\s*\n)/)
        .filter((b) => b.trimStart().startsWith(`- **${label}**`));

    describe(locale, () => {
      it("feedback bullets (collected + retention) state 30 and 90 days", () => {
        const found = bullets(feedbackLabel[locale]);
        expect(found).toHaveLength(2);
        for (const b of found) {
          expect(b).toMatch(/(?<!\d)30(?!\d)/);
          expect(b).toMatch(/(?<!\d)90(?!\d)/);
          expect(b).toContain(messageIdPhrase[locale]);
        }
      });

      it("contact-form bullets (collected + retention) state 90 days", () => {
        // Collected bullet ("Contact form") and retention bullet ("Contact form messages").
        const found = raw.split(/\n(?=- |\s*\n)/).filter((b) => {
          const m = b.trimStart().match(/^- \*\*([^*]+)\*\*/);
          return (
            m !== null &&
            m[1].toLowerCase().includes(contactLabel[locale].toLowerCase())
          );
        });
        expect(found).toHaveLength(2);
        for (const b of found) expect(b).toMatch(/(?<!\d)90(?!\d)/);
      });

      it("carves the contact-form email out of 'we do not collect email'", () => {
        // The "we do not collect your email" bullet is a plain (non-bold) bullet; it must now
        // name the contact form as the exception.
        const stem = contactLabel[locale].toLowerCase();
        const lines = raw.split("\n").filter((l) => l.startsWith("- "));
        const carveOut = lines.filter(
          (l) => !l.startsWith("- **") && l.toLowerCase().includes(stem),
        );
        expect(carveOut.length).toBeGreaterThanOrEqual(1);
      });

      it("has an SMTP2GO row in the third-party table linking its privacy page", () => {
        const row = raw.split("\n").find((l) => /^\|\s*SMTP2GO\s*\|/.test(l));
        expect(row).toBeDefined();
        expect(row).toContain(SMTP2GO_URL);
      });

      it("GDPR section: feedback/contact data are findable and deletable; blocked records are 'not linked to your identity'", () => {
        const rights = raw
          .split(/^## /m)
          .find(
            (sec) =>
              sec.includes("GDPR") ||
              sec.includes("RGPD") ||
              sec.includes("DSGVO"),
          );
        expect(rights).toBeDefined();
        expect(rights).toContain(messageIdPhrase[locale]);
        expect(rights).toContain(identityPhrase[locale]);
      });

      it("conversation-history section carves out the message and reply you rate", () => {
        const history = raw
          .split(/^## /m)
          .find((x) => x.includes("Room/SQLite") && x.includes("IndexedDB"));
        expect(history).toBeDefined();
        expect(history).toContain(historyExceptionPhrase[locale]);
        expect(history).toContain(feedbackLabel[locale]);
      });

      it("GDPR section lets users identify feedback by date and time", () => {
        const rights = raw
          .split(/^## /m)
          .find(
            (x) =>
              x.includes("GDPR") || x.includes("RGPD") || x.includes("DSGVO"),
          );
        expect(rights).toContain(dateTimePhrase[locale]);
      });

      it("has lastUpdated >= 2026-11-16", () => {
        const m = raw.match(/^lastUpdated:\s*(\d{4}-\d{2}-\d{2})\s*$/m);
        expect(m![1] >= "2026-11-16").toBe(true);
      });
    });
  }
});

// BITB-565: the policy states that feedback, contact form messages and bug reports are stored without
// an IP address, and that Firebase (crash reports and analytics) is used in the Android app only, in
// every language. The backend stores no IP column for these records (api/feedback/models.py).
describe("privacy policy states the IP address rule and the Android-only Firebase scope (BITB-565)", () => {
  const ipLabel: Record<string, string> = {
    en: "IP addresses",
    it: "Indirizzi IP",
    de: "IP-Adressen",
    es: "Direcciones IP",
    fr: "Adresses IP",
    pt: "Endereços IP",
    ru: "IP-адреса",
    zh: "IP 地址",
    ko: "IP 주소",
    ar: "عناوين IP",
    hi: "IP पते",
  };

  for (const locale of Object.keys(ipLabel)) {
    const file =
      locale === "en" ? "privacy-policy.md" : `privacy-policy.${locale}.md`;
    const lines = readFileSync(join(legalDir, file), "utf8").split("\n");

    describe(locale, () => {
      it("has one IP address bullet in the retention list, before the crash report bullet", () => {
        const ip = lines.findIndex((l) =>
          l.startsWith(`- **${ipLabel[locale]}**`),
        );
        const crash = lines.findIndex(
          (l) =>
            l.startsWith("- **") && l.includes("14") && l.includes("Google"),
        );
        expect(ip).toBeGreaterThan(0);
        expect(crash).toBe(ip + 1);
        expect(
          lines.filter((l) => l.startsWith(`- **${ipLabel[locale]}**`)),
        ).toHaveLength(1);
      });

      it("says Firebase is Android only, in a paragraph, both table rows and the retention bullet", () => {
        const paragraph = lines.filter(
          (l) =>
            /^[^-|#\s]/.test(l) &&
            l.includes("Firebase") &&
            l.includes("Android") &&
            l.includes("iPad"),
        );
        expect(paragraph).toHaveLength(1);
        const rows = lines.filter((l) =>
          /^\| Firebase (Crash|Analytics)/.test(l),
        );
        expect(rows).toHaveLength(2);
        rows.forEach((r) => expect(r).toContain("Android"));
        const retention = lines.find(
          (l) =>
            l.startsWith("- **") && l.includes("14") && l.includes("Google"),
        );
        expect(retention).toContain("Android");
      });

      it("has lastUpdated >= 2026-12-30", () => {
        const m = lines.join("\n").match(/^lastUpdated:\s*(\S+)\s*$/m);
        expect(m![1] >= "2026-12-30").toBe(true);
      });
    });
  }
});
