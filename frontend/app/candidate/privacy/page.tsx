"use client";
import Link from "next/link";
import { api } from "@/lib/api";
import { useApp } from "@/components/Providers";
import { PageHeader } from "@/components/layout";

export default function CandidatePrivacy() {
  const { t } = useApp();
  const exportData = async () => {
    const blob = new Blob([JSON.stringify(await api("/candidate/export"), null, 2)], { type: "application/json" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "talentmatch-my-data.json"; a.click();
  };
  return (
    <div>
    <PageHeader title={t("Data and privacy")} subtitle={t("You decide what happens to your data.")} />
    <div className="max-w-2xl space-y-4">
      <section className="card space-y-3">
        <h2 className="h2">{t("Your rights")}</h2>
        <p className="muted">{t("You can download everything we hold about you, or delete your account and all your applications.")}</p>
        <div className="flex flex-wrap gap-2">
          <button className="btn-secondary" onClick={exportData}>{t("Download my data")}</button>
          <button className="btn-danger" onClick={() => window.confirm(t("Delete your account, your profile and all your applications? This cannot be undone.")) && api("/candidate/erase", { method: "POST" }).then(() => { window.location.href = "/"; })}>{t("Delete my account")}</button>
        </div>
      </section>
      <section className="card space-y-1">
        <h2 className="h2">{t("Learn more")}</h2>
        <ul className="list-disc space-y-1 ps-5 text-sm">
          <li><Link className="text-brand-700 underline" href="/legal/privacy">{t("Privacy and your rights")}</Link></li>
          <li><Link className="text-brand-700 underline" href="/how-ai-works">{t("How the AI works")}</Link></li>
          <li><Link className="text-brand-700 underline" href="/legal/terms">{t("Terms of use")}</Link></li>
        </ul>
      </section>
    </div>
    </div>
  );
}
