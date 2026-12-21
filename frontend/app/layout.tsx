import type { Metadata } from "next";
import Chrome from "@/components/Chrome";
import Providers from "@/components/Providers";
import { translate } from "@/lib/i18n";
import { getLocale, getSessionUser } from "@/lib/locale";
import { SITE_URL } from "@/lib/api";
import "./globals.css";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: { default: "TalentMatch", template: "%s · TalentMatch" },
  description: "Recruitment platform with explainable AI screening. The AI sorts and explains; a human always decides.",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const locale = await getLocale();
  const user = await getSessionUser();
  const t = (k: string) => translate(locale, k);
  return (
    <html lang={locale} dir={locale === "ar" ? "rtl" : "ltr"}>
      <body className="flex min-h-screen flex-col">
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:m-2 focus:rounded focus:bg-white focus:p-2">{t("Skip to content")}</a>
        <Providers initialLocale={locale} initialUser={user}>
          <Chrome>{children}</Chrome>
        </Providers>
      </body>
    </html>
  );
}
