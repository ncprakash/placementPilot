"use client";
import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { apiFetch } from "@/lib/supabase";
import NavBar from "@/components/NavBar";
import StatusBadge from "@/components/StatusBadge";
import ApplyLink from "@/components/ApplyLink";
import { CheckCircle, XCircle, FileText, Building2, Loader2 } from "lucide-react";
import toast from "react-hot-toast";

interface Job {
  id: string;
  company_name: string;
  role: string;
  ctc: string;
  eligibility: string;
  required_skills: string[];
  deadline: string;
  apply_url: string;
  status: string;
  research_summary: any;
  email_subject: string;
  email_body: string;
}

const PROCESSING = ["new", "parsing", "researching", "cv_ready", "form_analyzed"];

export default function PreviewPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [job, setJob] = useState<Job | null>(null);
  const [resume, setResume] = useState<{ filename: string | null; url: string | null } | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadJob();
    apiFetch("/profile/resume").then(setResume).catch(() => {});
  }, [id]);

  // Refresh until research is done
  useEffect(() => {
    if (!job || !PROCESSING.includes(job.status)) return;
    const timer = setInterval(loadJob, 4000);
    return () => clearInterval(timer);
  }, [job?.status]);

  async function loadJob() {
    try {
      setJob(await apiFetch(`/jobs/${id}`));
    } catch (e: any) {
      toast.error(e.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleMarkApplied() {
    try {
      await apiFetch(`/jobs/${id}/mark-applied`, { method: "POST" });
      toast.success("Marked as applied");
      await loadJob();
    } catch (e: any) {
      toast.error(e.message);
    }
  }

  async function handleSkip() {
    try {
      await apiFetch(`/jobs/${id}/skip`, { method: "POST" });
      toast("Skipped this opportunity");
      router.push("/dashboard");
    } catch (e: any) {
      toast.error(e.message);
    }
  }

  if (loading || !job) {
    return (
      <>
        <NavBar />
        <div className="flex items-center justify-center h-64 text-gray-500">
          {loading ? <><Loader2 className="animate-spin mr-2" /> Loading…</> : "Job not found"}
        </div>
      </>
    );
  }

  const research = job.research_summary;
  const isOpen = !["applied", "skipped"].includes(job.status);

  return (
    <>
      <NavBar />
      <main className="max-w-6xl mx-auto px-4 py-8">
        {/* Header */}
        <div className="flex items-start justify-between gap-4 mb-6">
          <div>
            <div className="flex items-center gap-3 mb-1">
              <h1 className="text-2xl font-bold">{job.company_name}</h1>
              <StatusBadge status={job.status} />
            </div>
            <p className="text-gray-400">{job.role} {job.ctc ? `· ${job.ctc}` : ""}</p>
            {job.deadline && <p className="text-sm text-amber-400 mt-1">Deadline: {job.deadline}</p>}
          </div>

          <div className="flex items-center gap-3">
            <ApplyLink url={job.apply_url} />
            {isOpen ? (
              <>
                <button onClick={handleMarkApplied} className="btn-secondary flex items-center gap-2">
                  <CheckCircle size={15} /> Mark as applied
                </button>
                <button onClick={handleSkip} className="btn-secondary flex items-center gap-2">
                  <XCircle size={15} /> Skip
                </button>
              </>
            ) : job.status === "applied" && (
              <div className="flex items-center gap-2 text-green-400 font-medium">
                <CheckCircle size={18} /> Applied
              </div>
            )}
          </div>
        </div>

        <div className="grid grid-cols-2 gap-5">
          {/* Left: job details + the email */}
          <div className="space-y-5">
            <div className="card">
              <h3 className="font-semibold text-white mb-3 flex items-center gap-2">
                <Building2 size={16} /> Job Details
              </h3>
              <div className="space-y-2 text-sm">
                {job.eligibility && (
                  <div><span className="text-gray-500">Eligibility:</span> <span className="text-gray-200">{job.eligibility}</span></div>
                )}
                {job.required_skills?.length > 0 && (
                  <div>
                    <span className="text-gray-500">Required skills:</span>
                    <div className="flex flex-wrap gap-1 mt-1">
                      {job.required_skills.map((s: string) => (
                        <span key={s} className="bg-gray-800 text-gray-300 text-xs px-2 py-0.5 rounded">{s}</span>
                      ))}
                    </div>
                  </div>
                )}
                {job.apply_url && (
                  <div className="break-all"><span className="text-gray-500">Apply at:</span> <span className="text-gray-200">{job.apply_url}</span></div>
                )}
              </div>
            </div>

            <div className="card">
              <h3 className="font-semibold text-white mb-2">Original email</h3>
              <p className="text-sm text-gray-400 mb-2">{job.email_subject}</p>
              <p className="text-xs text-gray-400 whitespace-pre-wrap break-words max-h-80 overflow-y-auto">{job.email_body}</p>
            </div>
          </div>

          {/* Right: CV + research */}
          <div className="space-y-5">
            <div className="card">
              <h3 className="font-semibold text-white mb-3 flex items-center gap-2">
                <FileText size={16} /> Your CV
              </h3>
              {resume?.url ? (
                <a href={resume.url} target="_blank" className="text-sm text-brand-500 hover:underline">{resume.filename}</a>
              ) : (
                <p className="text-sm text-amber-400">No CV uploaded. Add one on the Profile page.</p>
              )}
            </div>

            <div className="card">
              <h3 className="font-semibold text-white mb-3">Company Research</h3>
              {research ? (
                <div className="space-y-3 text-sm">
                  {[["About", research.about], ["Culture", research.culture], ["Tech Focus", research.tech_focus], ["Interview Tips", research.interview_tips]]
                    .filter(([, text]) => text)
                    .map(([title, text]) => (
                      <div key={title}>
                        <p className="text-gray-500 font-medium mb-0.5">{title}</p>
                        <p className="text-gray-300">{String(text)}</p>
                      </div>
                    ))}
                </div>
              ) : PROCESSING.includes(job.status) ? (
                <p className="text-sm text-gray-400 flex items-center gap-2"><Loader2 size={14} className="animate-spin" /> Researching… you can apply now.</p>
              ) : (
                <p className="text-sm text-gray-500">No research available.</p>
              )}
            </div>
          </div>
        </div>
      </main>
    </>
  );
}
