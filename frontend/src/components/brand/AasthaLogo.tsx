interface AasthaLogoProps {
  variant?: "light" | "dark";
  showTagline?: boolean;
}

export default function AasthaLogo({
  variant = "light",
  showTagline = true,
}: AasthaLogoProps) {
  const isLight = variant === "light";

  return (
    <div className="inline-flex items-center gap-3 select-none">
      <svg
        width="40"
        height="40"
        viewBox="0 0 44 44"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="shrink-0"
        aria-hidden="true"
      >
        <defs>
          <linearGradient
            id="aasthaNavyBase"
            x1="2"
            y1="2"
            x2="42"
            y2="42"
            gradientUnits="userSpaceOnUse"
          >
            <stop stopColor="#1B2845" />
            <stop offset="1" stopColor="#0B1222" />
          </linearGradient>
          <linearGradient
            id="aasthaCoralCheck"
            x1="15"
            y1="18"
            x2="31"
            y2="30"
            gradientUnits="userSpaceOnUse"
          >
            <stop stopColor="#EA6A52" />
            <stop offset="1" stopColor="#D94E34" />
          </linearGradient>
        </defs>

        <rect
          x="2"
          y="2"
          width="40"
          height="40"
          rx="12"
          fill="url(#aasthaNavyBase)"
          stroke={isLight ? "rgba(255,255,255,0.22)" : "rgba(14,23,42,0.16)"}
          strokeWidth="1.2"
        />

        {/* Protective Arch "A" */}
        <path
          d="M12.5 31.5L20.3 12.2C21.0 10.5 23.0 10.5 23.7 12.2L31.5 31.5"
          stroke="#FAF9F7"
          strokeWidth="3.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />

        {/* Warm Care Verification Mark */}
        <path
          d="M17.2 24.4L20.8 27.8L28.5 19.6"
          stroke="url(#aasthaCoralCheck)"
          strokeWidth="3.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>

      <div className="flex flex-col leading-none">
        <div className="flex items-baseline gap-1.5">
          <span
            className={`font-[family-name:var(--font-display)] text-xl font-extrabold tracking-tight ${
              isLight ? "text-white" : "text-[#0E172A]"
            }`}
          >
            Aastha
          </span>
          <span
            className={`text-sm font-semibold ${
              isLight ? "text-[#EA6A52]" : "text-[#D94E34]"
            }`}
          >
            আস্থা
          </span>
        </div>
        {showTagline && (
          <span
            className={`mt-1 text-[10px] font-medium tracking-[0.14em] uppercase ${
              isLight ? "text-slate-300" : "text-slate-500"
            }`}
          >
            Verified Giving
          </span>
        )}
      </div>
    </div>
  );
}