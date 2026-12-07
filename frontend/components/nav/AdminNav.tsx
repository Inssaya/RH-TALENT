"use client";
import Link from "next/link";
import { useApp } from "@/components/Providers";
import LanguageSelect from "./LanguageSelect";

/** Platform-admin section nav. No candidate/recruiter link ever appears here. */
export default function AdminNav() {
  const { t, user, logout } = useApp();
  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
        <Link href="/" className="text-lg font-bold tracking-tight text-brand-700">Talent<span className="text-ink">Match</span></Link>
        <nav className="flex flex-1 flex-wrap items-center gap-4 text-sm" aria-label="Main">
          <Link href="/admin" className="hover:text-brand-700">{t("Administration")}</Link>
          <Link href="/how-ai-works" className="hover:text-brand-700">{t("How the AI works")}</Link>
        </nav>
        <div className="flex items-center gap-3 text-sm">
          <LanguageSelect />
          {user && <Link href="/admin" className="hidden font-medium sm:inline">{user.full_name}</Link>}
          <Link href="/account" className="hover:text-brand-700">{t("Account")}</Link>
          <button className="btn-secondary" onClick={logout}>{t("Sign out")}</button>
        </div>
      </div>
    </header>
  );
}
