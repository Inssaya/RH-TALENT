import Link from "next/link";
import { Logo } from "./layout";

const COLS: [string, [string, string][]][] = [
  ["Find work", [["/jobs", "TalentMatch jobs"], ["/external-jobs", "External jobs"], ["/companies", "Companies"], ["/track", "I lost my tracking link"]]],
  ["Learn", [["/how-ai-works", "How the AI works"], ["/about", "About"], ["/help", "Help"]]],
  ["Legal", [["/legal/privacy", "Privacy and your rights"], ["/legal/terms", "Terms of use"]]],
];

export default function PublicFooter({ t }: { t: (k: string) => string }) {
  return (
    <footer className="border-t border-slate-200 bg-white">
      <div className="mx-auto grid max-w-6xl gap-8 px-4 py-10 sm:grid-cols-2 lg:grid-cols-[1.4fr_1fr_1fr_1fr]">
        <div className="space-y-3">
          <Logo />
          <p className="max-w-xs text-sm text-slate-500">{t("The AI sorts and explains; a human always decides.")}</p>
        </div>
        {COLS.map(([title, links]) => (
          <div key={title}>
            <p className="eyebrow">{t(title)}</p>
            <ul className="mt-3 space-y-2 text-sm">
              {links.map(([href, label]) => <li key={href}><Link href={href} className="text-slate-600 hover:text-ink">{t(label)}</Link></li>)}
            </ul>
          </div>
        ))}
      </div>
      <div className="border-t border-slate-100">
        <p className="mx-auto max-w-6xl px-4 py-4 text-xs text-slate-400">© TalentMatch · {t("A student project")}</p>
      </div>
    </footer>
  );
}
