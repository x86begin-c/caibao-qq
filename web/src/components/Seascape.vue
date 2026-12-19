<script setup lang="ts">
/* One continuous, deterministic landscape for the sign-in screen and the home masthead.
   All the glints, trees and stars are compact paths. No remote assets or animation loop. */
defineProps<{ wide?: boolean }>()
function noise(i: number) {
  const x = Math.sin(13 + i * 10.328) * 15835.485
  return x - Math.floor(x)
}
function pinebank(points: number[][], height: number) {
  const triangles: string[] = []
  for (let i = 1; i < points.length; i++) {
    const [x, y] = points[i - 1],
      [b, c] = points[i]
    for (let a = x; a < b; a += Math.max(2, height / 14)) {
      let cx = Math.round(a)
      let base = Math.round(y + ((c - y) * (a - x)) / (b - x) + 3)
      const h = Math.round(height * (0.24 + 0.76 * noise(cx)) * (0.85 + 0.15 * Math.cos(a * 0.14)))
      triangles.push(`M${cx} ${base - h}l${(h * 0.17).toFixed(1)} ${h}h-${(h * 0.34).toFixed(1)}Z`)
    }
  }
  return (
    'M' + points.map((p) => p.join(' ')).join('L') + 'V315H' + points[0][0] + 'Z' + triangles.join('')
  )
}
function streaks(highlight: boolean) {
  const rays = []
  for (let i = 0; i < (highlight ? 155 : 350); i++) {
    const delta = Math.pow(noise(i + 8), 1.8) * 510
    const y = Math.round(289 + delta)
    const x = Math.round(
      highlight ? 870 + (noise(i + 88) - 0.5) * (96 + delta * 1.55) : noise(i + 18) * 1620 - 40,
    )
    const length = Math.round((1 + noise(i + 76) * 32) * (1 + delta / 90))
    const h = Math.round((0.51 + noise(i + 126)) * (1 + delta / 135))
    rays.push(`M${x} ${y}l${length} ${-h} ${Math.round(length * 0.7)} ${h}Z`)
  }
  return rays.join('')
}
const skyDots = Array.from({ length: 258 }, (_, i) => {
  const x = Math.round(1550 * noise(i)),
    y = Math.round(820 * noise(i + 21)) - 710
  return `M${x} ${y}h.2`
}).join('')
const reflection = streaks(true),
  ripples = streaks(false)
const near = pinebank(
  [
    [1152, 311],
    [1223, 284],
    [1280, 269],
    [1310, 247],
    [1398, 228],
    [1451, 200],
    [1505, 193],
  ],
  30,
)
const grove = pinebank(
  [
    [0, 146],
    [155, 160],
    [276, 208],
    [368, 227],
    [462, 220],
    [490, 251],
    [554, 256],
    [610, 285],
    [682, 299],
  ],
  36,
)
</script>
<template>
  <svg
    class="seascape"
    xmlns="http://www.w3.org/2000/svg"
    :viewBox="wide ? '255 -560 1170 1330' : '0 0 1500 450'"
    :preserveAspectRatio="wide ? 'xMidYMid slice' : 'xMaxYMid meet'"
    aria-hidden="true"
    focusable="false"
  >
    <defs>
      <linearGradient id="sea-sky" x1="0" y1="0" x2="0" y2="1">
        <stop stop-color="var(--deep)" />
        <stop offset=".53" stop-color="var(--deep)" />
        <stop offset=".79" stop-color="var(--sky)" />
        <stop offset="1" stop-color="var(--light)" />
      </linearGradient>
      <radialGradient id="sun-flare">
        <stop stop-color="#ffdb93" />
        <stop offset=".39" stop-color="#ffe799" stop-opacity=".38" />
        <stop offset="1" stop-color="#ffdd8f" stop-opacity="0" />
      </radialGradient>
      <linearGradient id="water-fill" x1="0" y1="0" x2="0" y2="1">
        <stop stop-color="var(--water)" />
        <stop offset=".26" stop-color="var(--sea)" />
        <stop offset=".68" stop-color="var(--deep)" />
        <stop offset="1" stop-color="var(--rock)" />
      </linearGradient>
      <linearGradient id="coast" x2="0" y2="1">
        <stop stop-color="var(--wave)" />
        <stop offset="1" stop-color="var(--deep)" />
      </linearGradient>
      <linearGradient id="light-path" x2="0" y2="1">
        <stop stop-color="#ffe8ae" />
        <stop offset="1" stop-color="#ffd687" stop-opacity=".07" />
      </linearGradient>
      <linearGradient id="sail" x2=".78" y2="1">
        <stop stop-color="#fff2c9" />
        <stop offset=".34" stop-color="#ffbd68" />
        <stop offset="1" stop-color="#fa6143" />
      </linearGradient>
      <linearGradient id="silk">
        <stop stop-color="#ffcb73" />
        <stop offset="1" stop-color="#ff7c4a" />
      </linearGradient>
      <linearGradient id="beam" x1="1" y1="0" x2="0" y2="0">
        <stop stop-color="#fff6be" stop-opacity=".45" />
        <stop offset="1" stop-color="#fff6be" stop-opacity="0" />
      </linearGradient>
      <path id="glimmer" d="M0-10Q1 0 8 0Q1 1 0 10Q-1 1-8 0Q-1 0 0-10" fill="#fff6d7" />
      <path id="bird" d="M0 0q11-3 19 4q4-10 17-12q-13 4-16 16Q10 0 0 0" />
      <path id="mast" d="M0 0V160" stroke="#f5e7be" stroke-width="2.5" />
      <path id="wave" d="M0 0Q90 -13 194 1C105 -3 40 6 0 0Z" />
    </defs>
    <path fill="url(#sea-sky)" d="M0-980H1510V310H0Z" />
    <path
      :d="skyDots"
      fill="none"
      stroke="#cfece8"
      stroke-width="2.8"
      stroke-linecap="round"
      opacity=".76"
    />
    <g opacity=".65">
      <use href="#glimmer" x="365" y="-153" />
      <use href="#glimmer" x="726" y="35" />
      <use href="#glimmer" x="1085" y="-366" />
      <use href="#glimmer" x="1348" y="18" />
      <use href="#glimmer" x="442" y="86" />
      <use href="#glimmer" x="1116" y="-107" />
      <use href="#glimmer" x="840" y="-480" />
      <use href="#glimmer" x="1167" y="91" />
    </g>
    <g fill="none" stroke="#d7efdf" stroke-width="1" opacity=".26">
      <path d="M227 164C521-75 996-127 1355-432" />
      <path d="M1038 93Q1376-102 1518-378" />
      <path d="M680 37Q953-67 1113-235" />
    </g>
    <g fill="#c6ede8" opacity=".19">
      <path d="M235 144L638 70L481 108L629 95L327 140Z" />
      <path d="M604 138L916 102L826 123L937 122L667 141Z" />
      <path d="M1190 76L1509 11V52L1360 55L1433 39Z" />
      <path d="M858 60L1104 17L1064 35L1222 18Z" />
      <path d="M420-75L923-268L770-197L912-229Z" opacity=".36" />
    </g>
    <ellipse cx="900" cy="184" rx="405" ry="370" fill="url(#sun-flare)" />
    <g fill="none" stroke="#fff7df" opacity=".38" stroke-width="1">
      <circle cx="900" cy="171" r="125" />
      <circle cx="900" cy="171" r="131" stroke-dasharray="1 13" />
      <path d="M499 150C710 48 975 20 1317-69" />
    </g>
    <circle cx="900" cy="171" r="93" fill="#fff4ce" />
    <g fill="#fff6cc" opacity=".81">
      <path d="M680 187L921 170L844 183L953 181Z" />
      <path d="M950 155L1155 142L1065 153Z" />
    </g>
    <g fill="var(--ridge)" opacity=".57">
      <path
        d="M0 303V47L435 65L533 119L586 97L632 148L689 143L772 197L796 191L858 231L918 209L963 221L1055 151L1106 157L1168 103L1205 112L1358 59L1502 55V302Z"
      />
      <path
        d="M753 199L828 185L916 247L975 237L1070 181L1149 202L1223 157L1284 167L1501 122V295H754Z"
        opacity=".65"
      />
    </g>
    <g fill="#fff1c8" opacity=".32">
      <path d="M1055 151L992 202L1052 173L1040 186L1082 157Z" />
      <path d="M685 143L765 193L729 183L707 164L720 179L681 156L648 155Z" />
      <path d="M1168 103L1114 151L1162 122L1150 142L1199 113L1249 101Z" />
    </g>
    <path
      fill="var(--wave)"
      d="M0 32L239 93L316 81L444 135L493 102L607 177L663 177L746 234L787 226L898 272L960 252L1021 249L1125 201L1185 176L1253 178L1385 94L1501 88V299H0Z"
    />
    <path
      fill="var(--sea)"
      opacity=".8"
      d="M306 160L496 139L573 208L589 202L659 228L723 262L785 260L856 286L1040 291L1167 228L1251 211L1367 161L1402 170L1507 96V301H256Z"
    />
    <path
      fill="var(--deep)"
      opacity=".7"
      d="M0 68L240 182L442 171L529 242L598 237Q635 259 703 264L751 287L788 290L1173 293L1240 237Q1278 222 1308 231L1384 191L1420 197L1501 159V314H0Z"
    />
    <path fill="url(#water-fill)" d="M0 288H1510V1020H0Z" />
    <path fill="#fae8b8" opacity=".76" d="M710 288H1107L935 291L966 293L905 295Z" />
    <path fill="url(#light-path)" :d="reflection" />
    <path :d="ripples" fill="#c4f3e2" opacity=".41" />
    <path fill="var(--rock)" opacity=".78" d="M0 292L679 298L498 317L727 309L345 353L666 356L0 527Z" />
    <g fill="var(--rock)">
      <path :d="grove" />
      <path :d="near" />
      <path d="M1501 288L1178 299L1269 319L1367 324L1291 333L1501 354Z" />
    </g>
    <path
      fill="var(--sea)"
      d="M1238 126L1301 130L1191 176L1200 191L1163 236L1102 248L1040 277L1010 272L1055 256L1110 236L1163 171Z"
      opacity=".21"
    />
    <g transform="translate(1280 211)">
      <path d="M0 0L-266-40V36Z" fill="url(#beam)" />
      <path fill="#f4eac6" d="M-5 4H5L10 55H-11Z" />
      <path fill="#e68855" d="M-7 17H7L8 29H-8Z" />
      <path fill="var(--rock)" d="M0 5L5 4L10 54L1 50ZM-9-6L0-14L9-6ZM-10 3H10V7H-10Z" />
      <rect fill="#fff6b2" x="-6" y="-6" width="12" height="9" />
      <path stroke="var(--rock)" stroke-width="2" d="M-6 4V-7M6 4V-7M0-14V-19" />
      <circle r="25" fill="url(#sun-flare)" />
    </g>
    <g fill="var(--deep)">
      <use href="#bird" x="711" y="130" />
      <use href="#bird" transform="translate(768 96) scale(.63)" />
      <use href="#bird" transform="translate(783 139) scale(.77)" />
      <use href="#bird" transform="translate(1035 82) scale(.55)" />
      <use href="#bird" transform="translate(1072 69) scale(.43)" />
    </g>
    <g transform="translate(1080 354)">
      <path
        d="M-76 21L67 17L33 30L-27 24L-34 31L19 35L-24 38L46 43L1 47L19 51L-3 56L8 64L-26 60L-35 53L-11 48L-56 44L-45 37L-65 32Z"
        fill="#ff9e62"
        opacity=".53"
      />
      <path d="M-90-1L-19-195L75-12" fill="none" stroke="#d0d8ac" stroke-width="1.2" />
      <path d="M-18-210L-13 9" stroke="#ffdda7" stroke-width="3.5" />
      <path d="M-18-207Q-33-210-59-194L-17-198Z" fill="#ff904f" />
      <path fill="url(#sail)" d="M-24-189Q-28-87-98-9L-21-21Z" />
      <path fill="#fff4c7" d="M-24-189Q-54-79-103-8L-91-13Q-37-91-24-189" />
      <path d="M-12-176Q66-83 71-19L-12-21Z" fill="url(#silk)" />
      <path d="M-11-173Q11-75 71-19L-7-35Z" fill="#ffda83" />
      <path d="M-11-170L-7-32L62-18L-12-22Z" fill="#fff2cb" />
      <path
        d="M-24-126L-56-104M-22-75L-80-48M7-129L32-92M9-79L50-51"
        fill="none"
        stroke="#fff4da"
        opacity=".4"
      />
      <path d="M-54-1L-37-14L26-14L45-1Z" fill="#f6d59d" />
      <path fill="#16333e" d="M-40-7L-32-12H-18V-7ZM-11-7V-12H9L15-7Z" />
      <path fill="var(--rock)" d="M-118-5Q-38 5 98-6L87 12L-87 16Z" />
      <path d="M-117-5Q5 4 98-6" fill="none" stroke-width="4" stroke="#ffdeb3" />
      <path d="M-172 15L-89 9L-45 18L45 14L23 17L218 10L81 21L-103 23Z" fill="#d0eedb" opacity=".83" />
      <path d="M-75 68L-21 67L-64 73L-10 88L24 79L27 68L82 64L-38 65Z" fill="#ffb75b" opacity=".29" />
    </g>
    <g fill="#e6f5db" opacity=".56">
      <use href="#wave" x="736" y="336" />
      <use href="#wave" x="1197" y="419" />
      <use href="#wave" x="685" y="473" />
      <use href="#wave" x="985" y="561" />
      <use href="#wave" x="839" y="675" />
      <use href="#wave" x="1110" y="510" />
    </g>
    <g fill="var(--rock)">
      <path
        d="M1530 354L1470 365L1407 391L1353 398L1329 410L1375 410L1288 429L1165 439L1101 456H1530Z"
      />
      <path
        d="M0 385L209 394L362 478L439 506L449 551L605 569L728 611L684 658L807 722L920 738L985 833H0Z"
      />
      <path d="M1510 550L1324 601L1267 664L1152 688L1100 748L948 811H1510Z" />
    </g>
  </svg>
</template>
<style scoped>
.seascape {
  --deep: #103246;
  --sky: #386c86;
  --light: #c3d5cc;
  --ridge: #597e87;
  --water: #8dcccb;
  --sea: #296581;
  --wave: #457f92;
  --rock: #0a2538;
  display: block;
  pointer-events: none;
  user-select: none;
}
[data-tone='tide'] .seascape {
  --deep: #0c3038;
  --sky: #1f6269;
  --light: #aed9c8;
  --ridge: #4c8784;
  --water: #75c3b3;
  --sea: #13606a;
  --wave: #338082;
  --rock: #082630;
}
[data-tone='iris'] .seascape {
  --deep: #27213e;
  --sky: #615280;
  --light: #ffe5ba;
  --ridge: #957790;
  --water: #dbad9e;
  --sea: #61537a;
  --wave: #8d7699;
  --rock: #1d182f;
}
[data-tone='pine'] .seascape {
  --deep: #0e352f;
  --sky: #366959;
  --light: #cbddb2;
  --ridge: #79967d;
  --water: #94c395;
  --sea: #226153;
  --wave: #477c68;
  --rock: #112925;
}
.dark .seascape {
  filter: saturate(0.91) brightness(0.87);
}
</style>
