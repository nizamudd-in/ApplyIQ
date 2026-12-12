import { forwardRef, type InputHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => {
    return (
      <input
        ref={ref}
        className={cn(
          "w-full min-h-11 rounded-none border-4 border-[#000000] bg-[#FFFFFF] px-3 py-2 text-sm font-bold font-mono text-[#000000] placeholder:text-[#525252] focus-visible:outline-4 focus-visible:outline-[#000000] focus-visible:outline-offset-4 disabled:opacity-50",
          className
        )}
        {...props}
      />
    );
  }
);

Input.displayName = "Input";
