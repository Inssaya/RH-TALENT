"use client";
import { usePathname } from "next/navigation";
import { useApp } from "./Providers";
import AppShell, { Area } from "./AppShell";
import PublicNav from "./nav/PublicNav";
import PublicFooter from "./PublicFooter";
import VerifyBanner from "./VerifyBanner";

const ROLE_AREA: Record<string, Area> = { candidate: "candidate", recruiter: "recruiter", platform_admin: "admin" };

/** One navigation per person: anyone signed in gets their sidebar on EVERY page (public pages included), visitors
 *  without an account get the top bar and footer. Access control stays in each page (useGuard). */
export default function Chrome({ children }: { children: React.ReactNode }) {
  const path = usePathname() || "";
  const { t, user } = useApp();
  if (user === undefined) {
    // session still loading: no navigation yet, so the page never flashes the wrong one
    return <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-4 py-10">{children}</main>;
  }
  let area: Area | null = user ? ROLE_AREA[user.role] || null : null;
  // sections that need an account keep their frame even before the redirect to /login happens
  if (!area && path.startsWith("/recruiter")) area = "recruiter";
  if (!area && path.startsWith("/candidate")) area = "candidate";
  if (!area && path.startsWith("/admin")) area = "admin";
  if (area) return <AppShell area={area}>{children}</AppShell>;
  return (
    <>
      <PublicNav />
      <VerifyBanner />
      <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-4 py-10">{children}</main>
      <PublicFooter t={t} />
    </>
  );
}
