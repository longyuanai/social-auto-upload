import { http } from '@/utils/request'
import { withToken } from '@/utils/token'

const apiBase = () => import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:5409'

// 素材管理API
export const materialApi = {
  // 获取所有素材
  getAllMaterials: () => {
    return http.get('/getFiles')
  },
  
  // 上传素材
  uploadMaterial: (formData, onUploadProgress) => {
    // 使用http.upload方法，它已经配置了正确的Content-Type
    return http.upload('/uploadSave', formData, onUploadProgress)
  },
  
  // 删除素材（POST：GET 可被 <img src> 触发，构成 CSRF）
  deleteMaterial: (id) => {
    return http.post('/deleteFile', { id })
  },

  // 下载素材（<a href> 带不了请求头，令牌走查询串）
  downloadMaterial: (filePath) => {
    return withToken(`${apiBase()}/download/${encodeURIComponent(filePath)}`)
  },

  // 获取素材预览URL（<img src> 同理）
  getMaterialPreviewUrl: (filename) => {
    return withToken(`${apiBase()}/getFile?filename=${encodeURIComponent(filename)}`)
  }
}