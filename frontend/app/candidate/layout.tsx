"use client";
import { CandidateProvider, useCandidate } from "@/components/CandidateContext";
import { Alert, Spinner, useGuard } from "@/components/ui";

function Body({ children }: { children: React.ReactNode }) {
  const { profile, msg } = useCandidate();
  if (!profile) return <Spinner />;
  return <div className="space-y-6">{msg && <Alert kind={msg.kind}>{msg.text}</Alert>}{children}</div>;
}

/** The candidate space: navigation lives in the sidebar (AppShell); data is loaded once for all four pages. */
export default function CandidateLayout({ children }: { children: React.ReactNode }) {
  const user = useGuard("candidate");
  if (!user) return <Spinner />;
  return <CandidateProvider><Body>{children}</Body></CandidateProvider>;
}
