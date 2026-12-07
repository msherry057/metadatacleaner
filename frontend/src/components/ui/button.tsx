import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cn } from "@/lib/utils";

export type ButtonVariant =
  | "default"
  | "accent"
  | "secondary"
  | "ghost"
  | "danger";

export type ButtonSize = "default" | "sm" | "lg" | "icon";

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  default:
    "border border-[var(--mrl-solid-bg)] bg-[var(--mrl-solid-bg)] text-[var(--mrl-solid-text)] shadow-[0_1px_2px_rgba(7,16,19,0.14)] hover:-translate-y-px hover:border-[var(--mrl-solid-bg-hover)] hover:bg-[var(--mrl-solid-bg-hover)] hover:shadow-[0_4px_10px_rgba(7,16,19,0.18)] active:translate-y-0 active:scale-[0.985] active:shadow-[0_1px_2px_rgba(7,16,19,0.12)]",
  accent:
    "border border-[var(--mrl-accent-fill)] bg-[var(--mrl-accent-fill)] text-[var(--mrl-accent-ink)] shadow-[0_1px_3px_rgba(38,96,164,0.24)] hover:-translate-y-px hover:border-[var(--mrl-accent-fill-hover)] hover:bg-[var(--mrl-accent-fill-hover)] hover:shadow-[0_4px_12px_rgba(38,96,164,0.32)] active:translate-y-0 active:scale-[0.985] active:shadow-[0_1px_2px_rgba(38,96,164,0.22)]",
  secondary:
    "border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] text-[var(--mrl-ink)] shadow-[0_1px_2px_rgba(7,16,19,0.05)] hover:-translate-y-px hover:border-[var(--mrl-ink)] hover:bg-[var(--mrl-btn-secondary-hover-bg)] hover:shadow-[0_3px_8px_rgba(7,16,19,0.1)] active:translate-y-0 active:scale-[0.985] active:bg-[var(--mrl-btn-secondary-active-bg)] active:shadow-none",
  ghost:
    "border border-transparent bg-transparent text-[var(--mrl-ink-secondary)] hover:bg-[var(--mrl-surface-subtle)] hover:text-[var(--mrl-ink)] active:scale-[0.985]",
  danger:
    "border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] text-[var(--mrl-ink)] shadow-[0_1px_2px_rgba(7,16,19,0.05)] hover:-translate-y-px hover:border-[var(--mrl-solid-bg)] hover:bg-[var(--mrl-solid-bg)] hover:text-[var(--mrl-solid-text)] hover:shadow-[0_3px_8px_rgba(7,16,19,0.16)] active:translate-y-0 active:scale-[0.985]",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  default: "min-h-10 px-5 py-2 text-sm",
  sm: "min-h-8 px-3.5 py-1.5 text-xs",
  lg: "min-h-11 px-6 py-2.5 text-sm",
  icon: "h-9 w-9 p-0",
};

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  asChild?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      className,
      variant = "default",
      size = "default",
      asChild = false,
      type = "button",
      ...props
    },
    ref
  ) => {
    const Comp = asChild ? Slot : "button";
    return (
      <Comp
        ref={ref}
        type={asChild ? undefined : type}
        className={cn(
          "inline-flex items-center justify-center gap-2 rounded-[6px] font-medium tracking-[-0.005em] transition-[background-color,border-color,color,box-shadow,transform] duration-[180ms] ease-[cubic-bezier(0.22,1,0.36,1)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] disabled:pointer-events-none disabled:opacity-48 motion-reduce:hover:translate-y-0 motion-reduce:active:scale-100",
          VARIANT_CLASSES[variant],
          SIZE_CLASSES[size],
          className
        )}
        {...props}
      />
    );
  }
);
Button.displayName = "Button";
