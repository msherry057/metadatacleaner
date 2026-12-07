export function AnimatedMenuIcon({ open }: { open: boolean }) {
  return (
    <span
      aria-hidden="true"
      className="relative flex h-5 w-5 items-center justify-center"
    >
      <span
        className={`absolute h-[1.75px] w-[18px] rounded-full bg-current transition-[transform,opacity] duration-200 ease-[cubic-bezier(0.22,1,0.36,1)] ${
          open ? "translate-y-0 rotate-45" : "-translate-y-[5.5px] rotate-0"
        }`}
      />
      <span
        className={`h-[1.75px] w-[18px] rounded-full bg-current transition-[transform,opacity] duration-150 ease-[cubic-bezier(0.22,1,0.36,1)] ${
          open ? "scale-x-0 opacity-0" : "scale-x-100 opacity-100"
        }`}
      />
      <span
        className={`absolute h-[1.75px] w-[18px] rounded-full bg-current transition-[transform,opacity] duration-200 ease-[cubic-bezier(0.22,1,0.36,1)] ${
          open ? "translate-y-0 -rotate-45" : "translate-y-[5.5px] rotate-0"
        }`}
      />
    </span>
  );
}
