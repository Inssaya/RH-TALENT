"use client";
import { api } from "@/lib/api";
import { useApp } from "@/components/Providers";
import { useCandidate } from "@/components/CandidateContext";
import { Alert } from "@/components/ui";
import { LANGS } from "@/lib/labels";

export default function CandidateProfile() {
  const { t, user } = useApp();
  const { profile, busy, run } = useCandidate();
  const d = profile.data;
  const upload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData(); fd.set("file", file);
    run(() => api("/candidate/profile/cv", { method: "POST", body: fd }), "CV analysed. Check your profile below and validate it.");
  };
  return (
    <div className="max-w-2xl">
      <section className="card space-y-3">
        <h2 className="h2">{t("My profile")}</h2>
        <div><label className="label" htmlFor="cv">{profile.exists ? t("Replace my CV") : t("Upload my CV to build my profile")}</label>
          <input id="cv" type="file" className="input" onChange={upload} disabled={busy} accept=".pdf,.docx,.odt,.rtf,.txt,.png,.jpg,.jpeg,application/pdf,image/*" /></div>
        {profile.exists && (
          <form className="space-y-3" key={profile.updated_at} onSubmit={(e) => {
            e.preventDefault(); const f = new FormData(e.currentTarget);
            run(() => api("/candidate/profile", { method: "PUT", json: {
              title: f.get("title"), summary: f.get("summary"), location: f.get("location"),
              skills: String(f.get("skills")).split(",").map((s) => s.trim()).filter(Boolean),
              visible_to_recruiters: !!f.get("visible"), alerts: !!f.get("alerts"), alerts_instant: !!f.get("alerts_instant") } }), "Profile saved.");
          }}>
            {!profile.validated && <Alert kind="info">{t("This profile was extracted automatically from your CV. Correct it if needed, then save.")}</Alert>}
            <div><label className="label" htmlFor="title">{t("Title")}</label><input id="title" name="title" className="input" defaultValue={d.title} /></div>
            <div><label className="label" htmlFor="location">{t("City")}</label><input id="location" name="location" className="input" defaultValue={d.location} /></div>
            <div><label className="label" htmlFor="summary">{t("Summary")}</label><textarea id="summary" name="summary" className="input" defaultValue={d.summary} /></div>
            <div><label className="label" htmlFor="skills">{t("Skills (comma separated)")}</label>
              <textarea id="skills" name="skills" className="input" defaultValue={[...d.skills.map((s: any) => s.label), ...(d.raw_skills || [])].join(", ")} /></div>
            <p className="text-sm text-slate-600">{t("Experience")}: {Math.round((d.total_months || 0) / 12 * 10) / 10} {t("years")} · {t("Languages")}: {(d.languages || []).map((l: any) => t(LANGS[l.code] || l.code)).join(", ") || "—"}</p>
            {!user?.email_verified && <Alert kind="warning">{t("Confirm your e-mail address to become visible to recruiters or receive job alerts.")}</Alert>}
            <label className="flex items-start gap-2 text-sm"><input type="checkbox" name="visible" defaultChecked={profile.visible_to_recruiters} disabled={!user?.email_verified} className="mt-1" />
              <span>{t("Let recruiters find my profile and invite me to apply (optional, you can change this at any time).")}</span></label>
            <label className="flex items-start gap-2 text-sm"><input type="checkbox" name="alerts" defaultChecked={profile.alerts} disabled={!user?.email_verified} className="mt-1" />
              <span>{t("Send me a weekly e-mail with new matching jobs.")}</span></label>
            <label className="flex items-start gap-2 ps-6 text-sm"><input type="checkbox" name="alerts_instant" defaultChecked={profile.alerts_instant} disabled={!user?.email_verified} className="mt-1" />
              <span>{t("Also e-mail me right away when a job that matches my profile well is published. Every optional e-mail has an unsubscribe link.")}</span></label>
            <button className="btn-primary" disabled={busy}>{t("Save and validate")}</button>
          </form>
        )}
      </section>
    </div>
  );
}
