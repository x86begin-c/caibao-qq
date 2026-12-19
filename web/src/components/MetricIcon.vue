<script setup lang="ts">
import { useId } from 'vue'
defineProps<{ kind: string }>()
const id = useId()
const paint = (part: string) => 'url(#' + id + part + ')'
</script>
<template>
  <svg class="metric-art" :class="kind" viewBox="0 0 96 90" aria-hidden="true" focusable="false">
    <defs>
      <linearGradient :id="id + 'surface'" x1="0" y1=".14" x2=".86" y2=".95">
        <stop stop-color="var(--light)" />
        <stop offset=".63" stop-color="var(--mid)" />
        <stop offset="1" stop-color="var(--deep)" />
      </linearGradient>
      <linearGradient :id="id + 'rim'" x1=".14" x2=".86" y2="1">
        <stop stop-color="#fff" />
        <stop offset=".37" stop-color="var(--light)" />
        <stop offset="1" stop-color="var(--mid)" />
      </linearGradient>
      <linearGradient :id="id + 'glass'" x1=".27" x2=".75" y2="1">
        <stop stop-color="#fff" stop-opacity=".95" />
        <stop offset="1" stop-color="var(--light)" stop-opacity=".62" />
      </linearGradient>
      <radialGradient :id="id + 'shadow'">
        <stop stop-color="var(--mid)" stop-opacity=".37" />
        <stop offset="1" stop-color="var(--mid)" stop-opacity="0" />
      </radialGradient>
      <radialGradient :id="id + 'orb'" cx=".34" cy=".17" r=".91">
        <stop stop-color="var(--light)" />
        <stop offset=".65" stop-color="var(--mid)" />
        <stop offset="1" stop-color="var(--deep)" />
      </radialGradient>
      <linearGradient :id="id + 'ok'" x2=".4" y2="1">
        <stop stop-color="#77ffdc" />
        <stop offset="1" stop-color="#00c49f" />
      </linearGradient>
    </defs>
    <ellipse cx="47" cy="78" rx="41" ry="9.4" :fill="paint('shadow')" />
    <g v-if="kind === 'online'">
      <path d="M37 52H55L58 68L68 70V74L34 78L26 75V72L35 69Z" :fill="paint('rim')" />
      <path d="M43 56L56 54L58 68L68 70L37 74L26 72L40 70Z" :fill="paint('surface')" />
      <path d="M14 20L66 10Q71 9 76 11L82 15L21 64L14 61Q9 59 9 54V27Q9 22 14 20" :fill="paint('rim')" />
      <path d="M13 23L22 26L21 64L14 61Q9 59 9 54V27Q9 24 13 23" fill="var(--deep)" opacity=".57" />
      <path
        d="M22 23L74 13Q83 12 83 20V50Q83 57 75 58L23 65Q16 66 16 59V31Q16 25 22 23"
        :fill="paint('surface')"
        stroke="var(--light)"
      />
      <path
        d="M24 27L73 18Q78 17 78 22V48Q78 52 74 53L24 60Q21 60 21 56V32Q21 28 24 27"
        :fill="paint('glass')"
        stroke="#fff"
        opacity=".62"
      />
      <path d="M78 22L32 58L71 53Q78 52 78 48" fill="var(--deep)" opacity=".23" />
      <path
        d="M30 46L39 44L46 34L53 47L58 39L67 37"
        stroke="white"
        stroke-width="3.5"
        stroke-linecap="round"
        stroke-linejoin="round"
        fill="none"
      />
      <circle cx="74" cy="61" r="13.7" :fill="paint('ok')" stroke="#e8fff9" stroke-width="2.5" />
      <path
        d="M68 61L72 65L80 56.5"
        fill="none"
        stroke="#fff"
        stroke-width="3"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
    </g>
    <g v-else-if="kind === 'friends'">
      <path
        d="M23 18L63 9Q68 8 72 11L78 17V68L30 79L20 74Q16 72 16 67V28Q16 20 23 18"
        :fill="paint('rim')"
      />
      <path d="M22 21L64 12Q69 11 72 14L77 17L29 28Z" fill="white" opacity=".92" />
      <path d="M19 23L31 26L30 79L20 74Q16 72 16 67V28Q16 24 19 23" fill="var(--deep)" opacity=".64" />
      <path
        d="M32 25L70 16Q79 14 79 23V62Q79 70 71 71L34 79Q26 81 26 72V33Q26 27 32 25"
        :fill="paint('surface')"
        stroke="var(--light)"
      />
      <path d="M33 28L70 19Q76 18 76 24V30L31 58V33Q31 29 33 28" fill="white" opacity=".17" />
      <g transform="matrix(1 -.198 0 1 0 9)">
        <circle cx="53" cy="41" r="8.8" fill="#fff" />
        <path d="M39 61Q39 52 53 52Q67 52 67 61Q67 64 63 64H43Q39 64 39 61" fill="#fff" />
        <path d="M19 32H30M19 47H30M19 62H30" stroke="white" stroke-width="4" stroke-linecap="round" />
      </g>
    </g>
    <g v-else-if="kind === 'groups'">
      <circle cx="65" cy="33.5" r="13.8" :fill="paint('rim')" />
      <path
        d="M45 67Q41 49 62 47Q85 45 89 60Q91 69 85 70L55 74Q46 75 45 67"
        :fill="paint('rim')"
        stroke="var(--light)"
      />
      <path
        d="M10 67Q10 48 34 46Q58 44 63 62Q65 71 55 73L23 78Q10 79 10 67Z"
        fill="var(--deep)"
        opacity=".8"
      />
      <path
        d="M14 67C14 55 22 48 37 46C56 44 66 53 66 65Q66 72 58 74L25 78Q14 80 14 67Z"
        :fill="paint('surface')"
        stroke="var(--light)"
      />
      <path d="M14 68Q17 46 43 47C43 47 21 50 18 76Q14 74 14 68Z" fill="white" opacity=".24" />
      <circle cx="38" cy="26" r="16.8" :fill="paint('orb')" stroke="var(--light)" stroke-width=".65" />
      <path
        d="M30 16Q34 12 40 13"
        fill="none"
        stroke="white"
        stroke-width="2.4"
        opacity=".55"
        stroke-linecap="round"
      />
    </g>
    <g v-else stroke-linejoin="round" stroke-width="2">
      <path d="M8 33L87 11L65 74L44 54L31 65L30 45Z" fill="var(--deep)" stroke="var(--deep)" />
      <path d="M31 65L36 45L87 11L42 54Z" :fill="paint('surface')" stroke="var(--mid)" />
      <path d="M8 33L87 11L30 45Z" :fill="paint('rim')" stroke="var(--light)" />
      <path d="M30 45L87 11L39 49L31 65Z" fill="var(--light)" stroke="var(--light)" />
      <path d="M39 49L87 11L65 74Z" :fill="paint('surface')" stroke="var(--mid)" />
      <path d="M8 33L87 11L39 49" fill="none" stroke="#fff4df" stroke-width="1.65" />
    </g>
  </svg>
</template>
<style scoped>
.metric-art {
  --light: #acddff;
  --mid: #5e96ff;
  --deep: #3762ec;
  display: block;
  overflow: visible;
}
.friends {
  --light: #a0f8e0;
  --mid: #38ceb2;
  --deep: #039788;
}
.groups {
  --light: #e1caff;
  --mid: #ae88ff;
  --deep: #8254e2;
}
.sent {
  --light: #ffdc97;
  --mid: #ffa947;
  --deep: #ff8427;
}
.dark .metric-art {
  filter: saturate(0.95) brightness(0.95);
}
</style>
