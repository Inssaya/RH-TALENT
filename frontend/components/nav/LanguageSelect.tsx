"use client";
import { useApp } from "@/components/Providers";
import { Locale } from "@/lib/i18n";

/** The one bit of markup genuinely identical across every nav variant — not role logic, just a shared widget. */
export default function LanguageSelect() {
  const { t, locale, setLocale } = useApp();
  return (
    <select aria-label={t("Language")} className="rounded-md border border-slate-300 bg-white px-2 py-1 text-xs"
            value={locale} onChange={(e) => setLocale(e.target.value as Locale)}>
      {/* fr/ar are temporarily blocked (not removed) during the English-first pass */}
      <option value="fr" disabled title="Coming back soon">Français (soon)</option>
      <option value="en">English</option>
      <option value="ar" disabled title="Coming back soon">العربية (soon)</option>
    </select>
  );
}
