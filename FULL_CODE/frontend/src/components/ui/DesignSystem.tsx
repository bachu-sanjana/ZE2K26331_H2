import React from "react";

export type BadgeTone = "brand" | "success" | "warning" | "danger" | "neutral";

const TONE_CLASSES: Record<BadgeTone, string> = {
  brand: "bg-[#EEF6F0] text-[#167D48] border-[#C5DEC9]",
  success: "bg-[#E9F6EE] text-[#116439] border-[#B6DFC5]",
  warning: "bg-[#FEF7E8] text-[#92580A] border-[#F3D89D]",
  danger: "bg-[#FEF1F0] text-[#B42318] border-[#F5C2BE]",
  neutral: "bg-[#F1F5F2] text-[#4E5D55] border-[#DCE8DF]",
};

export const StatusBadge: React.FC<{
  tone?: BadgeTone;
  children: React.ReactNode;
  className?: string;
  "data-testid"?: string;
}> = ({ tone = "neutral", children, className = "", "data-testid": testId }) => (
  <span
    data-testid={testId}
    className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs font-semibold leading-tight ${TONE_CLASSES[tone]} ${className}`}
  >
    {children}
  </span>
);

export const Card: React.FC<{
  children: React.ReactNode;
  className?: string;
  padding?: "sm" | "md" | "lg";
}> = ({ children, className = "", padding = "md" }) => {
  const padCls =
    padding === "sm" ? "p-4" : padding === "lg" ? "p-6 sm:p-7" : "p-5 sm:p-6";
  return (
    <div
      className={`bg-white/95 backdrop-blur-[2px] border border-[#CFE5DF] rounded-2xl shadow-[0_2px_10px_rgba(22,131,75,0.06)] ${padCls} ${className}`}
    >
      {children}
    </div>
  );
};

export type ButtonVariant = "primary" | "secondary" | "outline" | "warning" | "danger";

const BTN_VARIANTS: Record<ButtonVariant, string> = {
  primary:
    "bg-[#16834B] hover:bg-[#167D48] text-white border border-transparent shadow-xs disabled:bg-[#D5E2D9] disabled:text-[#718078]",
  secondary:
    "bg-[#EEF6F0] hover:bg-[#E2EFE6] text-[#167D48] border border-[#C5DEC9] disabled:opacity-50",
  outline:
    "bg-white hover:bg-[#F4F8F5] text-[#24352B] border border-[#DCE8DF] disabled:opacity-50",
  warning:
    "bg-[#D97706] hover:bg-[#B45309] text-white border border-transparent disabled:bg-[#E8ECE9] disabled:text-[#718078]",
  danger:
    "bg-white hover:bg-[#FEF1F0] text-[#B42318] border border-[#F5C2BE] disabled:opacity-45",
};

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: "sm" | "md";
}

export const Button: React.FC<ButtonProps> = ({
  variant = "primary",
  size = "md",
  className = "",
  children,
  ...rest
}) => {
  const sizeCls = size === "sm" ? "text-xs px-3 py-1.5 rounded-lg" : "text-sm px-4 py-2.5 rounded-xl";
  return (
    <button
      {...rest}
      className={`inline-flex items-center justify-center gap-2 font-semibold transition-colors cursor-pointer disabled:cursor-not-allowed focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#16834B]/40 ${sizeCls} ${BTN_VARIANTS[variant]} ${className}`}
    >
      {children}
    </button>
  );
};

export const SectionHeading: React.FC<{
  icon?: React.ReactNode;
  title: string;
  subtitle?: string;
  right?: React.ReactNode;
}> = ({ icon, title, subtitle, right }) => (
  <div className="flex flex-wrap items-start justify-between gap-3">
    <div className="flex items-start gap-2.5 min-w-0">
      {icon && (
        <div className="w-9 h-9 rounded-xl bg-[#EEF6F0] text-[#16834B] border border-[#DCE8DF] flex items-center justify-center shrink-0">
          {icon}
        </div>
      )}
      <div className="min-w-0">
        <h2 className="text-base sm:text-lg font-bold text-[#24352B] leading-snug">{title}</h2>
        {subtitle && <p className="text-xs sm:text-sm text-[#718078] mt-0.5 leading-relaxed">{subtitle}</p>}
      </div>
    </div>
    {right && <div className="shrink-0">{right}</div>}
  </div>
);
