import { describe, expect, it } from 'vitest'

import type { AgentSpecDoc } from '../../../shared/api/types'
import { addNormalEdge, reconnectEdge, removeEdgeAt, removeNodeById, setEdgeDefault, setEntryNode, updateEdgeSource, updateEdgeTarget, updateEdgeType, updateEdgeWhen, updateEntryEdgeType } from './graphOps'
import { normalizeFlowEdgeType, parseFlowEdgeId, specToFlow } from './graphModel'

function baseSpec(): AgentSpecDoc {
  return {
    graph: {
      entry: 'a',
      nodes: [
        { id: 'a', type: 'router', title: 'A' },
        { id: 'b', type: 'agent', title: 'B' },
        { id: 'c', type: 'end', title: 'C' },
      ],
      edges: [
        { from: 'a', to: [{ when: "intent == 'b'", to: 'b' }], default: 'c' },
        { from: 'b', to: 'c' },
      ],
    },
  }
}

describe('graphOps 画布操作（AC-P2-12）', () => {
  it('设置入口 / 添加普通边（去重、校验节点存在）', () => {
    const spec = baseSpec()
    setEntryNode(spec, 'b')
    expect(spec.graph?.entry).toBe('b')
    setEntryNode(spec, 'ghost')
    expect(spec.graph?.entry).toBe('b')
    expect(addNormalEdge(spec, 'a', 'c')).toBe(true)
    expect(addNormalEdge(spec, 'a', 'c')).toBe(false)
    expect(addNormalEdge(spec, 'a', 'ghost')).toBe(false)
    expect(spec.graph?.edges).toHaveLength(3)
  })

  it('编辑条件 when / 默认分支 / 删除分支与边 / 删除节点级联清理边', () => {
    const spec = baseSpec()
    updateEdgeWhen(spec, 0, 0, "intent == 'x'")
    const branches = spec.graph?.edges?.[0]?.to as Array<{ when?: string }> | undefined
    expect(branches?.[0]?.when).toBe("intent == 'x'")
    updateEdgeWhen(spec, 1, null, 'state.flag == true')
    expect(spec.graph?.edges?.[1]?.when).toBe('state.flag == true')
    setEdgeDefault(spec, 0, 'b')
    expect(spec.graph?.edges?.[0]?.default).toBe('b')
    // 分支删空后整条边被移除（剩下 b->c）
    removeEdgeAt(spec, 0, 0)
    expect(spec.graph?.edges).toHaveLength(1)
    expect(spec.graph?.edges?.[0]?.from).toBe('b')
    removeNodeById(spec, 'b')
    expect(spec.graph?.nodes?.map((n) => n.id)).toEqual(['a', 'c'])
    expect(spec.graph?.edges ?? []).toHaveLength(0)
  })

  it('flow edge id 可反解为 spec edge/branch 下标', () => {
    expect(parseFlowEdgeId('ge:2:b:1')).toEqual({ edgeIndex: 2, branchIndex: 1 })
    expect(parseFlowEdgeId('ge:0:s')).toEqual({ edgeIndex: 0, branchIndex: null })
    expect(parseFlowEdgeId('e:__start__:a')).toBeNull()
    expect(parseFlowEdgeId('ge:1:b:default')).toEqual({ edgeIndex: 1, branchIndex: null, isDefault: true })
    const edges = baseSpec().graph!.edges!.map((e) => ({
      from: e.from,
      to: typeof e.to === 'string' ? e.to : Array.isArray(e.to) ? e.to.map((b) => ({ when: b.when, to: b.to ?? '' })) : undefined,
      when: e.when,
      default: e.default,
    }))
    const flow = specToFlow({ graph: { entry: 'a', nodes: [{ id: 'a', type: 'router' }], edges } })
    const ids = flow.edges.map((e) => e.id)
    expect(ids).toContain('ge:0:b:0')
    expect(ids).toContain('ge:1:s')
  })
})


describe('graphOps 边类型/端点/重连（AC-P2-14）', () => {
  it('AC-P2-14: 支持修改线条类型、起点/目标节点与拖拽重连', () => {
    const spec = baseSpec()
    updateEdgeType(spec, 1, 'straight')
    expect(spec.graph?.edges?.[1]?.type).toBe('straight')
    updateEdgeType(spec, 1, 'smoothstep')
    expect(spec.graph?.edges?.[1]?.type).toBe('smoothstep')
    updateEdgeType(spec, 1, 'bezier')
    expect(spec.graph?.edges?.[1]?.type).toBeUndefined()

    updateEntryEdgeType(spec, 'straight')
    expect(spec.graph?.entry_edge_type).toBe('straight')
    updateEntryEdgeType(spec, 'bezier')
    expect(spec.graph?.entry_edge_type).toBeUndefined()
    expect(normalizeFlowEdgeType(undefined)).toBe('bezier')
    expect(normalizeFlowEdgeType('default')).toBe('bezier')

    updateEdgeTarget(spec, 0, 0, 'a')
    const branches = (spec.graph?.edges?.[0]?.to as Array<{ to?: string }> | undefined) ?? []
    expect(branches[0]?.to).toBe('a')
    updateEdgeTarget(spec, 0, null, 'b', true)
    expect(spec.graph?.edges?.[0]?.default).toBe('b')

    updateEdgeSource(spec, 1, 'a')
    expect(spec.graph?.edges?.[1]?.from).toBe('a')
    expect(reconnectEdge(spec, 1, null, 'b', 'a')).toBe(true)
    expect(spec.graph?.edges?.[1]).toMatchObject({ from: 'b', to: 'a' })
    expect(reconnectEdge(spec, 1, null, 'b', 'ghost')).toBe(false)
  })
})
