import { apiGet } from '../../shared/api/client'
import type { SupportedModel } from '../../shared/api/types'

export const listSupportedModels = () => apiGet<{ models: SupportedModel[] }>('/platform/models')
