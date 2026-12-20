"use client";
import Link from "next/link";
import { useApp } from "@/components/Providers";
import LanguageSelect from "./LanguageSelect";
import { IconLightbulb, IconSearch } from "@/components/icons";

const ROLE_HOME: Record<string, string> = { recruiter: "/recruiter", platform_admin: "/admin", candidate: "/candidate" };

/**
 * Shown on every genuinely public page, regardless of whether a session cookie exists — a logged-in
 * recruiter pasting a job URL still sees this, not RecruiterNav. No "Sign out", no "Account", no
 * role-specific link ever appears here: a stranger with no account must never be confused by this nav.
 */
export default function PublicNav() {
  const { t, user } = useApp();
  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
        <Link href="/" className="text-lg font-bold tracking-tight text-brand-700">Talent<span className="text-ink">Match</span></Link>
        <nav className="flex flex-1 flex-wrap items-center gap-4 text-sm" aria-label="Main">
          <Link href="/jobs" className="flex items-center gap-1.5 hover:text-brand-700">
            <IconSearch className="h-4 w-4" />
            {t("Jobs")}
          </Link>
          <Link href="/companies" className="hover:text-brand-700">{t("Companies")}</Link>
          <Link href="/external-jobs" className="hover:text-brand-700">{t("External jobs")}</Link>
          <Link href="/how-ai-works" className="flex items-center gap-1.5 hover:text-brand-700">
            <IconLightbulb className="h-4 w-4" />
            {t("How the AI works")}
          </Link>
        </nav>
        <div className="flex items-center gap-3 text-sm">
          <LanguageSelect />
          {user === undefined ? null : user ? (
            // Unobtrusive only: a signed-in visitor on a public page gets a way back to their own
            // section, but none of the explicit account-management affordances (those stay out of PublicNav).
            <Link href={ROLE_HOME[user.role] || "/"} className="text-xs text-slate-500 hover:text-brand-700">
              {t("Signed in as {name} · Go to your dashboard", { name: user.full_name })}
            </Link>
          ) : (
            <>
              <Link href="/login" className="btn-secondary">{t("Sign in")}</Link>
              <Link href="/register" className="btn-primary">{t("Create an account")}</Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
