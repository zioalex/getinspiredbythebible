/** BITB-485: Markdown images in an answer are shown as their alt text, never loaded. */
import { describe, it, expect } from "vitest";
import ChatMessage from "./ChatMessage";
import { renderWithIntl } from "@/test/i18n-helpers";

function renderAnswer(content: string) {
  return renderWithIntl(
    <ChatMessage message={{ role: "assistant", content }} />,
  );
}

const CASES: [string, string][] = [
  ["inline", "Look ![a dove](https://outside.test/p.png?q=1) here"],
  [
    "reference style",
    "Look ![a dove][1] here\n\n[1]: https://outside.test/p.png",
  ],
  ["data URL", "![a dove](data:image/png;base64,iVBORw0KGgo=)"],
  ["in a list item", "- one ![a dove](https://outside.test/p.png)"],
  [
    "in a link",
    "[![a dove](https://outside.test/p.png)](https://outside.test/page)",
  ],
  ["in bold", "**![a dove](//outside.test/p.png)**"],
];

describe("images in answers", () => {
  it.each(CASES)("shows only the alt text (%s)", (_name, content) => {
    const { container } = renderAnswer(content);
    expect(container.querySelector("img")).toBeNull();
    expect(container).toHaveTextContent("a dove");
  });
});
