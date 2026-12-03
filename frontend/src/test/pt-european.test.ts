import { describe, it, expect } from "vitest";
import ptMessages from "../../messages/pt.json";

/**
 * BITB-335: the app's Portuguese is European Portuguese (pt-PT; owner decision
 * 2026-12-03). Fail if known Brazilian-only forms reappear in the pt messages.
 * Keep the list in sync with WelcomeTranslationsTest/PortugueseVariantTest on Android.
 * No exceptions are needed today; add a narrow, documented one if a match is ever legitimate.
 */
const BRAZILIAN_ONLY =
  /\b(você|vocês|celular|celulares|arquivo|arquivos|baixar|baixe|baixado|salvar|salvo|salvas?|compartilh\w*|usuário|usuários|equipe|aplicativos?|trem|tela|telas|contato|conexão|solicitação|excluir|digite|insira|configurações)\b/i;

function flatten(
  obj: Record<string, unknown>,
  prefix = "",
): [string, string][] {
  return Object.entries(obj).flatMap(([k, v]) => {
    const key = prefix ? `${prefix}.${k}` : k;
    if (typeof v === "string") return [[key, v] as [string, string]];
    if (v && typeof v === "object")
      return flatten(v as Record<string, unknown>, key);
    return [];
  });
}

describe("pt.json is European Portuguese (pt-PT)", () => {
  it("contains no Brazilian-only vocabulary", () => {
    const hits = flatten(ptMessages as Record<string, unknown>)
      .filter(([, value]) => BRAZILIAN_ONLY.test(value))
      .map(([key, value]) => `${key}: ${value}`);
    expect(hits).toEqual([]);
  });

  it("contains no Brazilian gerund progressive (estou/estava + -ndo)", () => {
    const hits = flatten(ptMessages as Record<string, unknown>)
      .filter(([, value]) =>
        /\b(estou|estava|está|estão|estás)\s+\w+(ando|endo|indo)\b/i.test(
          value,
        ),
      )
      .map(([key, value]) => `${key}: ${value}`);
    expect(hits).toEqual([]);
  });
});
