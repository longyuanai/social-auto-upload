// 后端访问令牌。对应 conf.py 里的 API_TOKEN。
// 优先取用户在界面里存的 localStorage，其次取构建期注入的 VITE_API_TOKEN。
export function getApiToken() {
  try {
    return localStorage.getItem('token') || import.meta.env.VITE_API_TOKEN || ''
  } catch (e) {
    return import.meta.env.VITE_API_TOKEN || ''
  }
}

// EventSource / <img src> / <a href> 这类请求没法带自定义头，只能把令牌拼进查询串。
export function withToken(url) {
  const token = getApiToken()
  if (!token) return url
  return `${url}${url.includes('?') ? '&' : '?'}token=${encodeURIComponent(token)}`
}
