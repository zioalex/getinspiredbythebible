import { screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import Footer from "./Footer";
import { renderWithIntl } from "@/test/i18n-helpers";
import enMessages from "../../messages/en.json";

vi.mock("@/i18n/navigation", () => ({
  Link: ({ children, href }: React.PropsWithChildren<{ href: string }>) => (
    <a href={href}>{children}</a>
  ),
}));

describe("Footer", () => {
  it("renders seven links, the last one being the external Support us link", () => {
    renderWithIntl(<Footer />);

    const footer = screen.getByRole("contentinfo");
    const hrefs = Array.from(footer.querySelectorAll("a")).map((a) =>
      a.getAttribute("href"),
    );
    expect(hrefs).toEqual([
      "/app",
      "/about",
      "/topics",
      "/privacy",
      "/terms",
      "/changelog",
      "https://ko-fi.com/voxquieta?ref=web-footer",
    ]);
  });

  it("labels the Support us link with the translated Footer.supportUs copy", () => {
    renderWithIntl(<Footer />);
    expect(screen.getByText(enMessages.Footer.supportUs)).toBeInTheDocument();
  });

  it("opens the Support us link in a new tab without leaking a referrer/opener", () => {
    renderWithIntl(<Footer />);

    const supportLink = screen
      .getByText(enMessages.Footer.supportUs)
      .closest("a");
    expect(supportLink).not.toBeNull();
    expect(supportLink).toHaveAttribute("target", "_blank");
    expect(supportLink).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("renders the other six links as internal (no target/rel attributes)", () => {
    renderWithIntl(<Footer />);

    const internalLink = screen
      .getByText(enMessages.Footer.getApp)
      .closest("a");
    expect(internalLink).not.toBeNull();
    expect(internalLink).not.toHaveAttribute("target");
    expect(internalLink).not.toHaveAttribute("rel");
  });

  it("adds a decorative heart to the support link without raising its visual weight", () => {
    renderWithIntl(<Footer />);

    const supportLink = screen
      .getByText(enMessages.Footer.supportUs)
      .closest("a") as HTMLElement;
    expect(supportLink.querySelector("svg[aria-hidden='true']")).not.toBeNull();
    expect(supportLink.className).not.toMatch(
      /font-semibold|font-bold|text-base/,
    );
    const parent = supportLink.parentElement as HTMLElement;
    expect(parent.className).toContain("text-sm");
    expect(parent.className).toContain("text-gray-500");
  });

  it("renders no icon on internal links", () => {
    renderWithIntl(<Footer />);
    const internal = screen.getByText(enMessages.Footer.getApp).closest("a");
    expect(internal?.querySelector("svg")).toBeNull();
  });
});
