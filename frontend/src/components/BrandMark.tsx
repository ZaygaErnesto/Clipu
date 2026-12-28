interface BrandMarkProps {
  className?: string;
}

export default function BrandMark({ className = "h-7 w-7" }: BrandMarkProps) {
  return (
    <svg viewBox="0 0 28 28" className={className} aria-hidden="true">
      <rect x="0.5" y="0.5" width="27" height="27" rx="7" fill="#FF0055" />
      <rect x="0.5" y="0.5" width="27" height="27" rx="7" fill="url(#g)" opacity="0.25" />
      <defs>
        <linearGradient id="g" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffffff" stopOpacity="0.9" />
          <stop offset="1" stopColor="#ffffff" stopOpacity="0" />
        </linearGradient>
      </defs>
      <rect x="7.2" y="8.4" width="1.8" height="11.2" rx="0.9" fill="#fff" opacity="0.7" />
      <rect x="19" y="8.4" width="1.8" height="11.2" rx="0.9" fill="#fff" opacity="0.7" />
      <path d="M11.8 9.9v8.2l6.2-4.1z" fill="#fff" />
    </svg>
  );
}
