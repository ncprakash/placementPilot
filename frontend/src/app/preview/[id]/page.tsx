"use client";
import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { apiFetch } from "@/lib/supabase";
import NavBar from "@/components/NavBar";
import StatusBadge from "@/components/StatusBadge";
import { CheckCircle, XCircle, FileText, Globe, Building2, Loader2 } from "lucide-react";
import toast from "react-hot-toast";

interface ApplicationDetail {
  id: string;
  status: string;
  cv_filename?: string;
  submission_notes?: string;
  cv_download_url?: string;
  form_fields: any[];
  form_type: string;
  form_screenshot_url?: string;
  confirmation_screenshot_url?: string;
  jobs: {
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
  };
}

export default function PreviewPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [data, setData] = useState<ApplicationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [approving, setApproving] = useState(false);
  const [jobStatus, setJobStatus] = useState("");

  useEffect(() => {
    loadApplication();
  }, [id]);

  // While the form window is open, watch for the result
  useEffect(() => {
    if (data?.status !== "approved") return;
    const timer = setInterval(loadApplication, 4000);
    return () => clearInterval(timer);
  }, [data?.status]);

  async function loadApplication() {
    try {
      // Try to get application, or just the job
      try {
        const app = await apiFetch(`/applications/by-job/${id}`);
        setData(app);
        setJobStatus(app.jobs?.status || "");
      } catch {
        // Application not ready yet, fetch job
        const job = await apiFetch(`/jobs/${id}`);
        setJobStatus(job.status);
      }
    } catch (e: any) {
      toast.error(e.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleApprove() {
    if (!data) return;
    setApproving(true);
    try {
      const result = await apiFetch(`/applications/${data.id}/approve`, { method: "POST" });
      toast.success("Opening Chrome with your form…");
      await loadApplication();
    } catch (e: any) {
      toast.error(e.message);
    } finally {
      setApproving(false);
    }
  }

  async function handleMarkApplied() {
    if (!data) return;
    try {
      await apiFetch(`/applications/${data.id}/mark-applied`, { method: "POST" });
      toast.success("Marked as applied");
      await loadApplication();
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

  if (loading) {
    return (
      <>
        <NavBar />
        <div className="flex items-center justify-center h-64 text-gray-500">
          <Loader2 className="animate-spin mr-2" /> Loading…
        </div>
      </>
    );
  }

  // Job is still processing
  if (!data || ["new", "parsing", "researching", "cv_ready", "form_analyzed"].includes(jobStatus)) {
    return (
      <>
        <NavBar />
        <main className="max-w-2xl mx-auto px-4 py-16 text-center">
          <Loader2 size={40} className="animate-spin mx-auto text-brand-500 mb-4" />
          <h2 className="text-xl font-semibold mb-2">Preparing your application…</h2>
          <p className="text-gray-400">The AI is researching this company and preparing your form answers.</p>
          <p className="text-gray-500 text-sm mt-1">Current status: <StatusBadge status={jobStatus} /></p>
          <button onClick={loadApplication} className="btn-secondary mt-6">Refresh</button>
        </main>
      </>
    );
  }

  const job = data.jobs;
  const research = job?.research_summary;
  const isApplied = ["applied", "submitted"].includes(data.status);
  const isOpen = ["pending_review", "approved", "failed"].includes(data.status);

  return (
    <>
      <NavBar />
      <main className="max-w-6xl mx-auto px-4 py-8">
        {/* Header */}
        <div className="flex items-start justify-between mb-6">
          <div>
            <div className="flex items-center gap-3 mb-1">
              <h1 className="text-2xl font-bold">{job?.company_name}</h1>
              <StatusBadge status={data.status} />
            </div>
            <p className="text-gray-400">{job?.role} {job?.ctc ? `· ${job.ctc}` : ""}</p>
            {job?.deadline && <p className="text-sm text-amber-400 mt-1">Deadline: {job.deadline}</p>}
          </div>

          {isOpen && (
            <div className="flex gap-3">
              <button onClick={handleSkip} className="btn-secondary flex items-center gap-2">
                <XCircle size={15} /> Skip
              </button>
              <button onClick={handleMarkApplied} className="btn-secondary">Mark as applied</button>
              {job?.apply_url && (
                <button onClick={handleApprove} disabled={approving} className="btn-primary flex items-center gap-2">
                  {approving ? <Loader2 size={15} className="animate-spin" /> : <CheckCircle size={15} />}
                  Open & fill form
                </button>
              )}
            </div>
          )}

          {isApplied && (
            <div className="flex items-center gap-2 text-green-400 font-medium">
              <CheckCircle size={18} /> Applied
            </div>
          )}
        </div>

        {data.status === "approved" && (
          <div className="card mb-5 text-sm text-amber-300">
            A Chrome window is opening. Sign in there if asked, check the answers, then click Submit yourself.
          </div>
        )}
        {isOpen && data.submission_notes && (
          <div className="card mb-5 text-sm text-amber-300">{data.submission_notes}</div>
        )}
        {isOpen && !job?.apply_url && (
          <div className="card mb-5 text-sm text-gray-300">
            No application link was found in the email. Apply from the email, then click Mark as applied.
          </div>
        )}

        <div className="grid grid-cols-2 gap-5">
          {/* Left: Job details + Research */}
          <div className="space-y-5">
            <div className="card">
              <h3 className="font-semibold text-white mb-3 flex items-center gap-2">
                <Building2 size={16} /> Job Details
              </h3>
              <div className="space-y-2 text-sm">
                {job?.eligibility && (
                  <div><span className="text-gray-500">Eligibility:</span> <span className="text-gray-200">{job.eligibility}</span></div>
                )}
                {job?.required_skills?.length > 0 && (
                  <div>
                    <span className="text-gray-500">Required skills:</span>
                    <div className="flex flex-wrap gap-1 mt-1">
                      {job.required_skills.map((s: string) => (
                        <span key={s} className="bg-gray-800 text-gray-300 text-xs px-2 py-0.5 rounded">{s}</span>
                      ))}
                    </div>
                  </div>
                )}
                {job?.apply_url && (
                  <div>
                    <span className="text-gray-500">Application link:</span>{" "}
                    <a href={job.apply_url} target="_blank" className="text-brand-500 hover:underline truncate">
                      {job.apply_url}
                    </a>
                  </div>
                )}
              </div>
            </div>

            {research && (
              <div className="card">
                <h3 className="font-semibold text-white mb-3">Company Research</h3>
                <div className="space-y-3 text-sm">
                  {research.about && (
                    <div><p className="text-gray-500 font-medium mb-0.5">About</p><p className="text-gray-300">{research.about}</p></div>
                  )}
                  {research.culture && (
                    <div><p className="text-gray-500 font-medium mb-0.5">Culture</p><p className="text-gray-300">{research.culture}</p></div>
                  )}
                  {research.tech_focus && (
                    <div><p className="text-gray-500 font-medium mb-0.5">Tech Focus</p><p className="text-gray-300">{research.tech_focus}</p></div>
                  )}
                  {research.interview_tips && (
                    <div><p className="text-gray-500 font-medium mb-0.5">Interview Tips</p><p className="text-gray-300">{research.interview_tips}</p></div>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Right: CV + Form Preview */}
          <div className="space-y-5">
            <div className="card">
              <h3 className="font-semibold text-white mb-3 flex items-center gap-2">
                <FileText size={16} /> Your CV
              </h3>
              {data.cv_download_url ? (
                <a href={data.cv_download_url} target="_blank" className="text-sm text-brand-500 hover:underline">
                  {data.cv_filename}
                </a>
              ) : (
                <p className="text-sm text-amber-400">No CV uploaded. Add one on the Profile page.</p>
              )}
            </div>

            {data.form_fields?.length > 0 && (
              <div className="card">
                <h3 className="font-semibold text-white mb-3">Answers that will be filled</h3>
                <div className="space-y-2 text-sm">
                  {data.form_fields.map((f: any, i: number) => (
                    <div key={i}>
                      <p className="text-gray-500">{f.label}{f.required ? " *" : ""}</p>
                      <p className="text-gray-200">{f.type === "file" ? "(file upload)" : String(f.value || "(blank)")}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {data.form_screenshot_url && (
              <div className="card">
                <h3 className="font-semibold text-white mb-3 flex items-center gap-2">
                  <Globe size={16} /> Application Form Preview
                </h3>
                <img
                  src={data.form_screenshot_url}
                  alt="Form screenshot"
                  className="rounded-lg border border-gray-700 w-full"
                />
              </div>
            )}

            {data.confirmation_screenshot_url && (
              <div className="card border-green-800">
                <h3 className="font-semibold text-green-400 mb-3">Submission Confirmation</h3>
                <img
                  src={data.confirmation_screenshot_url}
                  alt="Confirmation"
                  className="rounded-lg border border-gray-700 w-full"
                />
              </div>
            )}
          </div>
        </div>
      </main>
    </>
  );
}
