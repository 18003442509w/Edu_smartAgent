import { useEffect, useRef, useState, useCallback } from 'react';
import * as d3 from 'd3';

// ── Types ────────────────────────────────────────────────────────

export interface GraphNode {
  id: string;
  label: string;
  type: string;
  color?: string;
  size?: number;
}

export interface GraphEdge {
  source: string;
  target: string;
  weight?: number;
}

interface SimNode extends d3.SimulationNodeDatum {
  id: string;
  label: string;
  type: string;
  color?: string;
  size?: number;
}

interface SimLink extends d3.SimulationLinkDatum<SimNode> {
  weight: number;
}

interface KnowledgeGraphProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  height?: number;
  width?: number;
  onNodeClick?: (node: GraphNode) => void;
  onNodeHover?: (node: GraphNode | null) => void;
}

// ── Type-based color map ─────────────────────────────────────────

const TYPE_COLORS: Record<string, string> = {
  concept: '#3B82F6',
  topic: '#22C55E',
  skill: '#8B5CF6',
  prerequisite: '#F59E0B',
  chapter: '#EC4899',
  subject: '#EF4444',
  knowledge: '#06B6D4',
  default: '#6B7280',
};

function getNodeColor(node: GraphNode): string {
  return node.color ?? TYPE_COLORS[node.type] ?? TYPE_COLORS.default;
}

const NODE_BASE_RADIUS = 18;
const LINK_DISTANCE = 120;
const CHARGE_STRENGTH = -400;

// ── Component ────────────────────────────────────────────────────

export default function KnowledgeGraph({
  nodes,
  edges,
  height = 500,
  width = 800,
  onNodeClick,
  onNodeHover,
}: KnowledgeGraphProps) {
  const svgRef = useRef<SVGSVGElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const [tooltip, setTooltip] = useState<{
    x: number;
    y: number;
    label: string;
    type: string;
  } | null>(null);

  const [actualWidth, setActualWidth] = useState(width);

  // ── Responsive width ──────────────────────────────────────────

  useEffect(() => {
    const handleResize = () => {
      if (containerRef.current) {
        setActualWidth(containerRef.current.clientWidth);
      }
    };
    handleResize();
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  // ── D3 force simulation ───────────────────────────────────────

  useEffect(() => {
    if (!svgRef.current || nodes.length === 0) return;

    const svg = d3.select(svgRef.current);
    svg.selectAll('*').remove();

    const w = actualWidth;
    const h = height;

    // Build simulation nodes
    const simNodes: SimNode[] = nodes.map((n) => ({
      ...n,
      x: w / 2 + (Math.random() - 0.5) * 40,
      y: h / 2 + (Math.random() - 0.5) * 40,
    }));

    const simLinks: SimLink[] = edges.map((e) => ({
      source: e.source,
      target: e.target,
      weight: e.weight ?? 1,
    }));

    // Neighbor lookup for highlight
    const neighborMap = new Map<string, Set<string>>();
    for (const e of edges) {
      if (!neighborMap.has(e.source)) neighborMap.set(e.source, new Set());
      if (!neighborMap.has(e.target)) neighborMap.set(e.target, new Set());
      neighborMap.get(e.source)!.add(e.target);
      neighborMap.get(e.target)!.add(e.source);
    }

    // ── Zoom ──────────────────────────────────────────────────
    const g = svg.append('g');

    const zoom = d3.zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.2, 4])
      .on('zoom', (event) => {
        g.attr('transform', event.transform);
      });

    svg.call(zoom);

    // ── Defs: arrowhead markers ───────────────────────────────
    svg.append('defs')
      .append('marker')
      .attr('id', 'arrow')
      .attr('viewBox', '0 -5 10 10')
      .attr('refX', 24)
      .attr('refY', 0)
      .attr('markerWidth', 6)
      .attr('markerHeight', 6)
      .attr('orient', 'auto')
      .append('path')
      .attr('d', 'M0,-5L10,0L0,5')
      .attr('fill', '#9CA3AF');

    // ── Links ─────────────────────────────────────────────────
    const link = g.append('g')
      .selectAll<SVGLineElement, SimLink>('line')
      .data(simLinks)
      .join('line')
      .attr('stroke', '#D1D5DB')
      .attr('stroke-width', (d) => Math.max(1, d.weight * 1.5))
      .attr('stroke-opacity', 0.6)
      .attr('marker-end', 'url(#arrow)');

    // ── Node groups ───────────────────────────────────────────
    const nodeGroup = g.append('g')
      .selectAll<SVGGElement, SimNode>('g')
      .data(simNodes)
      .join('g')
      .attr('cursor', 'pointer');

    // Drag behavior
    const dragHandler = d3.drag<SVGGElement, SimNode>()
      .on('start', (event: d3.D3DragEvent<SVGGElement, SimNode, SimNode>, d) => {
        if (!event.active) simulation.alphaTarget(0.3).restart();
        d.fx = d.x;
        d.fy = d.y;
      })
      .on('drag', (event: d3.D3DragEvent<SVGGElement, SimNode, SimNode>, d) => {
        d.fx = event.x;
        d.fy = event.y;
      })
      .on('end', (event: d3.D3DragEvent<SVGGElement, SimNode, SimNode>, d) => {
        if (!event.active) simulation.alphaTarget(0);
        d.fx = null;
        d.fy = null;
      });

    nodeGroup.call(dragHandler);

    // Node circles
    nodeGroup.append('circle')
      .attr('r', (d) => d.size ?? NODE_BASE_RADIUS)
      .attr('fill', (d) => getNodeColor(d))
      .attr('stroke', '#fff')
      .attr('stroke-width', 2);

    // Node labels
    nodeGroup.append('text')
      .text((d) => d.label)
      .attr('text-anchor', 'middle')
      .attr('dy', (d) => (d.size ?? NODE_BASE_RADIUS) + 16)
      .attr('fill', '#374151')
      .attr('font-size', 11)
      .attr('font-weight', 500)
      .attr('pointer-events', 'none');

    // ── Interaction: hover tooltip ───────────────────────────
    nodeGroup
      .on('mouseenter', (event: MouseEvent, d) => {
        setTooltip({
          x: event.offsetX,
          y: event.offsetY,
          label: d.label,
          type: d.type,
        });
        onNodeHover?.(d);
      })
      .on('mousemove', (event: MouseEvent) => {
        setTooltip((prev) =>
          prev ? { ...prev, x: event.offsetX, y: event.offsetY } : null,
        );
      })
      .on('mouseleave', () => {
        setTooltip(null);
        onNodeHover?.(null);
      });

    // ── Interaction: click to highlight neighbors ───────────
    let highlightedId: string | null = null;

    nodeGroup.on('click', (_event: MouseEvent, d) => {
      highlightedId = highlightedId === d.id ? null : d.id;
      applyHighlight(highlightedId);
      onNodeClick?.(d);
    });

    // ── Highlight function ─────────────────────────────────
    function applyHighlight(id: string | null) {
      if (!id) {
        nodeGroup.selectAll<SVGCircleElement, SimNode>('circle')
          .attr('opacity', 1)
          .attr('stroke-width', 2);

        link
          .attr('stroke-opacity', 0.6)
          .attr('stroke', '#D1D5DB')
          .attr('stroke-width', (d) => Math.max(1, d.weight * 1.5));
        return;
      }

      const neighbors = neighborMap.get(id) ?? new Set<string>();

      nodeGroup.selectAll<SVGCircleElement, SimNode>('circle')
        .attr('opacity', (d) => {
          if (d.id === id) return 1;
          if (neighbors.has(d.id)) return 0.8;
          return 0.15;
        })
        .attr('stroke-width', (d) => (d.id === id ? 4 : 2));

      link
        .attr('stroke-opacity', (d) => {
          const s = d.source as SimNode;
          const t = d.target as SimNode;
          if (s.id === id || t.id === id) return 1;
          return 0.08;
        })
        .attr('stroke', (d) => {
          const s = d.source as SimNode;
          const t = d.target as SimNode;
          if (s.id === id || t.id === id) return '#3B82F6';
          return '#D1D5DB';
        })
        .attr('stroke-width', (d) => {
          const s = d.source as SimNode;
          const t = d.target as SimNode;
          if (s.id === id || t.id === id) return Math.max(2, d.weight * 2);
          return Math.max(1, d.weight * 1.5);
        });
    }

    // ── Simulation ───────────────────────────────────────────────
    const simulation = d3.forceSimulation<SimNode>(simNodes)
      .force(
        'link',
        d3.forceLink<SimNode, SimLink>(simLinks)
          .id((d) => d.id)
          .distance(LINK_DISTANCE),
      )
      .force('charge', d3.forceManyBody().strength(CHARGE_STRENGTH))
      .force('center', d3.forceCenter(w / 2, h / 2))
      .force('collision', d3.forceCollide(NODE_BASE_RADIUS + 8))
      .on('tick', () => {
        link
          .attr('x1', (d) => (d.source as SimNode).x!)
          .attr('y1', (d) => (d.source as SimNode).y!)
          .attr('x2', (d) => (d.target as SimNode).x!)
          .attr('y2', (d) => (d.target as SimNode).y!);

        nodeGroup.attr('transform', (d) => `translate(${d.x},${d.y})`);
      });

    return () => {
      simulation.stop();
    };
  }, [nodes, edges, actualWidth, height, onNodeClick, onNodeHover]);

  // ── Empty state ────────────────────────────────────────────────

  if (!nodes || nodes.length === 0) {
    return (
      <div
        style={{
          height,
          width: '100%',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          color: '#9CA3AF',
        }}
      >
        No nodes to display
      </div>
    );
  }

  return (
    <div ref={containerRef} style={{ position: 'relative', width: '100%' }}>
      <svg
        ref={svgRef}
        width={actualWidth}
        height={height}
        style={{ background: '#FAFBFC', borderRadius: 8, border: '1px solid #E5E7EB' }}
      />

      {tooltip && (
        <div
          style={{
            position: 'absolute',
            left: tooltip.x + 12,
            top: tooltip.y - 8,
            background: 'rgba(255,255,255,0.96)',
            border: '1px solid #E5E7EB',
            borderRadius: 8,
            padding: '6px 12px',
            fontSize: 13,
            color: '#374151',
            pointerEvents: 'none',
            whiteSpace: 'nowrap',
            boxShadow: '0 4px 12px rgba(0,0,0,0.1)',
            zIndex: 100,
          }}
        >
          <div style={{ fontWeight: 600 }}>{tooltip.label}</div>
          <div style={{ fontSize: 11, color: '#6B7280' }}>Type: {tooltip.type}</div>
        </div>
      )}
    </div>
  );
}
