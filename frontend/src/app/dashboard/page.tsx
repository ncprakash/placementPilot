"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { supabase, apiFetch } from "@/lib/supabase";
import NavBar from "@/components/NavBar";
import StatusBadge from "@/components/StatusBadge";
import { RefreshCw, ChevronRight, Building2 } from "lucide-react";
import toast from "react-hot-toast";

interface Job {
  id: string;
  company_name: string;
  role: string;
  ctc: string;
  deadline: string;
  status: string;
  created_at: string;
}

export default function DashboardPage() {
  const router = useRouter();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);
  const [scanning, setScanning] = useState(false);

  useEffect(() => {
    supabase.auth.getUser().then(({ data }) => {
      if (!data.user) router.push("/");
    });
    loadJobs();
  }, []);

  async function loadJobs() {
    try {
      const data = await apiFetch("/jobs/");
      setJobs(data);
    } catch (e: any) {
      toast.error(e.message);
    } finally {
      setLoading(false);
    }
  }

  async function triggerScan() {
    setScanning(true);
    try {
      await apiFetch("/jobs/scan", { method: "POST" });
      toast.success("Gmail scan queued — new jobs will appear in ~1 minute");
      setTimeout(loadJobs, 5000);
    } catch (e: any) {
      toast.error(e.message);
    } finally {
      setScanning(false);
    }
  }

  const byStatus = (statuses: string[]) => jobs.filter(j => statuses.includes(j.status));

  return (
    <>
      <NavBar />
      <main className="max-w-6xl mx-auto px-4 py-8">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="text-2xl font-bold">Job Pipeline</h1>
            <p className="text-gray-400 text-sm mt-1">{jobs.length} companies detected from placement emails</p>
          </div>
          <button onClick={triggerScan} disabled={scanning} className="btn-primary flex items-center gap-2">
            <RefreshCw size={15} className={scanning ? "animate-spin" : ""} />
            Scan Gmail
          </button>
        </div>

        {loading ? (
          <div className="text-center py-20 text-gray-500">Loading jobs…</div>
        ) : jobs.length === 0 ? (
          <div className="card text-center py-16">
            <Building2 size={40} className="mx-auto text-gray-600 mb-4" />
            <p className="text-gray-400 mb-2">No placement emails detected yet.</p>
            <p className="text-gray-600 text-sm">Make sure Gmail is connected in Settings, then click Scan Gmail.</p>
          </div>
        ) : (
          <div className="space-y-3">
            {jobs.map(job => (
              <Link
                key={job.id}
                href={`/preview/${job.id}`}
                className="card flex items-center justify-between hover:border-gray-600 transition-colors group"
              >
                <div className="flex items-center gap-4">
                  <div className="w-10 h-10 rounded-lg bg-gray-800 flex items-center justify-center text-lg font-bold text-brand-500">
                    {job.company_name[0]?.toUpperCase()}
                  </div>
                  <div>
                    <p className="font-semibold text-white">{job.company_name}</p>
                    <p className="text-sm text-gray-400">{job.role || "Role TBD"} {job.ctc ? `· ${job.ctc}` : ""}</p>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  {job.deadline && (
                    <span className="text-xs text-gray-500">Deadline: {job.deadline}</span>
                  )}
                  <StatusBadge status={job.status} />
                  <ChevronRight size={16} className="text-gray-600 group-hover:text-gray-300 transition-colors" />
                </div>
              </Link>
            ))}
          </div>
        )}
      </main>
    </>
  );
}
