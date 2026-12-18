// An installed console must never cache customer data or replay a write while offline.
self.addEventListener('fetch', (event) => {
  const request = event.request
  const url = new URL(request.url)
  if (
    request.method !== 'GET' ||
    request.mode !== 'navigate' ||
    url.origin !== self.location.origin ||
    url.pathname !== '/'
  )
    return
  event.respondWith(
    fetch(request).catch(
      () =>
        new Response(
          '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>云桥 · 连接中断</title><style>body{display:grid;place-items:center;height:95vh;margin:0;background:#f2f7f8;color:#173e47;font:16px system-ui}main{padding:24px;max-width:350px}p{line-height:1.8;color:#466775}a{display:inline-block;margin-top:10px;background:#00877c;color:white;padding:13px 22px;border-radius:12px;text-decoration:none}</style><main><h1>暂时无法连接云桥</h1><p>请检查网络和后台服务。重新连接后，先核对发送记录，再决定是否重试。</p><a href="/">重新连接</a></main></html>',
          {
            status: 503,
            headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' },
          },
        ),
    ),
  )
})
