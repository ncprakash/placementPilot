"use client";
import { useEffect, useState } from "react";
import { apiFetch, getAccessToken } from "@/lib/supabase";
import NavBar from "@/components/NavBar";
import toast from "react-hot-toast";
import { Plus, Trash2, Save } from "lucide-react";

interface Project { title: string; description: string; tech: string; link: string; }
interface Internship { company: string; role: string; duration: string; description: string; }

export default function ProfilePage() {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    full_name: "", phone: "", college: "", degree: "", branch: "",
    cgpa: "", graduation_year: "", linkedin_url: "", github_url: "",
    skills: [] as string[],
    projects: [] as Project[],
    internships: [] as Internship[],
    achievements: [] as string[],
  });
  const [skillInput, setSkillInput] = useState("");
  const [achievementInput, setAchievementInput] = useState("");
  const [resume, setResume] = useState<{ filename: string | null; url: string | null }>({ filename: null, url: null });
  const [uploading, setUploading] = useState(false);

  useEffect(() => {
    apiFetch("/profile/resume").then(setResume).catch(() => {});
    apiFetch("/profile/me").then(data => {
      setForm(f => ({ ...f, ...data }));
    }).catch(() => {}).finally(() => setLoading(false));
  }, []);

  const set = (field: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setForm(f => ({ ...f, [field]: e.target.value }));

  async function save() {
    setSaving(true);
    try {
      await apiFetch("/profile/me", { method: "PATCH", body: JSON.stringify(form) });
      toast.success("Profile saved");
    } catch (e: any) {
      toast.error(e.message);
    } finally {
      setSaving(false);
    }
  }

  async function downloadPdf() {
    try {
      // Save first so the PDF matches what is on screen
      await apiFetch("/profile/me", { method: "PATCH", body: JSON.stringify(form) });
      const res = await fetch("/api/profile/cv.pdf", {
        headers: { Authorization: `Bearer ${await getAccessToken()}` },
      });
      if (!res.ok) throw new Error("Could not create the PDF");
      const url = URL.createObjectURL(await res.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = `${form.full_name.trim().replace(/\s+/g, "_") || "My"}_CV.pdf`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err: any) {
      toast.error(err.message);
    }
  }

  async function uploadResume(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const body = new FormData();
    body.append("file", file);
    setUploading(true);
    try {
      setResume(await apiFetch("/profile/resume", { method: "POST", body }));
      toast.success("CV uploaded");
    } catch (err: any) {
      toast.error(err.message);
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  function addSkill() {
    if (skillInput.trim()) {
      setForm(f => ({ ...f, skills: [...f.skills, skillInput.trim()] }));
      setSkillInput("");
    }
  }

  function addAchievement() {
    if (achievementInput.trim()) {
      setForm(f => ({ ...f, achievements: [...f.achievements, achievementInput.trim()] }));
      setAchievementInput("");
    }
  }

  function addProject() {
    setForm(f => ({ ...f, projects: [...f.projects, { title: "", description: "", tech: "", link: "" }] }));
  }

  function updateProject(i: number, field: keyof Project, val: string) {
    setForm(f => {
      const p = [...f.projects];
      p[i] = { ...p[i], [field]: val };
      return { ...f, projects: p };
    });
  }

  function addInternship() {
    setForm(f => ({ ...f, internships: [...f.internships, { company: "", role: "", duration: "", description: "" }] }));
  }

  function updateInternship(i: number, field: keyof Internship, val: string) {
    setForm(f => {
      const ins = [...f.internships];
      ins[i] = { ...ins[i], [field]: val };
      return { ...f, internships: ins };
    });
  }

  if (loading) return <><NavBar /><div className="text-center py-20 text-gray-500">Loading…</div></>;

  return (
    <>
      <NavBar />
      <main className="max-w-3xl mx-auto px-4 py-8">
        <div className="flex items-center justify-between mb-6">
          <h1 className="text-2xl font-bold">Your Profile</h1>
          <button onClick={save} disabled={saving} className="btn-primary flex items-center gap-2">
            <Save size={15} /> {saving ? "Saving…" : "Save Profile"}
          </button>
        </div>

        <div className="space-y-6">
          {/* CV */}
          <div className="card space-y-3">
            <h2 className="font-semibold text-white">Your CV</h2>
            <p className="text-gray-400 text-sm">This file is attached to applications exactly as you upload it. PDF or Word, up to 5 MB.</p>
            {resume.filename ? (
              <p className="text-sm text-green-400">
                Current: <a href={resume.url!} target="_blank" className="underline">{resume.filename}</a>
              </p>
            ) : (
              <p className="text-sm text-amber-400">No CV uploaded yet.</p>
            )}
            <input type="file" accept=".pdf,.doc,.docx" onChange={uploadResume} disabled={uploading}
              className="text-sm text-gray-300" />
            {uploading && <p className="text-sm text-gray-500">Uploading…</p>}
            <div className="border-t border-gray-700 pt-3 space-y-2">
              <p className="text-gray-400 text-sm">No CV yet? Make a PDF from the details on this page.</p>
              <button onClick={downloadPdf} className="btn-secondary text-sm">Download PDF CV</button>
            </div>
          </div>

          {/* Basic Info */}
          <div className="card space-y-4">
            <h2 className="font-semibold text-white">Basic Information</h2>
            <div className="grid grid-cols-2 gap-4">
              {[
                ["full_name", "Full Name", "Priya Sharma"],
                ["phone", "Phone", "+91 98765 43210"],
                ["college", "College", "IIT Bombay"],
                ["degree", "Degree", "B.Tech"],
                ["branch", "Branch", "Computer Science"],
                ["cgpa", "CGPA", "8.5/10"],
                ["graduation_year", "Graduation Year", "2026"],
              ].map(([field, label, ph]) => (
                <div key={field}>
                  <label className="label">{label}</label>
                  <input className="input" placeholder={ph} value={(form as any)[field]} onChange={set(field)} />
                </div>
              ))}
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="label">LinkedIn URL</label>
                <input className="input" placeholder="https://linkedin.com/in/..." value={form.linkedin_url} onChange={set("linkedin_url")} />
              </div>
              <div>
                <label className="label">GitHub URL</label>
                <input className="input" placeholder="https://github.com/..." value={form.github_url} onChange={set("github_url")} />
              </div>
            </div>
          </div>

          {/* Skills */}
          <div className="card space-y-3">
            <h2 className="font-semibold text-white">Skills</h2>
            <div className="flex gap-2">
              <input className="input" placeholder="e.g. Python, React, SQL" value={skillInput}
                onChange={e => setSkillInput(e.target.value)}
                onKeyDown={e => e.key === "Enter" && addSkill()} />
              <button onClick={addSkill} className="btn-secondary px-3"><Plus size={16} /></button>
            </div>
            <div className="flex flex-wrap gap-2">
              {form.skills.map((s, i) => (
                <span key={i} className="flex items-center gap-1 bg-gray-800 text-gray-300 text-sm px-2 py-1 rounded">
                  {s}
                  <button onClick={() => setForm(f => ({ ...f, skills: f.skills.filter((_, j) => j !== i) }))}
                    className="text-gray-500 hover:text-red-400"><Trash2 size={12} /></button>
                </span>
              ))}
            </div>
          </div>

          {/* Projects */}
          <div className="card space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold text-white">Projects</h2>
              <button onClick={addProject} className="btn-secondary text-sm flex items-center gap-1 py-1">
                <Plus size={14} /> Add Project
              </button>
            </div>
            {form.projects.map((p, i) => (
              <div key={i} className="border border-gray-700 rounded-lg p-4 space-y-3">
                <div className="flex justify-between">
                  <span className="text-sm font-medium text-gray-400">Project {i + 1}</span>
                  <button onClick={() => setForm(f => ({ ...f, projects: f.projects.filter((_, j) => j !== i) }))}
                    className="text-gray-500 hover:text-red-400"><Trash2 size={14} /></button>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div><label className="label">Title</label>
                    <input className="input" value={p.title} onChange={e => updateProject(i, "title", e.target.value)} /></div>
                  <div><label className="label">Tech Stack</label>
                    <input className="input" placeholder="React, Python, AWS" value={p.tech} onChange={e => updateProject(i, "tech", e.target.value)} /></div>
                </div>
                <div><label className="label">Description</label>
                  <textarea className="input resize-none" rows={2} value={p.description} onChange={e => updateProject(i, "description", e.target.value)} /></div>
                <div><label className="label">Link (optional)</label>
                  <input className="input" placeholder="https://github.com/..." value={p.link} onChange={e => updateProject(i, "link", e.target.value)} /></div>
              </div>
            ))}
          </div>

          {/* Internships */}
          <div className="card space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold text-white">Internships / Experience</h2>
              <button onClick={addInternship} className="btn-secondary text-sm flex items-center gap-1 py-1">
                <Plus size={14} /> Add
              </button>
            </div>
            {form.internships.map((intern, i) => (
              <div key={i} className="border border-gray-700 rounded-lg p-4 space-y-3">
                <div className="flex justify-between">
                  <span className="text-sm font-medium text-gray-400">Experience {i + 1}</span>
                  <button onClick={() => setForm(f => ({ ...f, internships: f.internships.filter((_, j) => j !== i) }))}
                    className="text-gray-500 hover:text-red-400"><Trash2 size={14} /></button>
                </div>
                <div className="grid grid-cols-3 gap-3">
                  <div><label className="label">Company</label>
                    <input className="input" value={intern.company} onChange={e => updateInternship(i, "company", e.target.value)} /></div>
                  <div><label className="label">Role</label>
                    <input className="input" value={intern.role} onChange={e => updateInternship(i, "role", e.target.value)} /></div>
                  <div><label className="label">Duration</label>
                    <input className="input" placeholder="May–Jul 2024" value={intern.duration} onChange={e => updateInternship(i, "duration", e.target.value)} /></div>
                </div>
                <div><label className="label">Description</label>
                  <textarea className="input resize-none" rows={2} value={intern.description} onChange={e => updateInternship(i, "description", e.target.value)} /></div>
              </div>
            ))}
          </div>

          {/* Achievements */}
          <div className="card space-y-3">
            <h2 className="font-semibold text-white">Achievements & Certifications</h2>
            <div className="flex gap-2">
              <input className="input" placeholder="e.g. Winner, Smart India Hackathon 2024" value={achievementInput}
                onChange={e => setAchievementInput(e.target.value)}
                onKeyDown={e => e.key === "Enter" && addAchievement()} />
              <button onClick={addAchievement} className="btn-secondary px-3"><Plus size={16} /></button>
            </div>
            <ul className="space-y-1">
              {form.achievements.map((a, i) => (
                <li key={i} className="flex items-center justify-between text-sm text-gray-300 bg-gray-800 px-3 py-2 rounded-lg">
                  {a}
                  <button onClick={() => setForm(f => ({ ...f, achievements: f.achievements.filter((_, j) => j !== i) }))}
                    className="text-gray-500 hover:text-red-400 ml-2"><Trash2 size={12} /></button>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </main>
    </>
  );
}
