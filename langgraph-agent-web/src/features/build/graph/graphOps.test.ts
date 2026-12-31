import { describe, expect, it } from 'vitest'

import type { AgentSpecDoc } from '../../../shared/api/types'
import { addNormalEdge, removeEdgeAt, removeNodeById, setEdgeDefault, setEntryNode, updateEdgeWhen } from './graphOps'
import { parseFlowEdgeId, specToFlow } from './graphModel'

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
