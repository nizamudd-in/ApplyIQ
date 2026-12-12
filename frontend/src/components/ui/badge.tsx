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
    verified: "bg-[#E7F2E8] text-[#1F5127] border-[#C6DFC9]",
    unverified: "bg-[#FDF0DC] text-[#7A4800] border-[#EED0A2]",
    rejected: "bg-[#FCE8E7] text-[#9E2A27] border-[#E7B5B3]",
    neutral: "bg-[#F3ECE4] text-[#2C1E16] border-[#E6DDD3]",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold",
        styles[variant],
        className
      )}
    >
      {children}
    </span>
  );
}
