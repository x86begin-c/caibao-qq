<script setup lang="ts">
/** A single panoramic drawing. The header crops the horizon, sign-in keeps the foreground. */
const props = defineProps<{ wide?: boolean }>()
// Keep individual pines upright even on steep banks. One SVG path per bank.
function woodland(x: number, y: number, length: number, slope: number, height: number) {
  const trees: string[] = []
  const step = Math.max(3, height / 12)
  for (let i = 0; i * step < length; i++) {
    const offset = i * step
    const base = y + offset * slope + 6 * Math.sin(i * 0.25)
    const h =
      height * (0.52 + 0.44 * Math.sin(6.84 * i) * Math.cos(4.27 * i)) * (1 - (0.34 * offset) / length)
    const cx = x + offset
    const point = (w: number, k: number) => Math.round(cx + h * w) + ' ' + Math.round(base - h * k)
    trees.push('M' + point(0, 1))
    for (let j = 1; j <= 5; j++)
      trees.push('L' + point(j * 0.035, 1 - j / 5) + ' ' + point(j * 0.021, 1 - j / 5 + 0.045))
    for (let j = 5; j >= 1; j--)
      trees.push(
        'L' + point(-j * 0.035, 1 - j / 5) + ' ' + point((1 - j) * 0.021, 1 - (j - 1) / 5 + 0.045),
      )
    trees.push('Z')
  }
  return trees.join('')
}
const bank = props.wide ? woodland(-208, 457, 718, 0.44, 193) : ''
const cape = woodland(1012, 305, 269, -0.53, 43)
</script>
<template>
  <svg
    class="seascape"
    xmlns="http://www.w3.org/2000/svg"
    :viewBox="wide ? '-180 -500 2110 1260' : '-130 -42 1450 475'"
    :preserveAspectRatio="wide ? 'none' : 'xMaxYMid meet'"
    aria-hidden="true"
    focusable="false"
  >
    <defs>
      <linearGradient id="cbSky" x2="0" y2="1">
        <stop stop-color="var(--top)" />
        <stop offset=".54" stop-color="var(--sky)" />
        <stop offset=".9" stop-color="var(--mist)" />
        <stop offset="1" stop-color="var(--haze)" />
      </linearGradient>
      <radialGradient id="cbLight">
        <stop stop-color="var(--sunlight)" />
        <stop offset=".45" stop-color="var(--sunlight)" stop-opacity=".55" />
        <stop offset="1" stop-color="var(--sunlight)" stop-opacity="0" />
      </radialGradient>
      <linearGradient id="cbFar" x2="0" y2="1">
        <stop stop-color="var(--far)" />
        <stop offset="1" stop-color="var(--mist)" />
      </linearGradient>
      <linearGradient id="cbMiddle" x2=".08" y2="1">
        <stop stop-color="var(--mountain)" />
        <stop offset="1" stop-color="var(--pale-blue)" />
      </linearGradient>
      <linearGradient id="cbNear" x2=".12" y2="1">
        <stop stop-color="var(--ridge)" />
        <stop offset="1" stop-color="var(--lower)" />
      </linearGradient>
      <linearGradient id="cbCape" x2=".26" y2=".85">
        <stop stop-color="var(--pines)" />
        <stop offset="1" stop-color="var(--cape)" />
      </linearGradient>
      <linearGradient id="cbLake" x2=".04" y2="1">
        <stop stop-color="var(--horizon)" />
        <stop offset=".17" stop-color="var(--water)" />
        <stop offset=".65" stop-color="var(--tide)" />
        <stop offset="1" stop-color="var(--deep)" />
      </linearGradient>
      <linearGradient id="cbLightSail" x2="1" y2=".64">
        <stop stop-color="#fff" />
        <stop offset=".58" stop-color="var(--sail)" />
        <stop offset="1" stop-color="var(--fold)" />
      </linearGradient>
      <linearGradient id="cbGold" x1=".1" y1=".2" x2="1" y2=".9">
        <stop stop-color="#fff6c6" />
        <stop offset=".48" stop-color="#ffce84" />
        <stop offset="1" stop-color="#fa9564" />
      </linearGradient>
      <linearGradient id="cbGlare" x2="0" y2="1">
        <stop stop-color="var(--reflection)" stop-opacity=".9" />
        <stop offset="1" stop-color="var(--reflection)" stop-opacity="0" />
      </linearGradient>
      <linearGradient id="cbCloud" x2=".85" y2=".15">
        <stop stop-color="var(--cloud)" stop-opacity="0" />
        <stop offset=".38" stop-color="var(--cloud)" stop-opacity=".65" />
        <stop offset="1" stop-color="var(--cloud)" stop-opacity="0" />
      </linearGradient>
      <path id="cbGull" d="M0 0Q12-1 20 8Q28-2 44-3Q28 2 20 14Q13 5 0 0Z" />
      <path id="cbSpark" d="M-7 0Q0 0 0-10Q0 0 7 0Q0 0 0 10Q0 0-7 0Z" />
    </defs>
    <path fill="url(#cbSky)" d="M-250-500h2300v810H-250z" />
    <ellipse cx="558" cy="245" rx="615" ry="415" fill="url(#cbLight)" />
    <g class="stars" fill="white">
      <circle
        v-for="i in 85"
        :key="i"
        :cx="((i * 347) % 1920) - 130"
        :cy="((i * 249) % 620) - 457"
        :r="(i % 5) * 0.24 + 0.45"
        :opacity="0.32 + (i % 7) * 0.1"
      />
      <use href="#cbSpark" transform="translate(1123 24) scale(.68)" />
      <use href="#cbSpark" transform="translate(266 -101) scale(.6)" />
      <use href="#cbSpark" transform="translate(911 -308) scale(1.15)" />
      <use href="#cbSpark" transform="translate(648 45) scale(.5)" />
    </g>
    <circle cx="563" cy="167" r="77" fill="var(--orb)" opacity=".15" />
    <circle cx="563" cy="167" r="61" fill="var(--orb)" />
    <g fill="url(#cbCloud)">
      <path d="M-240 19Q-59-2 139 55Q166 62 199 76Q233 72 305 109L606 141L342 127L137 110L-238 56Z" />
      <path d="M-222 63Q-40 42 210 105L374 128L28 95Z" />
      <path d="M365 81Q452 81 488 96L576 102L502 101L608 109L433 104L284 91Z" opacity=".64" />
      <path
        d="M722 103Q832 70 898 68Q944 49 979 54Q1073 10 1229 26L1480-16L1640 10L1265 45L1304 50L923 82L634 132Z"
      />
      <path d="M382 194L563 185L526 193L770 179L427 207Z" />
      <path
        opacity=".36"
        transform="translate(-45 -80)"
        d="M-290-238Q-64-255 41-214Q77-215 144-190Q248-165 489-145L222-156L266-149L-219-190Z"
      />
      <path
        d="M637-104Q881-163 982-159Q1047-196 1100-186Q1148-224 1240-206L1851-349V-146L1380-167L1190-159Z"
      />
      <path d="M603-86L962-153L1109-144Z" />
    </g>
    <g fill="var(--bird)">
      <use href="#cbGull" transform="translate(307 118) rotate(-12) scale(.8)" />
      <use href="#cbGull" transform="translate(361 87) rotate(8) scale(.58)" />
      <use href="#cbGull" transform="translate(259 98) rotate(-22) scale(.46)" />
      <use href="#cbGull" transform="translate(216 135) rotate(-16) scale(.33)" />
      <use href="#cbGull" transform="translate(734 137) rotate(17) scale(.42)" />
      <use href="#cbGull" transform="translate(696 117) rotate(-12) scale(.28)" />
    </g>
    <path
      fill="url(#cbFar)"
      d="M-245 69L-15 145 32 139 178 209 254 166 287 174 375 139 405 164 422 167 472 208 519 217 571 242 599 232 620 215 658 222 742 171 755 179 806 145 833 153 887 103 952 132 1035 94 1068 106 1112 83 1162 109 1207 61 1279 94 1331 71 1532 138 1765-59 1960 98V334H-245Z"
    />
    <path
      fill="var(--snow)"
      opacity=".48"
      d="M742 171L681 240 731 205 753 203 761 183 806 145 755 179ZM887 103L822 187 855 156 890 146 931 179ZM1035 94L977 156 1024 132 1059 158ZM375 139L350 193 375 171 431 196 405 164Z"
    />
    <path
      fill="url(#cbMiddle)"
      d="M-220 38L-19 90 16 115 66 119 108 160 158 188 193 188 242 213 304 233 357 205 391 220 417 222 478 260 538 273 568 298 644 278 723 221 778 218 799 190 851 212 926 165 955 170 1006 144 1063 169 1158 138 1220 92 1296 121 1368 48 1436 93 1643 186 1815 30 1960 0V326H-220Z"
    />
    <path
      fill="url(#cbNear)"
      opacity=".8"
      d="M-210 89L-45 158 16 178 48 176 100 207 130 210 188 233 256 243 287 251 319 253 361 272 417 284 465 304H-210ZM626 308L713 273 769 268 810 256 840 237 896 226 973 187 1003 198 1024 197 1108 160 1131 156 1201 107 1303 162 1425 126 1566 197 1935 54V326Z"
    />
    <path
      fill="var(--mist)"
      opacity=".61"
      d="M-15 281L300 286 439 295 682 288 788 269 954 259 863 293 638 304 48 302Z"
    />
    <path fill="url(#cbLake)" d="M-220 298H2020V786H-220Z" />
    <ellipse cx="560" cy="337" rx="281" ry="352" fill="url(#cbLight)" opacity=".25" />
    <ellipse cx="551" cy="312" rx="320" ry="35" fill="url(#cbLight)" opacity=".65" />
    <g fill="url(#cbNear)">
      <path
        d="M-200 114L-73 179 14 191 110 236 164 245 207 267 237 272 271 283 319 291 407 307 185 314-204 309Z"
      />
      <path
        d="M692 306L794 286 846 256 904 244 933 252 975 240 1064 218 1129 174 1185 185 1250 146 1294 126 1329 137 1366 88 1514 75 1610 218 1841 0 1958 5V335Z"
      />
    </g>
    <g fill="url(#cbCape)">
      <path d="M-199 164L-26 239 17 252 88 282 117 285 157 307 267 326 234 329-201 350Z" />
      <path
        d="M928 319L1001 297 1022 282 1061 271 1075 257 1106 247 1167 223 1186 199 1224 190 1254 157 1292 151 1330 133 1383 148 1549 215 1955 68V393Z"
      />
    </g>
    <path :d="cape" fill="var(--pines)" opacity=".65" />
    <path
      fill="var(--ridge)"
      opacity=".2"
      d="M972 326L1490 366 1812 490 1919 634 1302 524 1074 372 1183 364Z"
    />
    <g stroke="var(--gleam)" stroke-linecap="round" fill="none">
      <path
        d="M-192 354L334 333M148 335L455 323M358 341L713 344M9 431L456 394M1081 396L1286 388M-60 511L816 452M60 586L611 530M745 627L1465 519M907 452L1752 409"
        opacity=".56"
      />
      <path
        v-for="i in 52"
        :key="i"
        :d="
          'M' +
          (((i * 233) % 1403) - 87) +
          ' ' +
          (318 + ((i * 71) % 290)) +
          'l' +
          (23 + ((i * 31) % 126)) +
          ' -2'
        "
        :stroke-width="0.8 + (i % 4) * 0.45"
        :opacity="0.12 + (i % 4) * 0.1"
      />
    </g>
    <g fill="var(--reflection)" opacity=".95">
      <path
        d="M348 304L731 302 548 308ZM444 317L687 312 523 320 475 320ZM455 327L588 322 503 330ZM522 335L624 330 583 337ZM443 349L538 343 557 350ZM561 368L667 359 618 367ZM481 385L554 383 502 388ZM473 406L619 397 536 407ZM438 432L524 424 505 430ZM488 459L548 455 501 461Z"
      />
      <use href="#cbSpark" transform="translate(497 368) scale(.65)" />
      <use href="#cbSpark" transform="translate(614 341) scale(.51)" />
      <use href="#cbSpark" transform="translate(592 409) scale(.52)" />
    </g>
    <g class="sailboat">
      <path fill="var(--ridge)" opacity=".45" d="M697 362L957 356 913 365 940 371 835 373 721 371Z" />
      <path
        fill="url(#cbGlare)"
        opacity=".62"
        d="M779 367L926 364 909 376 854 380 916 384 809 397 858 401 793 409 873 410 833 423 892 427 809 431 884 440 803 451 790 505 782 470 759 450 772 437 723 427 757 420 714 408 756 403 676 389 749 384 692 380Z"
      />
      <path fill="var(--gleam)" d="M677 357Q781 377 1030 349L937 362 1068 362Q780 383 651 361Z" />
      <path fill="var(--rig)" d="M805 62H808L810 345H805Z" />
      <path fill="url(#cbGold)" d="M806 64C827 57 843 77 875 72Q847 91 806 82Z" />
      <path
        fill="url(#cbLightSail)"
        d="M814 92C866 150 954 262 953 313Q893 301 813 319Q838 191 814 92Z"
      />
      <path
        fill="var(--fold)"
        opacity=".56"
        d="M814 92Q853 197 822 307Q862 290 953 313Q881 303 813 319Q838 191 814 92Z"
      />
      <path
        stroke="var(--seam)"
        fill="none"
        opacity=".48"
        d="M828 183Q862 178 889 188M825 248Q869 236 928 253M823 283Q883 266 946 287"
      />
      <path fill="var(--sail)" d="M798 101Q676 259 655 329L795 314Q761 246 798 101Z" />
      <path fill="url(#cbGold)" d="M798 101Q682 252 673 323L655 329Q676 259 798 101Z" />
      <path fill="url(#cbLightSail)" d="M797 109Q714 268 687 321L795 314Q761 246 797 109Z" />
      <path fill="var(--fold)" opacity=".65" d="M696 322L795 314Q759 247 798 101Q754 235 764 304Z" />
      <path fill="var(--rig)" d="M813 319L955 313 954 317 814 324ZM739 342L767 328 866 328 898 344Z" />
      <path fill="#fff" d="M731 345L766 327H858L873 338 861 340 849 333H768L748 347Z" />
      <path fill="var(--hull)" d="M635 337Q795 347 949 334L917 359Q828 366 681 359Z" />
      <path fill="url(#cbLightSail)" d="M629 334Q752 348 954 331L943 342Q798 356 646 344Z" />
      <path fill="#fff" d="M622 359Q681 354 741 364Q789 370 820 365Q766 377 707 365Q671 359 622 359Z" />
    </g>
    <path
      v-if="wide"
      fill="url(#cbCape)"
      d="M-244 424Q-15 485 151 571L258 605 312 641 378 656 442 713 619 763H-244ZM1033 772L1322 664 1398 575 1461 557 1517 478 1619 471 1679 431 1980 340V781Z"
    />
    <g v-if="wide" fill="var(--pines)">
      <path :d="bank" />
      <path d="M-210 440L536 765H-210Z" />
    </g>
  </svg>
</template>
<style scoped>
.seascape {
  --top: #edf4ff;
  --sky: #a8d1ff;
  --mist: #e7efff;
  --haze: #ffe6cc;
  --sunlight: #ffdfc2;
  --orb: #fff9e7;
  --cloud: white;
  --bird: #496ba3;
  --far: #acbce8;
  --snow: #f5f7ff;
  --mountain: #809ee2;
  --pale-blue: #cadbfc;
  --ridge: #486ec1;
  --lower: #89acf0;
  --cape: #3f69bc;
  --pines: #183b83;
  --horizon: #b8ddff;
  --water: #75b1f8;
  --tide: #446edb;
  --deep: #2147ac;
  --reflection: #fff5d2;
  --gleam: #f6f8ff;
  --sail: #fff;
  --fold: #b2cef5;
  --seam: #91aee5;
  --rig: #365e9b;
  --hull: #264589;
  pointer-events: none;
  user-select: none;
  display: block;
}
.stars {
  opacity: 0;
}
.dark .seascape {
  --top: #0d1529;
  --sky: #1f3672;
  --mist: #676ab4;
  --haze: #ed9983;
  --sunlight: #eb987d;
  --orb: #ffeac1;
  --cloud: #b1bef9;
  --bird: #28346e;
  --far: #585c98;
  --snow: #ad9ec6;
  --mountain: #394478;
  --pale-blue: #7971a3;
  --ridge: #1c306a;
  --lower: #3d5492;
  --cape: #1c3166;
  --pines: #0c1c44;
  --horizon: #8184c3;
  --water: #3f569b;
  --tide: #1b3170;
  --deep: #0d1d47;
  --reflection: #ffd8b5;
  --gleam: #aac3fb;
  --sail: #f9e4d4;
  --fold: #758fc9;
  --seam: #8699c4;
  --rig: #1d3262;
  --hull: #0d1c48;
}
.dark .stars {
  opacity: 0.9;
}
[data-tone='iris'] .seascape {
  --top: #f6f2ff;
  --sky: #c7c3f7;
  --mist: #f3ebff;
  --haze: #fff0d8;
  --sunlight: #ffe3d4;
  --bird: #775f9e;
  --far: #b3a6d5;
  --mountain: #9286c5;
  --pale-blue: #d9cef4;
  --ridge: #6459a4;
  --lower: #a99ce6;
  --cape: #635bb1;
  --pines: #373074;
  --horizon: #d1c2f8;
  --water: #ac9beb;
  --tide: #7872d8;
  --deep: #434395;
  --fold: #ccc0ec;
  --seam: #9b8bd4;
  --rig: #685f97;
  --hull: #514984;
}
.dark[data-tone='iris'] .seascape {
  --top: #151229;
  --sky: #382d6d;
  --mist: #8c6ca1;
  --haze: #fa938d;
  --sunlight: #ed947b;
  --bird: #382767;
  --far: #675590;
  --mountain: #4c347d;
  --pale-blue: #997eac;
  --ridge: #312560;
  --lower: #523b8f;
  --cape: #372869;
  --pines: #1a1547;
  --horizon: #a481bd;
  --water: #614995;
  --tide: #362673;
  --deep: #15123a;
  --fold: #9f8ac3;
  --seam: #b3a3d4;
  --rig: #3e3265;
  --hull: #23154c;
}
[data-tone='pine'] .seascape {
  --top: #effaf6;
  --sky: #a8d9d5;
  --mist: #e2f2ec;
  --haze: #fff1dc;
  --sunlight: #ffe2b6;
  --bird: #447975;
  --far: #97b7bd;
  --mountain: #669ea5;
  --pale-blue: #b9e0de;
  --ridge: #377d87;
  --lower: #77b3ab;
  --cape: #256969;
  --pines: #104447;
  --horizon: #aadcd8;
  --water: #66b6b1;
  --tide: #398993;
  --deep: #154f65;
  --fold: #b0d5d5;
  --seam: #75a5ad;
  --rig: #306770;
  --hull: #194a57;
}
.dark[data-tone='pine'] .seascape {
  --top: #0a191e;
  --sky: #1a4d56;
  --mist: #5d8680;
  --haze: #de9873;
  --sunlight: #e39979;
  --bird: #134044;
  --far: #456269;
  --mountain: #264d5d;
  --pale-blue: #7c958f;
  --ridge: #103c4c;
  --lower: #24616a;
  --cape: #0c3842;
  --pines: #052533;
  --horizon: #779c92;
  --water: #2f6467;
  --tide: #0c3d52;
  --deep: #071f2c;
  --fold: #72a2a3;
  --seam: #8cb4ad;
  --rig: #12393e;
  --hull: #031e2a;
}
</style>
