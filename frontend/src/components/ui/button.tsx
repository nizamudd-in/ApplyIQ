import { forwardRef, type ButtonHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md" | "lg";
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = "primary", size = "md", ...props }, ref) => {
    const variants = {
      primary:
        "bg-[#000000] text-[#FFFFFF] border-4 border-[#000000] shadow-[4px_4px_0_#2196F3] hover:-translate-x-0.5 hover:-translate-y-0.5 hover:shadow-[6px_6px_0_#2196F3] active:translate-x-1 active:translate-y-1 active:shadow-none disabled:opacity-50",
      secondary:
        "bg-[#FFFFFF] text-[#000000] border-4 border-[#000000] shadow-[4px_4px_0_#000000] hover:bg-[#FFEB3B] hover:-translate-x-0.5 hover:-translate-y-0.5 hover:shadow-[6px_6px_0_#000000] active:translate-x-1 active:translate-y-1 active:shadow-none disabled:opacity-50",
      ghost:
        "bg-transparent text-[#000000] border-[3px] border-transparent hover:border-[#000000] hover:bg-[#FFEB3B] disabled:opacity-50",
      danger:
        "bg-[#FF5252] text-[#000000] border-4 border-[#000000] shadow-[4px_4px_0_#000000] hover:-translate-x-0.5 hover:-translate-y-0.5 hover:shadow-[6px_6px_0_#000000] active:translate-x-1 active:translate-y-1 active:shadow-none disabled:opacity-50",
    };

    const sizes = {
      sm: "min-h-11 md:min-h-9 px-3 py-1.5 text-xs rounded-none",
      md: "min-h-11 md:min-h-11 px-5 py-2 text-sm rounded-none",
      lg: "min-h-12 px-6 py-2.5 text-base rounded-none",
    };

    return (
      <button
        ref={ref}
        className={cn(
          "inline-flex items-center justify-center gap-2 font-bold transition-[transform,box-shadow,background-color] duration-100 ease-out focus-visible:outline-4 focus-visible:outline-[#000000] focus-visible:outline-offset-4 cursor-pointer disabled:cursor-not-allowed disabled:transform-none",
          variants[variant],
          sizes[size],
          className
        )}
        {...props}
      />
    );
  }
);

Button.displayName = "Button";
