// 后端地址与访问令牌的唯一来源。
//
// 这里集中定义是有原因的：同一段
// `import.meta.env.VITE_API_BASE_URL || 'http://localhost:5409'`
// 曾散落在 5 个文件里，Dockerfile 用 sed 逐个替换，新增的 PublishCenter.vue
// 漏改后容器里的发布中心一直打向 localhost:5409。

// 注意用 ?? 而不是 ||：空串表示"走同源相对路径"，不能被回退成 localhost。
export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:5409'

// 后端访问令牌，对应 conf.py 的 API_TOKEN。
// 优先取界面里存的 localStorage，其次取构建期注入的 VITE_API_TOKEN。
export function getApiToken() {
  try {
    return localStorage.getItem('token') || import.meta.env.VITE_API_TOKEN || ''
  } catch (e) {
    return import.meta.env.VITE_API_TOKEN || ''
  }
}

// EventSource / <img src> / <a href> 这类请求带不了自定义头，令牌只能拼进查询串。
export function withToken(url) {
  const token = getApiToken()
  if (!token) return url
  return `${url}${url.includes('?') ? '&' : '?'}token=${encodeURIComponent(token)}`
}
