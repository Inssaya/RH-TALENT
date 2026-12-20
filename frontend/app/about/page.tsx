import type { Metadata } from "next";
import Link from "next/link";
import { getT } from "@/lib/locale";

export const metadata: Metadata = { title: "About" };

export default async function About() {
  const { t } = await getT();
  const blocks: [string, string][] = [
    ["What it does", "Candidates describe what they want or upload a CV and see the jobs that fit best. Recruiters get applications ranked and explained, requirement by requirement."],
    ["What the AI does and does not do", "It sorts, matches and explains. It never rejects anyone automatically: a recruiter decides every outcome, and candidates can ask for a human review."],
    ["Two kinds of jobs", "TalentMatch jobs are published by companies on the platform and you apply here. External jobs are found on other websites and link out; they are kept separate and are not scored."],
    ["Who builds it", "TalentMatch is a student project by Yassine and Mehdi. It is a working prototype, not a commercial service."],
  ];
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <h1 className="h1">{t("About TalentMatch")}</h1>
      <p className="text-slate-700">{t("A recruitment platform with explainable AI screening. The AI sorts and explains; a human always decides.")}</p>
      {blocks.map(([h, p]) => (
        <section key={h} className="card space-y-1"><h2 className="h2">{t(h)}</h2><p className="text-sm leading-relaxed text-slate-700">{t(p)}</p></section>
      ))}
      <p className="text-sm text-slate-600">
        <Link className="underline" href="/how-ai-works">{t("How the AI works")}</Link> · <Link className="underline" href="/companies">{t("Companies")}</Link> ·{" "}
        <Link className="underline" href="/help">{t("Help")}</Link>
      </p>
    </div>
  );
}
