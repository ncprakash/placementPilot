"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch, getAccessToken } from "@/lib/supabase";
import NavBar from "@/components/NavBar";
import toast from "react-hot-toast";
import { Mail, CheckCircle, Save, Plus, Trash2 } from "lucide-react";

export default function SettingsPage() {
  const router = useRouter();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [gmailConnected, setGmailConnected] = useState(false);
  const [gmailConnectUrl, setGmailConnectUrl] = useState("");
  const [senderEmail, setSenderEmail] = useState("");
  const [keywords, setKeywords] = useState<string[]>([]);
  const [kwInput, setKwInput] = useState("");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (params.get("gmail") === "connected") toast.success("Gmail connected successfully!");

    getAccessToken().then(token => {
      if (!token) router.push("/");
    });

    apiFetch("/profile/me").then(data => {
      setGmailConnected(data.gmail_connected || false);
      setSenderEmail(data.placement_sender_email || "");
      setKeywords(data.placement_subject_keywords || ["placement", "recruitment", "drive", "hiring"]);
    }).catch(() => {}).finally(() => setLoading(false));
  }, []);

  async function connectGmail() {
    try {
      if (!(await getAccessToken())) {
        toast.error("Please sign in first");
        router.push("/");
        return;
      }
      const res = await apiFetch("/auth/gmail/connect");
      window.location.href = res.url;
    } catch (e: any) {
      toast.error(e.message);
    }
  }

  async function saveSettings() {
    setSaving(true);
    try {
      await apiFetch("/profile/me", {
        method: "PATCH",
        body: JSON.stringify({
          placement_sender_email: senderEmail,
          placement_subject_keywords: keywords,
        }),
      });
      toast.success("Settings saved");
    } catch (e: any) {
      toast.error(e.message);
    } finally {
      setSaving(false);
    }
  }

  function addKeyword() {
    if (kwInput.trim() && !keywords.includes(kwInput.trim())) {
      setKeywords(k => [...k, kwInput.trim()]);
      setKwInput("");
    }
  }

  if (loading) return <><NavBar /><div className="text-center py-20 text-gray-500">Loading…</div></>;

  return (
    <>
      <NavBar />
      <main className="max-w-2xl mx-auto px-4 py-8 space-y-6">
        <h1 className="text-2xl font-bold">Settings</h1>

        {/* Gmail Connection */}
        <div className="card space-y-4">
          <h2 className="font-semibold text-white flex items-center gap-2">
            <Mail size={16} /> Gmail Connection
          </h2>
          {gmailConnected ? (
            <div className="flex items-center gap-2 text-green-400">
              <CheckCircle size={18} /> Gmail is connected. The agent will scan your inbox every 5 minutes.
            </div>
          ) : (
            <div className="space-y-2">
              <p className="text-gray-400 text-sm">Connect your Gmail so the agent can detect placement emails automatically.</p>
              <button onClick={connectGmail} className="btn-primary flex items-center gap-2">
                <Mail size={15} /> Connect Gmail
              </button>
            </div>
          )}
        </div>

        {/* Email Filter */}
        <div className="card space-y-4">
          <h2 className="font-semibold text-white">Placement Email Filter</h2>
          <div>
            <label className="label">Placement cell sender email (optional)</label>
            <input
              className="input"
              placeholder="placement@college.edu"
              value={senderEmail}
              onChange={e => setSenderEmail(e.target.value)}
            />
            <p className="text-gray-500 text-xs mt-1">If provided, only emails from this address are scanned. Leave blank to scan by keywords.</p>
          </div>
          <div>
            <label className="label">Subject keywords to detect</label>
            <div className="flex gap-2 mb-2">
              <input className="input" placeholder="e.g. campus hiring" value={kwInput}
                onChange={e => setKwInput(e.target.value)}
                onKeyDown={e => e.key === "Enter" && addKeyword()} />
              <button onClick={addKeyword} className="btn-secondary px-3"><Plus size={16} /></button>
            </div>
            <div className="flex flex-wrap gap-2">
              {keywords.map((kw, i) => (
                <span key={i} className="flex items-center gap-1 bg-gray-800 text-gray-300 text-sm px-2 py-1 rounded">
                  {kw}
                  <button onClick={() => setKeywords(k => k.filter((_, j) => j !== i))}
                    className="text-gray-500 hover:text-red-400 ml-1"><Trash2 size={12} /></button>
                </span>
              ))}
            </div>
          </div>
          <button onClick={saveSettings} disabled={saving} className="btn-primary flex items-center gap-2 w-fit">
            <Save size={15} /> {saving ? "Saving…" : "Save Settings"}
          </button>
        </div>

        {/* Plan */}
        <div className="card space-y-3">
          <h2 className="font-semibold text-white">Subscription</h2>
          <div className="grid grid-cols-2 gap-4">
            <div className="border border-gray-700 rounded-lg p-4">
              <p className="font-medium text-white mb-1">Free Plan</p>
              <p className="text-gray-400 text-sm">10 applications per month</p>
              <p className="text-green-400 text-xs mt-2">Current plan</p>
            </div>
            <div className="border border-brand-500 rounded-lg p-4 bg-brand-500/5">
              <p className="font-medium text-white mb-1">Pro Plan</p>
              <p className="text-gray-400 text-sm">Unlimited applications</p>
              <button className="btn-primary text-sm mt-2 py-1">Upgrade — ₹499/mo</button>
            </div>
          </div>
        </div>
      </main>
    </>
  );
}
