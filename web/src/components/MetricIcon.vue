<script setup lang="ts">
import { useId } from 'vue'
defineProps<{ kind: string }>()
const id = useId()
</script>
<template>
  <svg :class="['metric-art', kind]" viewBox="0 0 80 80" fill="none" aria-hidden="true">
    <defs>
      <linearGradient :id="id + 'a'" x1=".25" x2=".7" y1="0" y2="1">
        <stop stop-color="var(--hi)" />
        <stop offset="1" stop-color="var(--lo)" />
      </linearGradient>
      <linearGradient :id="id + 'b'" x1=".3" x2=".8" y1="0" y2="1">
        <stop stop-color="var(--ice)" />
        <stop offset="1" stop-color="var(--hi)" />
      </linearGradient>
      <linearGradient :id="id + 'c'" x1=".1" x2=".8" y1="0" y2="1">
        <stop stop-color="white" />
        <stop offset="1" stop-color="var(--ice)" />
      </linearGradient>
    </defs>
    <g v-if="kind === 'online'" transform="rotate(-9 40 40)">
      <rect x="17" y="9" width="49" height="60" rx="15" :fill="'url(#' + id + 'b)'" />
      <rect x="11" y="12" width="50" height="58" rx="15" :fill="'url(#' + id + 'a)'" />
      <circle cx="36" cy="32" r="9" :fill="'url(#' + id + 'c)'" />
      <path d="M20 55a16 12 0 0 1 32 0q0 3-4 3H24q-4 0-4-3Z" :fill="'url(#' + id + 'c)'" />
      <circle cx="59" cy="59" r="11.5" fill="#20c793" stroke="var(--card)" stroke-width="4" />
    </g>
    <g v-else-if="kind === 'friends'" transform="rotate(10 40 40)">
      <path
        d="M20 13Q20 9 29 8L56 6Q65 6 65 16V56Q65 64 56 65L30 69Q20 69 20 60Z"
        :fill="'url(#' + id + 'b)'"
      />
      <rect x="14" y="13" width="47" height="57" rx="12" :fill="'url(#' + id + 'a)'" />
      <path
        d="M11 28H19M11 41H19M11 54H19"
        stroke="var(--ice)"
        stroke-width="5"
        stroke-linecap="round"
      />
      <circle cx="40" cy="34" r="8" :fill="'url(#' + id + 'c)'" />
      <path d="M27 54a13 10 0 0 1 26 0q0 2-3 2H30q-3 0-3-2Z" :fill="'url(#' + id + 'c)'" />
    </g>
    <g v-else-if="kind === 'groups'">
      <g :fill="'url(#' + id + 'b)'">
        <circle cx="53" cy="23" r="12" />
        <path d="M33 56a21 18 0 0 1 42 0q0 4-5 4H38q-5 0-5-4Z" />
      </g>
      <circle cx="31" cy="27" r="15" :fill="'url(#' + id + 'a)'" />
      <path d="M6 64a25 20 0 0 1 50 0q0 5-6 5H12q-6 0-6-5Z" :fill="'url(#' + id + 'a)'" />
      <path d="M24 52Q31 60 38 52" stroke="var(--ice)" stroke-linecap="round" stroke-width="4" />
    </g>
    <g v-else transform="rotate(8 40 40)">
      <path d="M31 47L34 67Q35 70 39 66L49 57 66 16Z" fill="var(--lo)" />
      <path
        d="M9 38Q5 35 11 32L66 8Q73 6 71 13L59 66Q58 71 53 68L35 51 32 46Z"
        :fill="'url(#' + id + 'a)'"
      />
      <path d="M9 38Q5 35 11 32L66 8Q71 6 71 11L32 46Z" :fill="'url(#' + id + 'b)'" />
      <path d="M29 45L60 18Q62 17 61 20L38 50 35 66Z" :fill="'url(#' + id + 'c)'" />
    </g>
  </svg>
</template>
<style scoped>
.metric-art {
  --hi: #7ba8ff;
  --lo: #335eee;
  --ice: #d3e6ff;
  filter: drop-shadow(1px 6px 7px color-mix(in srgb, var(--lo) 17%, transparent));
}
.friends {
  --hi: #b397ff;
  --lo: #784cea;
  --ice: #e4daff;
}
.groups {
  --hi: #5ee1d3;
  --lo: #099e99;
  --ice: #c7fff4;
}
.sent {
  --hi: #ffc26b;
  --lo: #ef8038;
  --ice: #fff2d6;
}
</style>
