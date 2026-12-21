"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useApp } from "./Providers";
import { PublicJob } from "./JobCard";
import { Tracking } from "./TrackingDetail";

export type Stats = {
  total: number; this_month: number; accepted: number; rejected: number;
  by_status: Record<string, number>; by_month: { month: string; count: number }[];
};
export type CandApp = Tracking & { id: string; interview: { status: string; expires_at: string | null } | null };
type Msg = { kind: "success" | "error"; text: string } | null;

type Ctx = {
  profile: any; apps: CandApp[]; stats: Stats | null; recs: PublicJob[];
  msg: Msg; busy: boolean; setMsg: (m: Msg) => void;
  run: (fn: () => Promise<unknown>, ok?: string) => Promise<void>;
};
const CandidateCtx = createContext<Ctx | null>(null);
export const useCandidate = () => useContext(CandidateCtx)!;

/** Loads the candidate's data once for every page of the candidate space (overview, applications, profile, privacy). */
export function CandidateProvider({ children }: { children: React.ReactNode }) {
  const { t } = useApp();
  const [profile, setProfile] = useState<any>(null);
  const [recs, setRecs] = useState<PublicJob[]>([]);
  const [apps, setApps] = useState<CandApp[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const p = await api("/candidate/profile");
    setProfile(p);
    api<CandApp[]>("/candidate/applications").then(setApps);
    api<Stats>("/candidate/stats").then(setStats);
    if (p.exists) api<PublicJob[]>("/candidate/recommendations").then(setRecs);
  }, []);
  useEffect(() => { load(); }, [load]);

  const run = async (fn: () => Promise<unknown>, ok?: string) => {
    setBusy(true); setMsg(null);
    try { await fn(); if (ok) setMsg({ kind: "success", text: t(ok) }); await load(); }
    catch (e) { setMsg({ kind: "error", text: t(String((e as ApiError).detail)) }); } finally { setBusy(false); }
  };
  return <CandidateCtx.Provider value={{ profile, apps, stats, recs, msg, busy, setMsg, run }}>{children}</CandidateCtx.Provider>;
}
