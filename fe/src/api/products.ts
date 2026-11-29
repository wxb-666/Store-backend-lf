export interface ProductTag {
  tag_id: number
  tag_name: string
}

export interface ProductListItem {
  product_id: number
  domain: string
  product_spu: string
  product_name: string
  product_slug: string | null
  product_price: string
  currency_code: string
  product_stock: number
  is_listed: number
  product_image: string | null
  tags: ProductTag[]
}

interface ProductListResponse {
  code: number
  message: string
  data: {
    total: number
    page: number
    page_size: number
    items: ProductListItem[]
  }
}

export interface ProductListParams {
  page: number
  pageSize: number
  query?: string
  domain?: string
  minPrice?: string
  maxPrice?: string
  tagId?: number
  isListed?: 0 | 1
}

export async function fetchProducts(params: ProductListParams, signal?: AbortSignal) {
  const search = new URLSearchParams({
    page: String(params.page),
    page_size: String(params.pageSize),
  })

  if (params.query) search.set('q', params.query)
  if (params.domain) search.set('domain', params.domain)
  if (params.minPrice) search.set('min_price', params.minPrice)
  if (params.maxPrice) search.set('max_price', params.maxPrice)
  if (params.tagId !== undefined) search.set('tag_id', String(params.tagId))
  if (params.isListed !== undefined) search.set('is_listed', String(params.isListed))

  const response = await fetch(`/api/v1/products?${search.toString()}`, { signal })
  if (!response.ok) throw new Error(`Unable to load products (${response.status})`)

  const result = await response.json() as ProductListResponse
  if (result.code !== 200) throw new Error(result.message || 'Unable to load products')
  return result.data
}
