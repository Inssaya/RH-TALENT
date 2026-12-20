"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { useApp } from "@/components/Providers";
import { Logo } from "@/components/layout";
import { IconMenu, IconX } from "@/components/icons";
import LanguageSelect from "./LanguageSelect";

const ROLE_HOME: Record<string, string> = { recruiter: "/recruiter", platform_admin: "/admin", candidate: "/candidate" };
const LINKS: [string, string][] = [["/jobs", "Jobs"], ["/companies", "Companies"], ["/external-jobs", "External jobs"], ["/how-ai-works", "How the AI works"]];

/** Public header: shown on every public page. No account-management link ever appears here. */
export default function PublicNav() {
  const { t, user } = useApp();
  const path = usePathname() || "";
  const [open, setOpen] = useState(false);
  const linkCls = (href: string) =>
    `rounded-md px-3 py-2 text-sm font-medium transition-colors ${path.startsWith(href) ? "text-ink bg-slate-100" : "text-slate-600 hover:text-ink hover:bg-slate-50"}`;
  const right = user === undefined ? null : user ? (
    <Link href={ROLE_HOME[user.role] || "/"} className="btn-primary btn-sm">{t("Go to your dashboard")}</Link>
  ) : (
    <>
      <Link href="/login" className="btn-ghost btn-sm">{t("Sign in")}</Link>
      <Link href="/register" className="btn-primary btn-sm">{t("Create an account")}</Link>
    </>
  );
  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/85 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4">
        <Logo />
        <nav className="hidden flex-1 items-center gap-1 md:flex" aria-label="Main">
          {LINKS.map(([href, label]) => <Link key={href} href={href} className={linkCls(href)}>{t(label)}</Link>)}
        </nav>
        <div className="ms-auto hidden items-center gap-2 md:flex">
          <LanguageSelect />
          {right}
        </div>
        <button className="btn-ghost ms-auto p-2 md:hidden" aria-label={t("Menu")} aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? <IconX className="h-5 w-5" /> : <IconMenu className="h-5 w-5" />}
        </button>
      </div>
      {open && (
        <div className="border-t border-slate-200 bg-white px-4 py-3 md:hidden">
          <nav className="flex flex-col" aria-label="Main">
            {LINKS.map(([href, label]) => <Link key={href} href={href} className={linkCls(href)} onClick={() => setOpen(false)}>{t(label)}</Link>)}
          </nav>
          <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3"><LanguageSelect />{right}</div>
        </div>
      )}
    </header>
  );
}
