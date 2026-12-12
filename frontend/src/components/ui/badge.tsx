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
    verified: "bg-[#4CAF50] text-[#000000] border-[#000000]",
    unverified: "bg-[#FF9800] text-[#000000] border-[#000000]",
    rejected: "bg-[#FF5252] text-[#000000] border-[#000000]",
    neutral: "bg-[#FFEB3B] text-[#000000] border-[#000000]",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-none border-[3px] px-2.5 py-0.5 text-xs font-bold shadow-[2px_2px_0_#000000]",
        styles[variant],
        className
      )}
    >
      {children}
    </span>
  );
}
