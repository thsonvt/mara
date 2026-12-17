const ink = "#1c3246", teal = "#43847f", gold = "#df983e", cream = "#fff0d5";

function gear(category: string) {
  switch (category) {
    case "hiking_boots":
    case "trail_shoes":
    case "approach_shoes":
      return <>
        {category === "hiking_boots" && <g>
          <path fill={gold} d="M37 84 29 41l8-2 10 40M42 81V43l35 9 20-26 19 45Z"/>
          <path fill={ink} d="M37 55Q31 36 49 39l25 9 20-15 7 12-24 21Z"/>
          <path fill={teal} d="M37 53l32 9q7 2 12-3l16-15 21 39H33Z"/>
          <path stroke={cream} d="m85 55 17-5M93 64l14-6"/>
        </g>}
        <path fill={teal} d="M32 69q33 18 51 8l25-13 38 28c19 12 52 3 54 37l-68 10-109-6Z"/>
        <path fill={gold} d="m31 78 28 8 18 28 27-34 12 8-22 43-69-4Z"/>
        <path fill={ink} d="m24 100 25 4 16 22H23Zm122 28 17-28c19 3 36 7 37 26Z"/>
        <path stroke={cream} d="m101 81 14-10m-4 17 14-10m-4 17 14-10m-4 17 14-10"/>
        <path strokeDasharray="3 5" strokeWidth="2" fill="none" d="m42 90 12 4 18 29m36-16q16 11 38 4"/>
        <path fill={cream} d="M22 120c54-1 116 17 178 1l2 13c-58 18-120 3-181-1Z"/>
        <path fill={ink} d="M20 132q55 0 99 6t84-6v10l-13 5-4-4-5 6-14 2-4-5-6 6h-15l-4-5-5 5-22-3-14-7-23-1-6 6H52l-4-6-5 6H21Z"/>
      </>;
    case "backpacks":
      return <>
        <path fill="none" strokeWidth="8" d="M95 38V26q15-15 30 0v12"/>
        <rect x="54" y="31" width="112" height="120" rx="24" fill={teal}/>
        <rect x="71" y="80" width="78" height="63" rx="13" fill={gold}/>
        <path fill={cream} d="M52 60q-5-37 30-35h56q35-2 30 35l-58 9Z"/>
        <path strokeWidth="9" d="M81 52v25m58-25v25"/>
        <path d="M82 98h56m-9 1v10"/>
      </>;
    case "trekking_poles":
      return <g transform="rotate(16 110 85)">{[78,126].map(x =>
        <g key={x} transform={`translate(${x} 0)`}>
          <path strokeWidth="6" stroke={teal} d="M0 41v95"/>
          <path fill="none" d="M6 19c35 1 17 55 0 30M0 125v32m-13-13h26"/>
          <rect x="-8" y="12" width="16" height="49" rx="7" fill={gold}/>
          <path d="M-6 98H6M-6 63H6"/>
        </g>)}</g>;
    case "headlamps":
      return <>
        <path fill={teal} fillRule="evenodd" d="M16 83a94 51 0 1 1 188 0 94 51 0 1 1-188 0M27 66a83 26 0 1 0 166 0 83 26 0 1 0-166 0"/>
        <rect fill={ink} x="60" y="76" width="100" height="67" rx="17"/>
        <circle cx="102" cy="109" r="28" fill={gold}/>
        <circle cx="102" cy="109" r="18" fill={cream}/>
        <path stroke={cream} d="M137 100h10m-10 11h10"/>
      </>;
    case "hiking_pants":
    case "trail_shorts": {
      const hem = category === "trail_shorts" ? 112 : 151;
      return <g transform={hem === 112 ? "translate(0 20)" : undefined}>
        <path fill={teal} d={`M61 23h98l17 ${hem-23}h-51l-15-${hem-78}-15 ${hem-78}H44Z`}/>
        <path fill={ink} d="M61 23h98v14H61Z"/>
        <path fill={gold} d="M98 22h24v16H98Z"/>
        <path fill="none" d="M87 37Q83 61 56 62m77-25q4 24 31 25M110 38v22"/>
      </g>;
    }
    case "sleeping_bags":
      return <g transform="rotate(17 110 85)">
        <rect x="67" y="10" width="86" height="150" rx="41" fill={teal}/>
        <ellipse cx="110" cy="47" rx="32" ry="25" fill={ink}/>
        <path fill="none" d="M68 73q42 15 84 0M68 94q42 15 84 0M68 115q42 15 84 0M73 136q37 13 74 0"/>
        <path fill="none" stroke={gold} d="M140 54v62l-9 17"/>
      </g>;
    case "socks":
      return <g transform="rotate(13 110 85)">
        <path fill={teal} d="M56 19h66v78l42 9c40 8 25 53-6 48l-83-13q-24-5-19-34Z"/>
        <path fill={gold} d="M56 19h66v21H56Zm99 86q-17 18-10 47l13 2c31 5 46-40 6-48Z"/>
        <path fill={cream} d="M56 100q38 1 34 44l-15-3q-24-5-19-34Z"/>
        <path stroke={cream} d="M61 52h56M61 62h56"/>
      </g>;
    case "gloves_headwear":
      return <>
        <path fill={teal} d="M47 122V87a63 63 0 0 1 126 0v35Z"/>
        <path fill="none" d="M83 110V76q0-35 27-52 27 17 27 52v34M110 24v86"/>
        <rect x="37" y="100" width="146" height="42" rx="11" fill={gold}/>
        <path fill={cream} d="m92 131 14-20 8 11 5-6 10 15Z"/>
      </>;
    case "sandals":
      return <>
        <path fill={gold} d="M23 112Q84 91 133 111l53-6q30 3 11 20c-33 17-116-1-174 3Z"/>
        <path fill={teal} d="M41 106 26 63l17-6 11 29 35-38 20 6-31 50H61l16-28-23 31ZM128 110l16-46 22 3-14 43Z"/>
        <path fill={cream} d="m88 66 56 10-5 14-58-9Z"/>
      </>;
    default:
      return <>
        <path fill={teal} d="m83 27 27 10 27-10 34 16 30 83-28 11-21-54v65H68V83l-21 54-28-11 30-83Z"/>
        <path fill={cream} d="M83 27q27 41 54 0l-11-5H94Z"/>
        {category === "down_jackets" && <path fill="none" d="M68 73h84M68 94h84M68 115h84M68 136h84"/>}
        {category !== "base_layers" && <path stroke={gold} d="M110 48v99m-19-42-13 17m51-17 13 17"/>}
      </>;
  }
}

export function GearIllustration({ category }: { category: string }) {
  return <svg viewBox="0 0 220 170" role="img" aria-label={`Category illustration: ${category.replaceAll("_", " ")}`}
    style={{ width: "80%", height: "80%" }} preserveAspectRatio="xMidYMid meet"
    stroke={ink} strokeWidth="3.5" strokeLinejoin="round" strokeLinecap="round">
    <ellipse cx="110" cy="154" rx="82" ry="6" fill={ink} opacity=".08" stroke="none"/>
    {gear(category)}
  </svg>;
}
