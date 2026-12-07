"use client";
import { usePathname } from "next/navigation";
import { useApp } from "./Providers";
import PublicNav from "./nav/PublicNav";
import CandidateNav from "./nav/CandidateNav";
import RecruiterNav from "./nav/RecruiterNav";
import AdminNav from "./nav/AdminNav";

/**
 * Thin route-based selector — no role if/else of its own, just picks which fully separate nav to render.
 * The 7 useGuard()-gated pages (unchanged, still enforce access control) each get their own section's nav;
 * /account and /security (authenticated, role-agnostic) get whichever nav matches the user's actual role;
 * every other path — including ones a logged-in user can still visit, like /jobs/[slug] — always gets
 * PublicNav, which never shows account-management affordances regardless of session state.
 */
export default function Header() {
  const pathname = usePathname() || "";
  const { user } = useApp();

  const isAccountPage = pathname.startsWith("/account") || pathname.startsWith("/security");

  if (pathname.startsWith("/recruiter")) {
    return user?.role === "platform_admin" ? <AdminNav /> : <RecruiterNav />;
  }
  if (pathname.startsWith("/candidate")) {
    return <CandidateNav />;
  }
  if (pathname.startsWith("/admin")) {
    return <AdminNav />;
  }
  if (isAccountPage && user) {
    if (user.role === "recruiter") return <RecruiterNav />;
    if (user.role === "platform_admin") return <AdminNav />;
    return <CandidateNav />;
  }

  return <PublicNav />;
}
