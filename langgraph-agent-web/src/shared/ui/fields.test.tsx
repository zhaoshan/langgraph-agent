import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { F } from './fields'

describe('F 表单项', () => {
  it('AC-P2-12: 只展示标题，说明信息收敛到标题右侧问号 tips 中', () => {
    render(
      <F label="模型" hint="引用 models 键名" tip="llm / agent 节点使用">
        <input aria-label="model-input" />
      </F>,
    )
    expect(screen.getByText('模型')).toBeInTheDocument()
    expect(screen.queryByText('引用 models 键名')).not.toBeInTheDocument()
    expect(screen.queryByText('llm / agent 节点使用')).not.toBeInTheDocument()

    const trigger = screen.getByTestId('field-tip-模型')
    expect(trigger).toHaveTextContent('?')
    fireEvent.mouseEnter(trigger)
    const tooltip = screen.getByRole('tooltip')
    expect(tooltip).toHaveTextContent('引用 models 键名')
    expect(tooltip).toHaveTextContent('llm / agent 节点使用')
    fireEvent.mouseLeave(trigger)
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument()

    // 触屏/键盘可达：点击固定展开，Escape 关闭
    fireEvent.click(trigger)
    expect(screen.getByRole('tooltip')).toBeInTheDocument()
    fireEvent.keyDown(trigger, { key: 'Escape' })
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument()
  })

  it('无说明信息时不渲染问号', () => {
    const { container } = render(<F label="标题" labelExtra={<span>extra-meta</span>}><input /></F>)
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
    // labelExtra 与标题在同一行（label 之后）
    const label = screen.getByText('标题')
    expect(label.parentElement).toContainElement(screen.getByText('extra-meta'))
    expect(container.querySelector('label')).toHaveTextContent('标题')
  })
})
