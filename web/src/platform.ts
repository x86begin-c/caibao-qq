import { ref, shallowRef } from 'vue'

interface InstallEvent extends Event {
  prompt(): Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>
}

export const invitation = shallowRef<InstallEvent>()
const standaloneMode = window.matchMedia('(display-mode: standalone)')
export const installed = ref(
  standaloneMode.matches || !!(navigator as Navigator & { standalone?: boolean }).standalone,
)
standaloneMode.addEventListener('change', (e) => {
  installed.value = e.matches
})
window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault()
  invitation.value = e as InstallEvent
})
window.addEventListener('appinstalled', () => {
  invitation.value = undefined
  installed.value = true
})
export async function install() {
  const prompt = invitation.value
  if (!prompt) return
  invitation.value = undefined
  await prompt.prompt()
  await prompt.userChoice
}

if (import.meta.env.PROD && window.isSecureContext && 'serviceWorker' in navigator) {
  window.addEventListener(
    'load',
    () => {
      navigator.serviceWorker.register('/sw.js', { scope: '/', updateViaCache: 'none' }).catch(() => {
        console.warn('当前浏览器未启用桌面安装支持，仍可在线访问。')
      })
    },
    { once: true },
  )
}
