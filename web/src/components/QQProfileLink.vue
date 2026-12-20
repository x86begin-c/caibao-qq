<script setup lang="ts">
import { computed } from 'vue'
import { ArrowUpRight } from 'lucide-vue-next'

const props = defineProps<{ qq: string }>()
// This is a user-initiated, local app navigation only. Do not mark a request as sent.
const href = computed(() => {
  if (!/^[1-9]\d{4,9}$/.test(props.qq) || Number(props.qq) > 0xffffffff) return ''
  const scheme = /iPhone|iPad|iPod/i.test(navigator.userAgent) ? 'mqq' : 'mqqapi'
  return (
    scheme +
    '://card/show_pslcard?src_type=internal&version=1&uin=' +
    props.qq +
    '&card_type=person&source=sharecard'
  )
})
</script>

<template>
  <a v-if="href" :href="href" class="text-link" rel="noreferrer" referrerpolicy="no-referrer">
    打开 QQ 名片
    <ArrowUpRight :size="14" />
  </a>
</template>
