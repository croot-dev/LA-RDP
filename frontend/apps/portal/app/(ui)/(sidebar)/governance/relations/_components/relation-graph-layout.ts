import type { RelationEdge, RelationNode } from "@/lib/api/governance-relations";

interface Point {
  x: number;
  y: number;
}
const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5));

/** 입력 순서가 달라도 같은 ID의 초기 배치를 유지한다. */
function phase(id: string) {
  let hash = 2166136261;
  for (let index = 0; index < id.length; index += 1)
    hash = Math.imul(hash ^ id.charCodeAt(index), 16777619);
  return ((hash >>> 0) / 4294967296) * Math.PI * 2;
}

/** 그래프 구조와 모션 설정으로 좌표를 만든다. 화면 크기·색상 변경에서는 재사용한다. */
export function createRelationGraphLayout(
  nodes: readonly RelationNode[],
  edges: readonly RelationEdge[],
  reducedMotion = false,
) {
  const nodeIds = new Set(nodes.map((node) => node.id));
  const validEdges = edges.filter((edge) => nodeIds.has(edge.source) && nodeIds.has(edge.target));
  const adjacent = new Map(nodes.map((node) => [node.id, new Set<string>()]));
  validEdges.forEach(({ source, target }) => {
    adjacent.get(source)!.add(target);
    adjacent.get(target)!.add(source);
  });
  const ids = [...adjacent.keys()].sort();
  const visited = new Set<string>();
  const components: string[][] = [];
  for (const id of ids) {
    if (visited.has(id)) continue;
    const component = [id];
    visited.add(id);
    for (let index = 0; index < component.length; index += 1) {
      for (const neighbor of [...adjacent.get(component[index])!].sort()) {
        if (!visited.has(neighbor)) {
          visited.add(neighbor);
          component.push(neighbor);
        }
      }
    }
    component.sort((a, b) => adjacent.get(b)!.size - adjacent.get(a)!.size || a.localeCompare(b));
    components.push(component);
  }
  components.sort((a, b) => b.length - a.length || a[0].localeCompare(b[0]));
  const positions = new Map<string, Point>();
  const centers = new Map<string, Point>();
  components.forEach((component, componentIndex) => {
    const radius = componentIndex === 0 ? 0 : 110 * Math.sqrt(componentIndex);
    const center = {
      x: Math.cos(componentIndex * GOLDEN_ANGLE) * radius,
      y: Math.sin(componentIndex * GOLDEN_ANGLE) * radius,
    };
    component.forEach((id, index) => {
      const distance = index === 0 ? 0 : 48 * Math.sqrt(index);
      const angle = index * GOLDEN_ANGLE + phase(component[0]);
      positions.set(id, {
        x: center.x + Math.cos(angle) * distance,
        y: center.y + Math.sin(angle) * distance,
      });
      centers.set(id, center);
    });
  });
  // 동적인 배치는 ECharts force가 담당한다. 정적인 화면에서만 사전 정돈한다.
  for (let tick = 0; tick < (reducedMotion ? 36 : 0); tick += 1) {
    const forces = new Map(ids.map((id) => [id, { x: 0, y: 0 }]));
    for (let index = 0; index < ids.length; index += 1) {
      const id = ids[index];
      const point = positions.get(id)!;
      for (let otherIndex = index + 1; otherIndex < ids.length; otherIndex += 1) {
        const otherId = ids[otherIndex];
        const other = positions.get(otherId)!;
        const dx = point.x - other.x;
        const dy = point.y - other.y;
        const distance = Math.max(1, Math.hypot(dx, dy));
        const strength = 2600 / (distance * distance);
        const fx = (dx / distance) * strength;
        const fy = (dy / distance) * strength;
        forces.get(id)!.x += fx;
        forces.get(id)!.y += fy;
        forces.get(otherId)!.x -= fx;
        forces.get(otherId)!.y -= fy;
      }
    }
    validEdges.forEach(({ source, target }) => {
      if (source === target) return;
      const from = positions.get(source)!;
      const to = positions.get(target)!;
      const dx = to.x - from.x;
      const dy = to.y - from.y;
      const distance = Math.max(1, Math.hypot(dx, dy));
      const strength = (distance - 90) * 0.025;
      const fx = (dx / distance) * strength;
      const fy = (dy / distance) * strength;
      forces.get(source)!.x += fx;
      forces.get(source)!.y += fy;
      forces.get(target)!.x -= fx;
      forces.get(target)!.y -= fy;
    });
    ids.forEach((id) => {
      const point = positions.get(id)!;
      const center = centers.get(id)!;
      const force = forces.get(id)!;
      const fx = force.x + (center.x - point.x) * 0.002;
      const fy = force.y + (center.y - point.y) * 0.002;
      const step = Math.min(1, 7 / Math.max(1, Math.hypot(fx, fy)));
      point.x += fx * step;
      point.y += fy * step;
    });
  }
  return { positions, adjacent, edges: validEdges };
}
