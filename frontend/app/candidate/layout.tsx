"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useApp } from "@/components/Providers";
import { CandidateProvider, useCandidate } from "@/components/CandidateContext";
import { Alert, Spinner, useGuard } from "@/components/ui";

const TABS: [string, string][] = [
  ["/candidate", "Overview"], ["/candidate/applications", "Applications"],
  ["/candidate/profile", "Profile and CV"], ["/candidate/privacy", "Data and privacy"],
];

function Shell({ children }: { children: React.ReactNode }) {
  const { t } = useApp();
  const path = usePathname() || "";
  const { profile, msg, apps } = useCandidate();
  if (!profile) return <Spinner />;
  return (
    <div className="space-y-6">
      <div>
        <h1 className="h1">{t("My space")}</h1>
        <nav className="mt-3 flex flex-wrap gap-1 border-b border-slate-200" aria-label={t("My space")}>
          {TABS.map(([href, label]) => {
            const active = href === "/candidate" ? path === href : path.startsWith(href);
            return (
              <Link key={href} href={href} aria-current={active ? "page" : undefined}
                    className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium transition ${
                      active ? "border-slate-900 text-slate-900" : "border-transparent text-slate-500 hover:text-slate-900"}`}>
                {t(label)}{href === "/candidate/applications" && apps.length > 0 ? ` (${apps.length})` : ""}
              </Link>
            );
          })}
        </nav>
      </div>
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      {children}
    </div>
  );
}

export default function CandidateLayout({ children }: { children: React.ReactNode }) {
  const user = useGuard("candidate");
  if (!user) return <Spinner />;
  return <CandidateProvider><Shell>{children}</Shell></CandidateProvider>;
}
