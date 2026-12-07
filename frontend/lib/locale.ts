import { cookies } from "next/headers";
import { Locale, translate } from "./i18n";

// French and Arabic are temporarily blocked (not removed): translations stay in the dictionaries,
// but only "en" is served while the English-first pass is in progress.
export async function getLocale(): Promise<Locale> {
  return "en";
}

export async function getT() {
  const locale = await getLocale();
  return { locale, t: (k: string, vars?: Record<string, string | number>) => translate(locale, k, vars) };
}
