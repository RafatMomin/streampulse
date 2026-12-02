import { AlertCircle, Inbox } from "lucide-react";

export function SkeletonGrid({ count = 4 }: { count?: number }) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      {Array.from({ length: count }).map((_, i) => (
        <div
          key={i}
          className="h-24 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-100 dark:bg-slate-900 animate-pulse"
        />
      ))}
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 flex items-center gap-3 text-sm text-amber-700 dark:text-amber-300">
      <AlertCircle className="h-5 w-5 shrink-0" />
      <span>{message}</span>
    </div>
  );
}

export function EmptyState({ title, subtitle }: { title: string; subtitle: string }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-10 text-center flex flex-col items-center gap-2">
      <Inbox className="h-8 w-8 text-slate-400" />
      <div className="font-medium text-sm">{title}</div>
      <div className="text-xs text-slate-500 dark:text-slate-400 max-w-md">{subtitle}</div>
    </div>
  );
}
