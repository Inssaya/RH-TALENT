import type { Metadata } from "next";
import Doc, { Section } from "@/components/Doc";

export const metadata: Metadata = { title: "Terms of use" };

// Plain-language terms that only describe what the platform actually does. The operator must complete the bracketed
// item and have the text reviewed before opening the platform to the public (same status as the privacy notice).
const SECTIONS: Section[] = [
  { h: "What TalentMatch is", p: [
    "TalentMatch is a recruitment platform. Recruiters publish jobs, candidates apply or search, and an automated analysis ranks applications and explains the ranking. The analysis is an aid: a recruiter makes every decision.",
    "Operator and contact: [operator name and contact address]." ] },
  { h: "Using the platform", ul: [
    "Give accurate information. Do not upload documents that are not yours or that contain other people's data without a right to do so.",
    "Do not try to disrupt the service, scrape it at scale, or access accounts or data that are not yours.",
    "Recruiters must publish only real jobs, treat candidates fairly, and use candidate data only to assess applications and run their hiring.",
    "We may suspend an account or remove a job that breaks these rules." ] },
  { h: "Jobs from other websites", p: [
    "The External jobs section lists postings we found on other websites. We do not control them, they are not scored by our analysis, and you apply on the original site, under that site's own terms. We cannot guarantee that a posting is still open or accurate." ] },
  { h: "The AI interview", p: [
    "A recruiter may invite you to a short written interview. It is optional, answers are assessed by an automated rubric and a small statistical model, and a recruiter reviews the result. Reusing your answers to improve the tool happens only with a separate consent you can decline." ] },
  { h: "Your data", p: [
    "How we process personal data, and how to access, correct, export or delete it, is described in the privacy notice. You can delete your account at any time from your candidate space." ] },
  { h: "Availability and liability", p: [
    "The service is provided as is, without a guarantee of availability or of any hiring outcome. Nothing here limits rights you have under the law." ] },
  { h: "Changes", p: [ "We may update these terms; the version date below changes when we do. Version 2026-12." ] },
];

export default function Terms() {
  return <Doc title="Terms of use" intro="These terms explain the rules for using TalentMatch in plain language." sections={SECTIONS} />;
}
