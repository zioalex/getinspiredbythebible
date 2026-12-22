import {
  render,
  screen,
  fireEvent,
  within,
  waitFor,
} from "@testing-library/react";
import { describe, it, expect, beforeEach, vi } from "vitest";
import CrisisResourcesCard, { dialableNumber } from "./CrisisResourcesCard";
import { renderWithIntl, renderWithIntlLocale } from "@/test/i18n-helpers";
import { crisisFixture } from "@/test/crisisFixtures";
import { getCrisisRegionOverride } from "@/lib/crisisRegion";
import enMessages from "../../messages/en.json";
import { NextIntlClientProvider } from "next-intl";
import arMessages from "../../messages/ar.json";
import itMessages from "../../messages/it.json";

describe("CrisisResourcesCard (BITB-255)", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("renders as an alert with the heading", () => {
    renderWithIntl(<CrisisResourcesCard resources={crisisFixture} />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(enMessages.Crisis.heading);
    expect(alert).toHaveAttribute("dir", "ltr");
  });

  it("renders the emergency number as a prominent tel: link", () => {
    renderWithIntl(<CrisisResourcesCard resources={crisisFixture} />);
    const link = screen.getByRole("link", { name: /Emergency number: 112/ });
    expect(link).toHaveAttribute("href", "tel:112");
  });

  it("strips spaces, dashes and parentheses from tel:/sms: hrefs", () => {
    expect(dialableNumber("+39 02 2327 2327")).toBe("+390223272327");
    expect(dialableNumber("(116) 123")).toBe("116123");
    expect(dialableNumber("1-800-273-8255")).toBe("18002738255");
    renderWithIntl(<CrisisResourcesCard resources={crisisFixture} />);
    expect(
      screen.getByRole("link", { name: "Call Telefono Amico" }),
    ).toHaveAttribute("href", "tel:+390223272327");
    expect(
      screen.getByRole("link", { name: "Text Telefono Amico" }),
    ).toHaveAttribute("href", "sms:+393240117252");
    expect(
      screen.getByRole("link", { name: "Call Samaritans" }),
    ).toHaveAttribute("href", "tel:116123");
  });

  it("omits text/call links a line does not have, and shows hours + url", () => {
    renderWithIntl(<CrisisResourcesCard resources={crisisFixture} />);
    expect(screen.queryByRole("link", { name: "Text Samaritans" })).toBeNull();
    expect(screen.getByText("10:00-24:00")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /telefonoamico\.it/ }),
    ).toHaveAttribute("href", "https://www.telefonoamico.it");
  });

  it("links to findahelpline.com", () => {
    renderWithIntl(<CrisisResourcesCard resources={crisisFixture} />);
    expect(
      screen.getByRole("link", { name: enMessages.Crisis.international }),
    ).toHaveAttribute("href", "https://findahelpline.com");
  });

  it.each([
    ["empty", ""],
    ["javascript:", "javascript:alert(1)"],
  ])("hides the international link for a %s url (BITB-433)", (_l, url) => {
    renderWithIntl(
      <CrisisResourcesCard
        resources={{ ...crisisFixture, international_url: url }}
      />,
    );
    expect(
      screen.queryByRole("link", { name: enMessages.Crisis.international }),
    ).toBeNull();
    expect(screen.getByText("Telefono Amico")).toBeInTheDocument();
  });

  const lineWithUrl = (url: string) => ({
    ...crisisFixture,
    lines: [{ name: "Line X", phone: "111", sms: null, hours: null, url }],
  });

  it.each([
    "javascript:alert(1)",
    "example.org",
    "https://",
    "ftp://example.org",
  ])("shows no website link for the line url %s (BITB-443)", (url) => {
    renderWithIntl(<CrisisResourcesCard resources={lineWithUrl(url)} />);
    const item = screen.getByRole("listitem");
    expect(item).toHaveTextContent("Line X");
    const links = within(item).getAllByRole("link");
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveAttribute("href", "tel:111");
  });

  it("links a valid line url, trimmed (BITB-443)", () => {
    renderWithIntl(
      <CrisisResourcesCard
        resources={lineWithUrl("  https://example.org/help  ")}
      />,
    );
    expect(
      screen.getByRole("link", { name: "example.org/help" }),
    ).toHaveAttribute("href", "https://example.org/help");
  });

  it("renders without an emergency number or lines (international only)", () => {
    renderWithIntl(
      <CrisisResourcesCard
        resources={{
          ...crisisFixture,
          country: null,
          country_source: "none",
          emergency: null,
          lines: [],
        }}
      />,
    );
    expect(screen.queryByRole("link", { name: /Emergency/ })).toBeNull();
    expect(
      screen.getByRole("button", { name: enMessages.Crisis.chooseCountry }),
    ).toBeInTheDocument();
  });

  it("is right-to-left for Arabic", () => {
    render(
      <NextIntlClientProvider locale="ar" messages={arMessages}>
        <CrisisResourcesCard resources={crisisFixture} />
      </NextIntlClientProvider>,
    );
    const alert = screen.getByRole("alert");
    expect(alert).toHaveAttribute("dir", "rtl");
    expect(alert).toHaveTextContent(arMessages.Crisis.heading);
  });

  it("uses localized strings (it)", () => {
    renderWithIntlLocale(
      <CrisisResourcesCard resources={crisisFixture} />,
      "it",
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      itMessages.Crisis.heading,
    );
    expect(
      screen.getByRole("link", { name: "Chiama Telefono Amico" }),
    ).toBeInTheDocument();
  });

  it("opens a country picker, stores the override and notifies", async () => {
    const onRegionChange = vi.fn();
    renderWithIntl(
      <CrisisResourcesCard
        resources={crisisFixture}
        onRegionChange={onRegionChange}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Not in Italy?" }));
    const select = screen.getByLabelText(enMessages.Crisis.chooseCountry);
    const options = within(select).getAllByRole("option");
    expect(options.map((o) => o.getAttribute("value"))).toEqual(
      expect.arrayContaining(["AR", "AT", "IT", "US"]),
    );
    fireEvent.change(select, { target: { value: "AT" } });
    expect(getCrisisRegionOverride()).toBe("AT");
    expect(onRegionChange).toHaveBeenCalledWith("AT");
    expect(await screen.findByRole("status")).toHaveTextContent("Austria");
  });

  it("shows the local-emergency hint with a tappable 112 when emergency is null", () => {
    renderWithIntl(
      <CrisisResourcesCard
        resources={{
          ...crisisFixture,
          country: null,
          country_source: "none",
          emergency: null,
          lines: [],
        }}
      />,
    );
    const hint = screen.getByTestId("crisis-local-emergency");
    expect(hint).toHaveTextContent(
      "Call your local emergency number (112 works from most mobile phones).",
    );
    const link = within(hint).getByRole("link", {
      name: "Call emergency number 112",
    });
    expect(link).toHaveAttribute("href", "tel:112");
    expect(link.className).toContain("min-w-[44px]");
    expect(link.className).toContain("min-h-[44px]");
  });

  it("does not show the local-emergency hint when an emergency number is known", () => {
    renderWithIntl(<CrisisResourcesCard resources={crisisFixture} />);
    expect(screen.queryByTestId("crisis-local-emergency")).toBeNull();
  });

  it("localizes the hint with a 112 dial link in every locale", async () => {
    const locales = [
      "en",
      "it",
      "de",
      "es",
      "fr",
      "pt",
      "ar",
      "ru",
      "zh",
      "hi",
      "ko",
    ];
    for (const locale of locales) {
      const messages = (await import(`../../messages/${locale}.json`)).default;
      const { unmount } = render(
        <NextIntlClientProvider locale={locale} messages={messages}>
          <CrisisResourcesCard
            resources={{ ...crisisFixture, emergency: null, lines: [] }}
          />
        </NextIntlClientProvider>,
      );
      const hint = screen.getByTestId("crisis-local-emergency");
      const link = within(hint).getByRole("link", {
        name: messages.Crisis.emergencyNumberAria.replace("{number}", "112"),
      });
      expect(link).toHaveAttribute("href", "tel:112");
      expect(hint.textContent).not.toContain("<dial>");
      unmount();
    }
  });

  it("shows the note only when the region update did not succeed", async () => {
    const ok = vi.fn().mockResolvedValue(true);
    const { unmount } = renderWithIntl(
      <CrisisResourcesCard resources={crisisFixture} onRegionChange={ok} />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Not in Italy?" }));
    fireEvent.change(screen.getByLabelText(enMessages.Crisis.chooseCountry), {
      target: { value: "AT" },
    });
    await waitFor(() => expect(ok).toHaveBeenCalledWith("AT"));
    expect(screen.queryByRole("status")).toBeNull();
    unmount();

    const fail = vi.fn().mockResolvedValue(false);
    renderWithIntl(
      <CrisisResourcesCard resources={crisisFixture} onRegionChange={fail} />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Not in Italy?" }));
    fireEvent.change(screen.getByLabelText(enMessages.Crisis.chooseCountry), {
      target: { value: "AT" },
    });
    expect(await screen.findByRole("status")).toHaveTextContent("Austria");
  });
});
