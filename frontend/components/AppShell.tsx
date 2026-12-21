"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { useApp } from "./Providers";
import { Logo } from "./layout";
import LanguageSelect from "./nav/LanguageSelect";
import VerifyBanner from "./VerifyBanner";
import {
  IconBriefcase, IconBuilding, IconGlobe, IconHome, IconInbox, IconLightbulb, IconLock, IconLogOut, IconMenu, IconMic,
  IconPlus, IconSearch, IconSettings, IconShield, IconUser, IconX,
} from "./icons";

export type Area = "candidate" | "recruiter" | "admin";
type Item = { href: string; label: string; Icon: typeof IconHome };
type Group = { title?: string; items: Item[] };

const NAV: Record<Area, Group[]> = {
  candidate: [
    { items: [
      { href: "/candidate", label: "Overview", Icon: IconHome },
      { href: "/candidate/applications", label: "Applications", Icon: IconInbox },
      { href: "/candidate/interviews", label: "Interviews", Icon: IconMic },
      { href: "/candidate/profile", label: "Profile and CV", Icon: IconUser },
      { href: "/candidate/privacy", label: "Data and privacy", Icon: IconLock },
    ] },
    { title: "Find work", items: [
      { href: "/jobs", label: "TalentMatch jobs", Icon: IconBriefcase },
      { href: "/external-jobs", label: "External jobs", Icon: IconGlobe },
      { href: "/companies", label: "Companies", Icon: IconBuilding },
      { href: "/how-ai-works", label: "How the AI works", Icon: IconLightbulb },
    ] },
  ],
  recruiter: [
    { items: [
      { href: "/recruiter", label: "Job posts", Icon: IconBriefcase },
      { href: "/recruiter/applications", label: "Applications", Icon: IconInbox },
      { href: "/recruiter/jobs/new", label: "New job post", Icon: IconPlus },
      { href: "/recruiter/org", label: "Organization", Icon: IconBuilding },
    ] },
    { title: "Browse", items: [
      { href: "/jobs", label: "All jobs", Icon: IconSearch },
      { href: "/companies", label: "Companies", Icon: IconBuilding },
      { href: "/how-ai-works", label: "How the AI works", Icon: IconLightbulb },
    ] },
  ],
  admin: [
    { items: [{ href: "/admin", label: "Administration", Icon: IconShield }] },
    { title: "Browse", items: [
      { href: "/jobs", label: "All jobs", Icon: IconSearch },
      { href: "/external-jobs", label: "External jobs", Icon: IconGlobe },
      { href: "/companies", label: "Companies", Icon: IconBuilding },
      { href: "/how-ai-works", label: "How the AI works", Icon: IconLightbulb },
    ] },
  ],
};
const HOME: Record<Area, string> = { candidate: "/candidate", recruiter: "/recruiter", admin: "/admin" };

/** Signed-in layout: a fixed sidebar with the section's navigation and the account block, the page on the right. */
export default function AppShell({ area, children }: { area: Area; children: React.ReactNode }) {
  const { t, user, logout } = useApp();
  const path = usePathname() || "";
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(false), [path]);

  const all = NAV[area].flatMap((g) => g.items);
  const active = all.filter((i) => path === i.href || path.startsWith(i.href + "/"))
    .sort((a, b) => b.href.length - a.href.length)[0]?.href;
  const nav = (
    <nav className="flex flex-1 flex-col gap-6 overflow-y-auto px-3 py-4" aria-label={t("Main")}>
      {NAV[area].map((g, gi) => (
        <div key={gi} className="space-y-1">
          {g.title && <p className="eyebrow px-3 pb-1">{t(g.title)}</p>}
          {g.items.map(({ href, label, Icon }) => {
            const on = href === active;
            return (
              <Link key={href} href={href} aria-current={on ? "page" : undefined}
                    className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                      on ? "bg-brand-50 text-brand-700" : "text-slate-600 hover:bg-slate-100 hover:text-ink"}`}>
                <Icon className={`h-4 w-4 ${on ? "text-brand-600" : "text-slate-400"}`} />{t(label)}
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );
  const account = (
    <div className="space-y-1 border-t border-slate-200 p-3">
      {user && (
        <div className="px-3 pb-2">
          <p className="truncate text-sm font-medium text-ink">{user.full_name || user.email}</p>
          <p className="truncate text-xs text-slate-500">{user.organization?.name || user.email}</p>
        </div>
      )}
      <Link href="/account" className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-slate-100 hover:text-ink"><IconSettings className="h-4 w-4 text-slate-400" />{t("Account")}</Link>
      <Link href="/security" className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-slate-100 hover:text-ink"><IconShield className="h-4 w-4 text-slate-400" />{t("Security")}</Link>
      <button onClick={logout} className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-slate-100 hover:text-ink"><IconLogOut className="h-4 w-4 text-slate-400" />{t("Sign out")}</button>
      <div className="px-3 pt-2"><LanguageSelect /></div>
    </div>
  );
  return (
    <div className="min-h-screen md:grid md:grid-cols-[232px_1fr] lg:grid-cols-[248px_1fr]">
      <aside className="sticky top-0 hidden h-screen flex-col border-e border-slate-200 bg-white md:flex">
        <div className="flex h-16 items-center px-6"><Logo href={HOME[area]} /></div>
        {nav}{account}
      </aside>
      <div className="flex min-w-0 flex-col">
        <div className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-slate-200 bg-white/90 px-4 backdrop-blur md:hidden">
          <Logo href={HOME[area]} />
          <button className="btn-ghost p-2" aria-label={t("Menu")} aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? <IconX className="h-5 w-5" /> : <IconMenu className="h-5 w-5" />}
          </button>
        </div>
        {open && <div className="flex flex-col border-b border-slate-200 bg-white md:hidden">{nav}{account}</div>}
        <VerifyBanner />
        <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 lg:px-10">{children}</main>
      </div>
    </div>
  );
}
