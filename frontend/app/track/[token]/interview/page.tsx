"use client";
import { use } from "react";
import InterviewRoom from "@/components/InterviewRoom";
import { useApp } from "@/components/Providers";

export default function InterviewPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = use(params);
  const { t } = useApp();
  return <InterviewRoom base={`/public/track/${token}/interview`} back={{ href: `/track/${token}`, label: t("My application") }} />;
}
