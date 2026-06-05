import clsx from "clsx";

const STATUS_MAP: Record<string, { label: string; color: string }> = {
  new:               { label: "New",             color: "bg-gray-700 text-gray-300" },
  parsing:           { label: "Parsing",         color: "bg-yellow-900 text-yellow-300" },
  researching:       { label: "Researching",     color: "bg-blue-900 text-blue-300" },
  cv_ready:          { label: "CV Ready",        color: "bg-indigo-900 text-indigo-300" },
  form_analyzed:     { label: "Form Analyzed",   color: "bg-purple-900 text-purple-300" },
  ready_for_review:  { label: "Ready to Review", color: "bg-amber-900 text-amber-300" },
  applying:          { label: "Applying…",       color: "bg-orange-900 text-orange-300" },
  applied:           { label: "Applied ✓",       color: "bg-green-900 text-green-300" },
  skipped:           { label: "Skipped",         color: "bg-gray-800 text-gray-500" },
  failed:            { label: "Failed",          color: "bg-red-900 text-red-300" },
};

export default function StatusBadge({ status }: { status: string }) {
  const s = STATUS_MAP[status] ?? { label: status, color: "bg-gray-800 text-gray-400" };
  return (
    <span className={clsx("text-xs font-medium px-2 py-0.5 rounded-full", s.color)}>
      {s.label}
    </span>
  );
}
