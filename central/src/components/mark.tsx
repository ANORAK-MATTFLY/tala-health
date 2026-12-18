/** The mark of TALA Health (branding/mark.svg). */
export const Mark = ({ size = 28 }: { size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" className="mark">
    <rect width="64" height="64" rx="15" fill="#1B5FCF" />
    <path d="M20 10 A22 22 0 0 1 20 54 Z" fill="#FFFFFF" />
    <circle cx="29" cy="37" r="8.5" fill="none" stroke="#1B5FCF" strokeWidth="2.5" />
    <circle cx="29" cy="37" r="4" fill="#F5A524" />
  </svg>
);
