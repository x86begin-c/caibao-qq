<template>
  <svg viewBox="0 0 640 460" fill="none" aria-hidden="true" class="airship">
    <defs>
      <linearGradient id="wing" x1="0" x2=".66" y2="1">
        <stop stop-color="white" />
        <stop offset="1" stop-color="#bbf6e9" />
      </linearGradient>
      <linearGradient id="fold" x1=".9" y1="0" x2=".5" y2="1">
        <stop stop-color="#b6fff0" />
        <stop offset="1" stop-color="#47d1be" />
      </linearGradient>
      <linearGradient id="letter" x1=".4" y1="0" x2=".7" y2="1">
        <stop stop-color="#34c8b2" />
        <stop offset="1" stop-color="#008476" />
      </linearGradient>
      <linearGradient id="sky" x2=".8" y2="1">
        <stop stop-color="#e2fcf9" />
        <stop offset="1" stop-color="#fffffe" />
      </linearGradient>
      <linearGradient id="warm" x2=".4" y2="1">
        <stop stop-color="#ffe7a6" />
        <stop offset="1" stop-color="#f8b959" />
      </linearGradient>
      <filter id="shade" x="-60%" y="-60%" width="240%" height="260%">
        <feDropShadow dx="3" dy="16" stdDeviation="14" flood-color="#006964" flood-opacity=".16" />
      </filter>
      <pattern id="stars" width="24" height="24" patternUnits="userSpaceOnUse">
        <circle cx="2" cy="2" r="1" fill="#47a69c" opacity=".3" />
      </pattern>
      <mask id="fade"><rect width="640" height="460" fill="url(#rad)" /></mask>
      <radialGradient id="rad">
        <stop stop-color="white" />
        <stop offset="1" stop-color="black" />
      </radialGradient>
    </defs>
    <path fill="url(#stars)" mask="url(#fade)" d="M0 0h640v460H0z" />
    <g transform="rotate(-21 320 235)" stroke="#82cabc">
      <ellipse cx="320" cy="235" rx="291" ry="134" opacity=".5" />
      <ellipse cx="320" cy="235" rx="246" ry="100" opacity=".35" />
      <path
        stroke-dasharray="3 9"
        stroke-width="2"
        stroke-linecap="round"
        d="M30 235a290 134 0 0 1 580 0"
      />
    </g>
    <path
      d="M67 384c81 8 187-66 151-101-38-36-82 32-14 48 75 18 104-30 139-117"
      stroke="#0eaa95"
      stroke-width="2.7"
      stroke-dasharray="5 9"
      stroke-linecap="round"
    />
    <g filter="url(#shade)" transform="translate(-12 0)">
      <path
        d="M185 175Q174 171 185 167L487 68Q495 66 493 74L414 311Q411 319 405 313L323 250L281 291L276 219Z"
        fill="#007e72"
      />
      <path d="M185 175Q174 171 185 167L487 68 275 223Z" fill="url(#wing)" stroke="white" />
      <path d="M275 223 487 68 312 238 281 291Z" fill="#18af9b" />
      <path d="M281 291 312 238 343 253Z" fill="#057e79" />
      <path
        d="M311 237 487 68Q496 65 493 75L414 311Q411 319 405 313Z"
        fill="url(#fold)"
        stroke="#cafff3"
        stroke-linejoin="round"
        stroke-width="1.6"
      />
      <path d="M310 237 487 68 396 290Z" fill="url(#wing)" opacity=".68" />
    </g>
    <g filter="url(#shade)" transform="translate(98 130) rotate(-13)">
      <path
        d="M0 19Q0 0 19 0H77Q96 0 96 19V50Q96 69 77 69H45L26 83Q22 86 22 80V69H19Q0 69 0 50Z"
        fill="url(#letter)"
      />
      <g fill="#e5fff9">
        <circle cx="25" cy="35" r="5" />
        <circle cx="48" cy="35" r="5" />
        <circle cx="71" cy="35" r="5" />
      </g>
    </g>
    <g filter="url(#shade)" transform="translate(441 269) rotate(12)">
      <rect width="102" height="80" rx="22" fill="url(#sky)" stroke="white" stroke-width="2" />
      <circle cx="28" cy="29" r="10" fill="#41bfac" />
      <path d="M45 29H81M20 53H70" stroke="#8cd9cb" stroke-linecap="round" stroke-width="7" />
    </g>
    <g filter="url(#shade)" transform="translate(242 37) rotate(11)">
      <rect width="46" height="46" rx="14" fill="url(#warm)" />
      <path
        d="M15 23l6 6 11-12"
        stroke="white"
        stroke-width="4"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
    </g>
    <circle cx="531" cy="172" r="7" fill="#17ad98" />
    <circle cx="128" cy="320" r="5" fill="#ffbe56" />
    <circle cx="312" cy="373" r="5" fill="#0db8ac" />
    <g fill="#5abcd0">
      <path
        d="M151 64q1 12 13 13-12 1-13 13-1-12-13-13 12-1 13-13M478 378q1 9 9 10-8 1-9 10-1-9-9-10 8-1 9-10"
      />
    </g>
  </svg>
</template>
