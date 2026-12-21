"use client";
import { use } from "react";
import InterviewRoom from "@/components/InterviewRoom";
import { useApp } from "@/components/Providers";

export default function CandidateInterview({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { t } = useApp();
  return <InterviewRoom base={`/candidate/applications/${id}/interview`} back={{ href: "/candidate/applications", label: t("Applications") }} />;
}
