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

/** The signed-in user, read on the server from the session cookie, so the first paint already has the right
 *  navigation (sidebar for signed-in users, top bar for visitors) instead of jumping after a client-side check. */
export async function getSessionUser() {
  const token = (await cookies()).get("tm_session")?.value;
  if (!token) return null;
  const base = process.env.API_INTERNAL_URL || "http://localhost:8000";
  try {
    const res = await fetch(`${base}/api/auth/me`, { headers: { cookie: `tm_session=${token}` }, cache: "no-store" });
    return res.ok ? await res.json() : null;
  } catch {
    return undefined; // unknown: the client will check
  }
}
