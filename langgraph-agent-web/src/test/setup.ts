import '@testing-library/jest-dom/vitest'

// React Flow 在 jsdom 下需要 ResizeObserver / DOMMatrix 等浏览器 API 的最小桩
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
if (!('ResizeObserver' in globalThis)) {
  ;(globalThis as unknown as Record<string, unknown>).ResizeObserver = ResizeObserverStub
}
if (!('DOMMatrixReadOnly' in globalThis)) {
  ;(globalThis as unknown as Record<string, unknown>).DOMMatrixReadOnly = class {
    m22 = 1
  }
}
