import { ExternalLink, Mail } from "lucide-react";

// The email gives a web link, an address to write to, or nothing
export default function ApplyLink({ url }: { url?: string }) {
  if (!url) return <span className="text-xs text-gray-500">No link in email</span>;
  const isWeb = url.startsWith("http");
  const isMail = !isWeb && url.includes("@");
  const href = isMail ? `mailto:${url.replace(/^mailto:/, "")}` : isWeb ? url : `https://${url}`;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="btn-primary text-sm py-1 flex items-center gap-1.5">
      {isMail ? <Mail size={14} /> : <ExternalLink size={14} />}
      {isMail ? "Apply by email" : "Apply"}
    </a>
  );
}
