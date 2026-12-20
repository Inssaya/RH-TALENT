"use client";
import { usePathname } from "next/navigation";
import { useApp } from "./Providers";
import AppShell, { Area } from "./AppShell";
import PublicNav from "./nav/PublicNav";
import PublicFooter from "./PublicFooter";
import VerifyBanner from "./VerifyBanner";

const ROLE_AREA: Record<string, Area> = { candidate: "candidate", recruiter: "recruiter", platform_admin: "admin" };

/** Picks the page frame from the route: signed-in sections get the sidebar shell, everything else the public
 *  header and footer. Access control stays in each page (useGuard); this only decides the layout. */
export default function Chrome({ children }: { children: React.ReactNode }) {
  const path = usePathname() || "";
  const { t, user } = useApp();
  let area: Area | null = null;
  if (path.startsWith("/recruiter")) area = user?.role === "platform_admin" ? "admin" : "recruiter";
  else if (path.startsWith("/candidate")) area = "candidate";
  else if (path.startsWith("/admin")) area = "admin";
  else if ((path.startsWith("/account") || path.startsWith("/security")) && user) area = ROLE_AREA[user.role] || null;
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
