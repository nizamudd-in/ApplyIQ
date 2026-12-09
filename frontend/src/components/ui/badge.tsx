import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

type BadgeVariant = "verified" | "unverified" | "rejected" | "neutral";

export function Badge({
  variant = "neutral",
  children,
  className,
}: {
  variant?: BadgeVariant;
  children: ReactNode;
  className?: string;
}) {
  const styles: Record<BadgeVariant, string> = {
    verified: "bg-emerald-500/10 text-emerald-400 border-emerald-500/25",
    unverified: "bg-amber-500/10 text-amber-400 border-amber-500/25",
    rejected: "bg-red-500/10 text-red-400 border-red-500/25",
    neutral: "bg-zinc-800/80 text-zinc-300 border-zinc-700",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] font-medium tracking-wide uppercase",
        styles[variant],
        className
      )}
    >
      {children}
    </span>
  );
}
