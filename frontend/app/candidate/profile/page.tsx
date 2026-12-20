"use client";
import { api } from "@/lib/api";
import { useApp } from "@/components/Providers";
import { useCandidate } from "@/components/CandidateContext";
import { PageHeader } from "@/components/layout";
import { IconUpload } from "@/components/icons";
import { Alert } from "@/components/ui";
import { LANGS } from "@/lib/labels";

function experienceLabel(months: number, t: (k: string, v?: Record<string, string | number>) => string) {
  if (!months) return t("Not found in the CV");
  if (months < 12) return t("{n} month(s)", { n: months });
  return t("{n} year(s)", { n: Math.round((months / 12) * 10) / 10 });
}

export default function CandidateProfile() {
  const { t, user } = useApp();
  const { profile, busy, run } = useCandidate();
  const d = profile.data;
  const verified = !!user?.email_verified;
  const upload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData(); fd.set("file", file);
    run(() => api("/candidate/profile/cv", { method: "POST", body: fd }), "CV analysed. Check your profile below and validate it.");
  };
  return (
    <div>
      <PageHeader title={t("Profile and CV")} subtitle={t("Your profile is built from your CV. Check it, correct it, and choose how recruiters and alerts can reach you.")} />
      <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
        <div className="space-y-6">
          <label htmlFor="cv" className={`card flex cursor-pointer items-center gap-4 border-dashed transition hover:border-brand-500 ${busy ? "opacity-60" : ""}`}>
            <span className="grid h-11 w-11 shrink-0 place-items-center rounded-lg bg-brand-50 text-brand-600"><IconUpload className="h-5 w-5" /></span>
            <span className="min-w-0">
              <span className="block font-medium text-ink">{profile.exists ? t("Replace my CV") : t("Upload my CV to build my profile")}</span>
              <span className="muted">{busy ? t("Reading your CV…") : t("PDF, DOCX, ODT, RTF, TXT or an image, up to 10 MB")}</span>
            </span>
            <input id="cv" type="file" className="sr-only" onChange={upload} disabled={busy} accept=".pdf,.docx,.odt,.rtf,.txt,.png,.jpg,.jpeg,application/pdf,image/*" />
          </label>

          {profile.exists && (
            <form className="card space-y-5" key={profile.updated_at} onSubmit={(e) => {
              e.preventDefault(); const f = new FormData(e.currentTarget);
              run(() => api("/candidate/profile", { method: "PUT", json: {
                title: f.get("title"), summary: f.get("summary"), location: f.get("location"),
                skills: String(f.get("skills")).split(",").map((s) => s.trim()).filter(Boolean),
                visible_to_recruiters: !!f.get("visible"), alerts: !!f.get("alerts"), alerts_instant: !!f.get("alerts_instant") } }), "Profile saved.");
            }}>
              <div><h2 className="h2">{t("Your profile")}</h2>
                {!profile.validated && <p className="muted mt-0.5">{t("Extracted automatically from your CV. Correct it if needed, then save.")}</p>}</div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div><label className="label" htmlFor="title">{t("Headline")}</label><input id="title" name="title" className="input" defaultValue={d.title} placeholder={t("e.g. Data engineer")} /></div>
                <div><label className="label" htmlFor="location">{t("City")}</label><input id="location" name="location" className="input" defaultValue={d.location} placeholder={t("e.g. Casablanca, Maroc")} /></div>
              </div>
              <div><label className="label" htmlFor="summary">{t("Summary")}</label><textarea id="summary" name="summary" rows={3} className="input" defaultValue={d.summary} /></div>
              <div><label className="label" htmlFor="skills">{t("Skills")}</label>
                <textarea id="skills" name="skills" rows={4} className="input" defaultValue={[...d.skills.map((s: any) => s.label), ...(d.raw_skills || [])].join(", ")} />
                <p className="hint">{t("Separate skills with commas.")}</p></div>

              <fieldset className="space-y-3 border-t border-slate-100 pt-5">
                <legend className="h3 mb-2">{t("Visibility and alerts")}</legend>
                {!verified && <Alert kind="warning">{t("Confirm your e-mail address to become visible to recruiters or receive job alerts.")}</Alert>}
                <label className="flex items-start gap-3 text-sm"><input type="checkbox" name="visible" defaultChecked={profile.visible_to_recruiters} disabled={!verified} className="mt-0.5 h-4 w-4 accent-brand-600" />
                  <span>{t("Let recruiters find my profile and invite me to apply (optional, you can change this at any time).")}</span></label>
                <label className="flex items-start gap-3 text-sm"><input type="checkbox" name="alerts" defaultChecked={profile.alerts} disabled={!verified} className="mt-0.5 h-4 w-4 accent-brand-600" />
                  <span>{t("Send me a weekly e-mail with new matching jobs.")}</span></label>
                <label className="flex items-start gap-3 ps-7 text-sm"><input type="checkbox" name="alerts_instant" defaultChecked={profile.alerts_instant} disabled={!verified} className="mt-0.5 h-4 w-4 accent-brand-600" />
                  <span>{t("Also e-mail me right away when a job that matches my profile well is published. Every optional e-mail has an unsubscribe link.")}</span></label>
              </fieldset>
              <div className="flex justify-end border-t border-slate-100 pt-5"><button className="btn-primary" disabled={busy}>{t("Save and validate")}</button></div>
            </form>
          )}
        </div>

        {profile.exists && (
          <aside className="space-y-4">
            <div className="card space-y-4">
              <h2 className="h3">{t("Read from your CV")}</h2>
              <dl className="space-y-3 text-sm">
                <div><dt className="text-xs text-slate-500">{t("Experience")}</dt><dd className="font-medium">{experienceLabel(d.total_months || 0, t)}</dd></div>
                <div><dt className="text-xs text-slate-500">{t("Languages")}</dt>
                  <dd className="mt-1 flex flex-wrap gap-1.5">{(d.languages || []).length ? (d.languages || []).map((l: any) =>
                    <span key={l.code} className="chip">{t(LANGS[l.code] || l.code)}{l.level ? ` · ${l.level}` : ""}</span>) : "—"}</dd></div>
                <div><dt className="text-xs text-slate-500">{t("Positions found")}</dt>
                  <dd className="mt-1 space-y-1.5">{(d.experiences || []).length ? (d.experiences || []).slice(0, 5).map((e: any, i: number) => (
                    <p key={i} className="leading-snug"><span className="font-medium">{e.title || t("Untitled")}</span>
                      {e.company && <span className="text-slate-500"> · {e.company}</span>}</p>)) : "—"}</dd></div>
              </dl>
            </div>
            <p className="px-1 text-xs text-slate-500">{t("Something wrong? Edit the fields on the left. Recruiters see the profile you validate.")}</p>
          </aside>
        )}
      </div>
    </div>
  );
}
