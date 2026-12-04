export function NexaMascot({ size = 40 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      <rect x="2" y="2" width="60" height="60" rx="20" fill="#eee6ff" />
      <path d="M12 57v-5c0-9 8-15 20-15s20 6 20 15v5" fill="#fff" stroke="#61429d" strokeWidth="2" />
      <path d="m25 40 7 13 7-13" fill="#9ce1d1" stroke="#61429d" strokeWidth="2" strokeLinejoin="round" />
      <path d="M32 13V9" stroke="#61429d" strokeWidth="2.5" strokeLinecap="round" />
      <circle cx="32" cy="8" r="3" fill="#0d8775" />
      <rect x="13" y="14" width="38" height="27" rx="13.5" fill="#64439e" />
      <rect x="17" y="19" width="30" height="18" rx="8" fill="#fffaff" />
      <circle cx="25" cy="27" r="2" fill="#35234e" />
      <circle cx="39" cy="27" r="2" fill="#35234e" />
      <path d="M29 30q3 4 6 0M20 43v4a4 4 0 0 0 8 0v-4" fill="none" stroke="#61429d" strokeWidth="1.8" strokeLinecap="round" />
      <path d="M45 47v6m-3-3h6" stroke="#0a7564" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}
