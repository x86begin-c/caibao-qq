import { createApp } from 'vue'
import { ElLoading, provideGlobalConfig } from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
import 'element-plus/theme-chalk/dark/css-vars.css'
import './style.css'
import './styles/controls.css'
import './styles/shell.css'
import './platform'
import App from './App.vue'
import { router } from './router'
import Empty from './components/Empty.vue'
import Heading from './components/Heading.vue'
import Badge from './components/Badge.vue'
import Pager from './components/Pager.vue'
import Face from './components/Face.vue'
const app = createApp(App)
provideGlobalConfig({ locale: zhCn }, app, true)
app.use(ElLoading)
app.use(router)
app
  .component('Empty', Empty)
  .component('Heading', Heading)
  .component('Badge', Badge)
  .component('Pager', Pager)
  .component('Face', Face)
app.config.errorHandler = (e) => {
  if (e instanceof Error && e.name === 'Error') console.warn(e.message)
  else console.error(e)
}
app.mount('#app')
