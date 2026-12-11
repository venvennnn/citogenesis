export function Mark({ className = "h-7 w-7" }: { className?: string }) {
  return (
    <svg
      aria-hidden="true"
      className={className}
      viewBox="0 0 30 30"
      fill="none"
      strokeWidth="2.5"
      strokeLinecap="round"
    >
      <circle cx="15" cy="15" r="11" stroke="currentColor" strokeDasharray="2 4" />
      <path d="M15 4a11 11 0 0 1 11 11" stroke="#34E3A6" />
      <path d="M22 12l4 3 3-4" stroke="#34E3A6" />
    </svg>
  );
}
