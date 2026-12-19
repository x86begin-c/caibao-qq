<script setup lang="ts">
/* The login page and the dashboard share one original illustration. All facets,
   fields of light and reflections respond to the selected palette. */
defineProps<{ wide?: boolean }>()
const glints = [
  [449, 140, 3],
  [604, 44, 5],
  [836, 85, 7],
  [811, 176, 4],
  [764, 15, 3],
  [516, 94, 5],
  [879, 134, 3],
  [630, 119, 3],
  [567, 190, 3],
  [681, 215, 3],
  [902, 52, 6],
  [740, -65, 7],
  [479, -118, 6],
  [565, -33, 4],
  [832, -101, 3],
  [911, 316, 6],
]
const foam = Array.from({ length: 90 }, (_, i) => {
  const x = ((i * 163.3) % 1040) + 85
  const y = 139 + ((i * 37.58) % 66) + Math.sin(x / 86) * 11
  const w = 3 + ((13 * i) % 35)
  return `M${x.toFixed(1)} ${y.toFixed(1)}l${w} -.85 -${w / 2} 1.45Z`
}).join('')
</script>
<template>
  <svg
    class="seascape"
    :class="{ wide }"
    xmlns="http://www.w3.org/2000/svg"
    :viewBox="wide ? '403 -245 540 655' : '0 0 960 220'"
    :preserveAspectRatio="wide ? 'xMidYMid slice' : 'xMaxYMid meet'"
    focusable="false"
    aria-hidden="true"
  >
    <defs>
      <linearGradient id="cb-sky" x1="0" y1="0" x2=".15" y2="1">
        <stop stop-color="var(--zenith)" />
        <stop offset=".68" stop-color="var(--sky)" />
        <stop offset="1" stop-color="var(--haze)" />
      </linearGradient>
      <radialGradient id="cb-glow">
        <stop stop-color="var(--light)" />
        <stop offset=".46" stop-color="var(--light)" stop-opacity=".62" />
        <stop offset="1" stop-color="var(--light)" stop-opacity="0" />
      </radialGradient>
      <linearGradient id="cb-cloud" x2=".2" y2="1">
        <stop stop-color="#fff" stop-opacity=".96" />
        <stop offset="1" stop-color="#fff" stop-opacity="0" />
      </linearGradient>
      <linearGradient id="cb-water" x1=".5" y1="0" x2=".55" y2="1">
        <stop stop-color="var(--haze)" />
        <stop offset=".26" stop-color="var(--swell)" />
        <stop offset=".78" stop-color="var(--tint)" />
        <stop offset="1" stop-color="var(--horizon)" />
      </linearGradient>
      <linearGradient id="cb-far" x2=".9" y2=".4">
        <stop stop-color="var(--tint)" />
        <stop offset=".61" stop-color="var(--haze)" />
        <stop offset="1" stop-color="var(--surf)" />
      </linearGradient>
      <linearGradient id="cb-veil" x2=".8" y2=".3">
        <stop stop-color="var(--swell)" />
        <stop offset=".64" stop-color="var(--haze)" />
        <stop offset="1" stop-color="var(--sky)" />
      </linearGradient>
      <linearGradient id="cb-peak" x2=".28" y2=".95">
        <stop stop-color="var(--peak)" />
        <stop offset="1" stop-color="var(--haze)" stop-opacity=".1" />
      </linearGradient>
      <linearGradient id="cb-sail" x1=".32" y1=".15" x2=".88" y2=".87">
        <stop stop-color="var(--beam)" />
        <stop offset=".44" stop-color="var(--crest)" />
        <stop offset="1" stop-color="var(--keel)" />
      </linearGradient>
      <linearGradient id="cb-edge" x1=".06" x2=".84" y2=".88">
        <stop stop-color="#fff" />
        <stop offset=".4" stop-color="var(--beam)" />
        <stop offset="1" stop-color="var(--crest)" />
      </linearGradient>
      <linearGradient id="cb-foil" x1=".07" y1=".2" x2=".9" y2=".72">
        <stop stop-color="#fff" />
        <stop offset=".45" stop-color="#f5faff" />
        <stop offset=".85" stop-color="var(--pearl)" />
        <stop offset="1" stop-color="var(--beam)" />
      </linearGradient>
      <linearGradient id="cb-hull" x1=".5" x2=".42" y2="1">
        <stop stop-color="var(--beam)" />
        <stop offset=".19" stop-color="var(--crest)" />
        <stop offset=".88" stop-color="var(--keel)" />
        <stop offset="1" stop-color="var(--shade)" />
      </linearGradient>
      <linearGradient id="cb-shard" x1=".9" x2=".17" y2=".85">
        <stop stop-color="var(--beam)" />
        <stop offset=".64" stop-color="var(--pearl)" />
        <stop offset="1" stop-color="#fff" />
      </linearGradient>
      <linearGradient id="cb-gold" x2=".22" y2="1">
        <stop stop-color="#ffea8d" />
        <stop offset=".53" stop-color="#ffbf49" />
        <stop offset="1" stop-color="#ff8d33" />
      </linearGradient>
      <radialGradient id="cb-shade">
        <stop stop-color="var(--shade)" stop-opacity=".59" />
        <stop offset="1" stop-color="var(--shade)" stop-opacity="0" />
      </radialGradient>
      <linearGradient id="cb-dawn" x1=".5" x2=".5" y2="1">
        <stop stop-color="var(--sun)" />
        <stop offset="1" stop-color="var(--haze)" stop-opacity=".1" />
      </linearGradient>
      <path id="cb-gull" d="M0 0Q7 .7 11 5.4Q16 -.3 24 -1Q16 2.4 11.2 9Q6.1 3.2 0 0" />
      <path
        id="cb-glint"
        d="M0 -1C.14 -.23 .23 -.14 1 0C.23 .14 .14 .23 0 1C-.14 .23 -.23 .14 -1 0C-.23 -.14 -.14 -.23 0 -1"
      />
      <path
        id="cb-cloud-shape"
        d="M0 30C24 24 24 15 53 18C76 18 76 -2 110 1C137 3 140 21 164 17C171 16 184 16 204 28Q117 36 0 30Z"
      />
    </defs>
    <path d="M-600 -800H1800V146H-600Z" fill="url(#cb-sky)" />
    <ellipse cx="562" cy="116" rx="333" ry="178" fill="url(#cb-glow)" />
    <circle cx="552" cy="108" r="60" fill="url(#cb-dawn)" />
    <g fill="none" stroke="var(--sun)" stroke-width=".85" opacity=".58">
      <circle cx="552" cy="108" r="72" />
      <circle cx="552" cy="108" r="96" stroke-dasharray="1 7" stroke-linecap="round" />
    </g>
    <g fill="url(#cb-cloud)" class="clouds">
      <use href="#cb-cloud-shape" transform="translate(725 20) scale(1.56 1.05)" />
      <use href="#cb-cloud-shape" transform="translate(276 59) scale(1.31 .8)" />
      <use href="#cb-cloud-shape" transform="translate(444 -60) scale(.73 .6)" />
      <use href="#cb-cloud-shape" transform="translate(729 -110) scale(1.32 .82)" />
      <use href="#cb-cloud-shape" transform="translate(355 -16) scale(.9 .35)" opacity=".45" />
      <use href="#cb-cloud-shape" transform="translate(780 75) scale(.52 .35)" />
    </g>
    <g fill="none" stroke="var(--light)" stroke-width="1" opacity=".68">
      <path d="M249 133C382 52 719 140 1050 -62" />
      <path d="M502 80C664 27 726 98 862 2" stroke-dasharray="3 6" />
    </g>
    <g fill="var(--bird)">
      <use href="#cb-gull" transform="translate(477 64) rotate(-9) scale(.7)" />
      <use href="#cb-gull" transform="translate(501 48) rotate(-13) scale(.96)" />
      <use href="#cb-gull" transform="translate(523 59) rotate(9) scale(.53)" />
      <use href="#cb-gull" transform="translate(865 46) rotate(13) scale(.5)" opacity=".57" />
      <use href="#cb-gull" transform="translate(883 42) rotate(5) scale(.7)" opacity=".72" />
    </g>
    <path
      d="M-20 156L185 90L299 114L335 110L406 84L463 109L500 101L560 133L671 117L770 91L836 107L905 68L958 91L1016 63L1132 147V190H-20Z"
      fill="url(#cb-peak)"
      opacity=".66"
    />
    <path
      d="M-20 144L174 99L364 130L427 100L480 112L555 140L641 119L721 144L858 106L931 78L1071 128V158H-20Z"
      fill="url(#cb-peak)"
    />
    <path d="M679 153L842 112L876 115L964 90L1034 115L1098 95V167H679Z" fill="url(#cb-peak)" />
    <path d="M-600 143Q337 130 634 142T1499 128V862H-600Z" fill="url(#cb-water)" />
    <ellipse cx="547" cy="146" rx="180" ry="18" fill="url(#cb-glow)" />
    <path
      d="M-247 124C66 184 126 106 373 140S655 173 774 154Q1081 109 1260 152V340H-247Z"
      fill="url(#cb-far)"
    />
    <path d="M-158 227Q102 103 356 161T898 168L1360 116V407H-158Z" fill="url(#cb-veil)" opacity=".72" />
    <path
      d="M10 113C97 118 284 88 396 147S682 177 774 152Q959 101 1230 153"
      stroke="var(--light)"
      stroke-width="1.15"
      fill="none"
    />
    <path :d="foam" opacity=".75" fill="var(--light)" />
    <path
      d="M0 128Q160 49 389 135T781 157T1122 140"
      fill="none"
      stroke="var(--light)"
      opacity=".7"
      stroke-width=".9"
    />
    <g transform="translate(0 -4)">
      <ellipse cx="691" cy="189" rx="156" ry="16" fill="url(#cb-shade)" />
      <g fill="var(--light)">
        <path
          d="M415 193Q523 176 655 187Q535 182 415 193M595 196Q740 205 856 174Q784 203 595 196M552 184Q484 180 448 166Q474 180 552 184"
        />
        <path d="M565 199Q648 216 793 194Q680 217 565 199" opacity=".8" />
      </g>
      <path d="M627 188L747 188L790 207L692 228L603 203Z" fill="url(#cb-hull)" opacity=".13" />
    </g>
    <g class="vessel">
      <!-- Pennant, boom, the cut and illuminated back of the two sails. -->
      <path d="M698 20L654 23L666 33L698 29Z" fill="url(#cb-gold)" stroke="#fff7ce" stroke-width=".6" />
      <path d="M666 33L671 25L654 23Z" fill="#ffaf5e" />
      <path d="M698 18L672 154L681 154L700 19Z" fill="url(#cb-foil)" />
      <path d="M700 18L678 149L682 153Z" fill="var(--crest)" opacity=".66" />
      <!-- Origami mainsail -->
      <path d="M694 32L577 133L668 126Z" fill="url(#cb-edge)" />
      <path d="M694 32L616 116L577 133Z" fill="url(#cb-foil)" />
      <path d="M694 32L616 116L666 126Z" fill="url(#cb-sail)" />
      <path d="M577 133L616 116L666 126Z" fill="url(#cb-hull)" />
      <path
        d="M577 133L616 116L694 32L577 133M616 116L666 126"
        stroke="#fff"
        stroke-width=".8"
        fill="none"
        opacity=".72"
      />
      <path d="M705 25Q757 53 784 122L686 136Z" fill="url(#cb-foil)" />
      <path d="M705 25L731 102L686 136Z" fill="url(#cb-shard)" />
      <path d="M705 25L746 91L784 122Q757 53 705 25Z" fill="url(#cb-edge)" opacity=".86" />
      <path d="M731 102L784 122L686 136Z" fill="url(#cb-edge)" />
      <path d="M686 136L731 102L705 25M731 102L784 122" stroke="#fff" stroke-width="1.1" fill="none" />
      <path d="M747 91L705 25L731 102L784 122Z" fill="#fff" opacity=".45" />
      <!-- Bow, rim and folded facets on the hull -->
      <path d="M550 132L649 136L694 144L825 115L747 178L628 186Z" fill="url(#cb-edge)" />
      <path d="M550 132L659 145L685 150L825 115L705 163Z" fill="var(--shade)" />
      <path d="M651 144L701 123L722 139L684 151Z" fill="url(#cb-foil)" />
      <path d="M701 123L684 151L722 139Z" fill="var(--beam)" />
      <path d="M551 132L696 150L628 186Z" fill="url(#cb-sail)" />
      <path d="M578 150L628 186L696 150L636 163Z" fill="url(#cb-hull)" />
      <path d="M628 186L696 150L825 115L747 178Z" fill="url(#cb-foil)" />
      <path d="M628 186L696 150L747 178Z" fill="url(#cb-edge)" />
      <path d="M747 178L766 146L825 115Z" fill="url(#cb-edge)" />
      <path d="M696 150L766 146L747 178Z" fill="url(#cb-shard)" />
      <path
        d="M550 132L696 150L825 115M628 186L696 150L747 178M696 150L766 146L825 115"
        fill="none"
        stroke="#fff"
        stroke-width="1.35"
        stroke-linecap="round"
      />
      <path d="M628 186L747 178L734 184L658 189Z" fill="var(--keel)" opacity=".55" />
    </g>
    <path d="M303 201Q418 129 591 181T1022 133L1362 197V333H231Z" fill="url(#cb-far)" opacity=".58" />
    <path
      d="M204 169Q379 129 518 172C789 262 884 81 1174 92V401H204Z"
      fill="url(#cb-veil)"
      opacity=".61"
    />
    <path
      d="M-95 118C236 202 369 121 557 176C824 252 916 89 1197 95"
      stroke="var(--light)"
      fill="none"
      stroke-width="1.9"
    />
    <path d="M131 290Q451 185 570 202Q779 224 993 158T1442 218V660H131Z" fill="url(#cb-water)" />
    <path
      d="M68 111C249 124 255 209 581 216Q835 222 961 151T1290 70"
      fill="none"
      stroke="var(--light)"
      stroke-width="1.25"
    />
    <g v-if="wide">
      <path
        d="M142 225C347 113 492 200 652 224S1071 293 1350 125V601H142Z"
        fill="url(#cb-veil)"
        opacity=".76"
      />
      <path d="M246 410Q500 236 643 245T1250 135V600H246Z" fill="url(#cb-far)" />
      <path d="M-54 268C307 99 488 250 711 295S1130 252 1381 295V618H-54Z" fill="url(#cb-water)" />
      <g fill="none" stroke="var(--light)" stroke-width=".85">
        <path d="M-161 286Q242 117 480 234T983 290T1539 238" />
        <path d="M278 390Q501 290 667 288T1250 135" opacity=".76" />
        <path d="M41 222Q343 114 545 220T1080 219" stroke-dasharray="1 5" stroke-linecap="round" />
        <path d="M374 260Q547 255 723 324T1159 340" opacity=".71" />
      </g>
      <path :d="foam" transform="translate(25 128)" fill="var(--light)" opacity=".64" />
    </g>
    <g fill="#fff">
      <use
        v-for="([x, y, s], i) in glints"
        :key="i"
        href="#cb-glint"
        :transform="`translate(${x} ${y}) scale(${s})`"
      />
    </g>
  </svg>
</template>
<style scoped>
.seascape {
  --zenith: #adcafe;
  --sky: #cae1ff;
  --haze: #f5faff;
  --light: #fff;
  --sun: #fffbe9;
  --peak: #719de9;
  --swell: #b4d7ff;
  --surf: #72abf7;
  --tint: #87b5ff;
  --horizon: #d7e7ff;
  --beam: #9dd2ff;
  --crest: #3975ff;
  --keel: #244be1;
  --shade: #2134af;
  --pearl: #ddecff;
  --bird: #5583d0;
  display: block;
  pointer-events: none;
  user-select: none;
}
[data-tone='tide'] .seascape {
  --zenith: #95d7d9;
  --sky: #c1efee;
  --haze: #effdfa;
  --peak: #69b2b5;
  --swell: #9bdbd6;
  --surf: #73cec6;
  --tint: #6fcdc6;
  --horizon: #b5e7de;
  --beam: #84efe4;
  --crest: #05a69e;
  --keel: #007172;
  --shade: #084d65;
  --pearl: #d4f9f9;
  --bird: #2a838b;
}
[data-tone='pine'] .seascape {
  --zenith: #afd8d9;
  --sky: #c8eee4;
  --haze: #f1fcf2;
  --peak: #74b2a7;
  --swell: #9ad5c4;
  --surf: #5fc696;
  --tint: #79c6a6;
  --horizon: #d3efdc;
  --beam: #89efc0;
  --crest: #11a982;
  --keel: #167063;
  --shade: #074933;
  --pearl: #dbfaed;
  --bird: #438476;
}
[data-tone='iris'] .seascape {
  --zenith: #c5b7f8;
  --sky: #e1d2ff;
  --haze: #faf3ff;
  --peak: #a380eb;
  --swell: #d3bbfe;
  --surf: #b68cf8;
  --tint: #c29bff;
  --horizon: #e6d6ff;
  --beam: #e1baff;
  --crest: #9651f6;
  --keel: #663acc;
  --shade: #363098;
  --pearl: #e9dcff;
  --bird: #885bd3;
}
.dark .seascape {
  --zenith: var(--mast);
  --sky: color-mix(in srgb, var(--crest) 39%, var(--mast));
  --haze: color-mix(in srgb, var(--crest) 56%, var(--sky));
  --peak: var(--mast);
  --light: color-mix(in srgb, var(--beam) 76%, var(--sky));
  --swell: color-mix(in srgb, var(--mast) 72%, var(--crest));
  --surf: var(--mast);
  --horizon: var(--mast);
  --tint: var(--sky);
  --bird: var(--beam);
  --sun: #ffeabc;
}
.dark .clouds {
  opacity: 0.22;
}
@media (prefers-reduced-motion: no-preference) {
  .vessel {
    animation: drift 7s ease-in-out infinite;
  }
  @keyframes drift {
    0%,
    100% {
      transform: translateY(1px);
    }
    50% {
      transform: translateY(-3px);
    }
  }
}
</style>
