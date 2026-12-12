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
        "bg-[#2C1E16] text-[#FBF9F6] hover:bg-[#3E2B20] hover:-translate-y-0.5 shadow-[0_8px_20px_rgba(44,30,22,0.12)] disabled:opacity-50",
      secondary:
        "bg-transparent text-[#2C1E16] border-[1.5px] border-[#2C1E16] hover:bg-[#F3ECE4] disabled:opacity-50",
      ghost: "text-[#5C4D44] hover:bg-[#F3ECE4] hover:text-[#2C1E16] disabled:opacity-50",
      danger:
        "bg-[#FCE8E7] text-[#9E2A27] border-[1.5px] border-[#E7B5B3] hover:bg-[#F8D5D3] disabled:opacity-50",
    };

    const sizes = {
      sm: "min-h-11 md:min-h-9 px-4 py-1.5 text-xs rounded-full",
      md: "min-h-11 md:min-h-11 px-6 py-2.5 text-[15px] rounded-full",
      lg: "min-h-12 px-7 py-3 text-[15px] rounded-full",
    };

    return (
      <button
        ref={ref}
        className={cn(
          "inline-flex items-center justify-center gap-2 font-semibold transition-[transform,background-color,border-color,color,box-shadow] duration-200 ease-out active:translate-y-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2C1E16] focus-visible:ring-offset-2 focus-visible:ring-offset-[#FBF9F6] cursor-pointer disabled:cursor-not-allowed disabled:transform-none",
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
