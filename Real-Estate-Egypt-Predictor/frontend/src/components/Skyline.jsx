/** Original skyline illustration (no stock photo dependency). Drop a photo at public/hero.jpg to layer it under. */
export default function Skyline() {
  return (
    <div className="hero-art" aria-hidden>
      <img src="/hero.jpg" alt="" onError={(e) => (e.currentTarget.style.display = 'none')} />
      <svg viewBox="0 0 520 420" preserveAspectRatio="xMidYMax slice">
        <defs>
          <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#13305A" /><stop offset="1" stopColor="#0B1F3A" />
          </linearGradient>
        </defs>
        <rect width="520" height="420" fill="url(#sky)" />
        <circle cx="400" cy="90" r="38" fill="#C2A15E" opacity=".9" />
        <g fill="#1B3F72">
          <rect x="20" y="230" width="60" height="190" /><rect x="90" y="190" width="50" height="230" />
          <rect x="150" y="250" width="70" height="170" /><rect x="360" y="210" width="64" height="210" />
          <rect x="434" y="260" width="70" height="160" />
        </g>
        <g fill="#0E2A52">
          <rect x="220" y="130" width="70" height="290" /><rect x="296" y="180" width="56" height="240" />
          <rect x="60" y="300" width="90" height="120" /><rect x="380" y="320" width="110" height="100" />
        </g>
        <g fill="#C2A15E" opacity=".85">
          {[150, 175, 200, 225, 250, 275, 300].map((y) => (
            <g key={y}><rect x="232" y={y} width="10" height="8" /><rect x="252" y={y} width="10" height="8" /><rect x="270" y={y} width="10" height="8" /></g>
          ))}
          {[200, 225, 250, 275].map((y) => (
            <g key={y}><rect x="308" y={y} width="9" height="8" /><rect x="328" y={y} width="9" height="8" /></g>
          ))}
        </g>
        <path d="M0 420V392c80-18 160-18 260-6s180 6 260-10v44z" fill="#091830" />
      </svg>
    </div>
  )
}
