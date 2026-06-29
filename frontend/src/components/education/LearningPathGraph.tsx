import { useEffect, useRef, useState, useCallback } from 'react';
import { Card, Progress, Tag, Typography, Tooltip, Popover } from 'antd';
import {
  StarFilled,
  StarOutlined,
  TrophyOutlined,
} from '@ant-design/icons';
import * as d3 from 'd3';

const { Text } = Typography;

// ── Types ────────────────────────────────────────────────────────

interface GraphNode {
  id: string;
  label: string;
  status: 'completed' | 'current' | 'upcoming';
  subject?: string;
}

interface GraphEdge {
  source: string;
  target: string;
}

interface Milestone {
  label: string;
  achieved: boolean;
}

interface LearningPathGraphProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  progress: number;
  milestones: Milestone[];
}

// ── Constants ────────────────────────────────────────────────────

const NODE_RADIUS = 26;
const NODE_COLORS: Record<GraphNode['status'], string> = {
  completed: '#22C55E',
  current: '#4F46E5',
  upcoming: '#CBD5E1',
};

const STATUS_LABELS: Record<GraphNode['status'], string> = {
  completed: '已完成',
  current: '当前学习',
  upcoming: '待学习',
};

// ── CSS animation injected once ─────────────────────────────────

const pulseKeyframes = `
@keyframes pulse-ring {
  0% { stroke-opacity: 0.6; stroke-width: 2; }
  50% { stroke-opacity: 0; stroke-width: 8; }
  100% { stroke-opacity: 0; stroke-width: 2; }
}
`;

let styleInjected = false;
function injectPulseStyle() {
  if (styleInjected) return;
  const style = document.createElement('style');
  style.textContent = pulseKeyframes;
  document.head.appendChild(style);
  styleInjected = true;
}

// ── Component ────────────────────────────────────────────────────

export default function LearningPathGraph({
  nodes = [],
  edges = [],
  progress = 0,
  milestones = [],
}: LearningPathGraphProps) {
  const svgRef = useRef<SVGSVGElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [popoverOpen, setPopoverOpen] = useState(false);
  const [popoverPos, setPopoverPos] = useState({ x: 0, y: 0 });

  // When no data
  const isEmpty = nodes.length === 0;

  // ── D3 visualization ─────────────────────────────────────────

  const handleNodeClick = useCallback((node: GraphNode, event: MouseEvent) => {
    setSelectedNode(node);
    setPopoverPos({ x: event.clientX, y: event.clientY });
    setPopoverOpen(true);
  }, []);

  useEffect(() => {
    if (isEmpty || !svgRef.current || !containerRef.current) return;

    injectPulseStyle();

    const container = containerRef.current;
    const width = container.clientWidth;
    const height = 420;

    const svg = d3.select(svgRef.current);
    svg.selectAll('*').remove();
    svg.attr('width', width).attr('height', height);

    // Defs: arrow markers
    const defs = svg.append('defs');

    defs
      .append('marker')
      .attr('id', 'arrowhead')
      .attr('viewBox', '0 -5 10 10')
      .attr('refX', NODE_RADIUS + 6)
      .attr('refY', 0)
      .attr('markerWidth', 8)
      .attr('markerHeight', 8)
      .attr('orient', 'auto')
      .append('path')
      .attr('d', 'M 0,-4 L 8,0 L 0,4')
      .attr('fill', '#94A3B8');

    // Milestone star defs
    defs
      .append('path')
      .attr('id', 'star-path')
      .attr(
        'd',
        'M 0,-10 L 2.5,-3 L 10,-3 L 4,1.5 L 6,9 L 0,5 L -6,9 L -4,1.5 L -10,-3 L -2.5,-3 Z',
      );

    // Zoom group
    const g = svg.append('g');

    const zoom = d3
      .zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.3, 3])
      .on('zoom', (event) => {
        g.attr('transform', event.transform);
      });

    svg.call(zoom);

    // Build adjacency
    const nodeIds = new Set(nodes.map((n) => n.id));
    const linkData = edges.filter(
      (e) => nodeIds.has(e.source) && nodeIds.has(e.target),
    );

    // Simulation
    const simulation = d3
      .forceSimulation(nodes as d3.SimulationNodeDatum[])
      .force(
        'link',
        d3
          .forceLink(linkData)
          .id((d: any) => d.id)
          .distance(100),
      )
      .force('charge', d3.forceManyBody().strength(-200))
      .force('center', d3.forceCenter(width / 2, height / 2))
      .force('collision', d3.forceCollide(NODE_RADIUS + 20));

    // Draw edges
    const link = g
      .append('g')
      .selectAll('line')
      .data(linkData)
      .enter()
      .append('line')
      .attr('stroke', '#CBD5E1')
      .attr('stroke-width', 2)
      .attr('marker-end', 'url(#arrowhead)');

    // Draw node groups
    const nodeGroup = g
      .append('g')
      .selectAll('g')
      .data(nodes)
      .enter()
      .append('g')
      .style('cursor', 'pointer');

    // Pulsing ring for current node
    nodeGroup
      .append('circle')
      .attr('r', NODE_RADIUS + 6)
      .attr('fill', 'none')
      .attr('stroke', '#4F46E5')
      .attr('stroke-width', 2)
      .style('opacity', (d) => (d.status === 'current' ? 1 : 0))
      .style('animation', 'pulse-ring 2s ease-out infinite');

    // Main circle
    nodeGroup
      .append('circle')
      .attr('r', NODE_RADIUS)
      .attr('fill', (d) => NODE_COLORS[d.status])
      .attr('stroke', '#fff')
      .attr('stroke-width', 3);

    // Label text
    nodeGroup
      .append('text')
      .text((d) => d.label)
      .attr('text-anchor', 'middle')
      .attr('dy', '0.35em')
      .attr('fill', '#fff')
      .attr('font-size', 11)
      .attr('font-weight', 600)
      .style('pointer-events', 'none');

    // Node titles (below)
    nodeGroup
      .append('text')
      .text((d) => d.label)
      .attr('text-anchor', 'middle')
      .attr('dy', NODE_RADIUS + 16)
      .attr('fill', '#475569')
      .attr('font-size', 11)
      .style('pointer-events', 'none');

    // Click handler
    nodeGroup.on('click', (event: MouseEvent, d: GraphNode) => {
      handleNodeClick(d, event);
    });

    // Drag behavior
    const drag = d3
      .drag<SVGGElement, GraphNode>()
      .on('start', (event, d) => {
        if (!event.active) simulation.alphaTarget(0.3).restart();
        d.fx = d.x;
        d.fy = d.y;
      })
      .on('drag', (event, d) => {
        d.fx = event.x;
        d.fy = event.y;
      })
      .on('end', (event, d) => {
        if (!event.active) simulation.alphaTarget(0);
        d.fx = null;
        d.fy = null;
      });

    nodeGroup.call(drag);

    // Tick
    simulation.on('tick', () => {
      link
        .attr('x1', (d: any) => d.source.x)
        .attr('y1', (d: any) => d.source.y)
        .attr('x2', (d: any) => d.target.x)
        .attr('y2', (d: any) => d.target.y);

      nodeGroup.attr('transform', (d: any) => `translate(${d.x},${d.y})`);
    });

    return () => {
      simulation.stop();
    };
  }, [nodes, edges, isEmpty, handleNodeClick]);

  // ── Render ──────────────────────────────────────────────────────

  return (
    <div className="w-full max-w-4xl mx-auto space-y-4">
      {/* Progress bar */}
      <Card className="shadow-sm !rounded-xl border-0" bodyStyle={{ padding: '16px 20px' }}>
        <div className="flex items-center justify-between mb-2">
          <Text strong className="text-gray-800">
            学习进度
          </Text>
          <Text className="text-sm text-gray-500">{Math.round(progress)}%</Text>
        </div>
        <Progress
          percent={progress}
          strokeColor={{
            '0%': '#4F46E5',
            '100%': '#22C55E',
          }}
          trailColor="#E5E7EB"
        />
      </Card>

      {/* Legend */}
      <div className="flex items-center gap-4 flex-wrap">
        {(Object.entries(STATUS_LABELS) as [GraphNode['status'], string][]).map(
          ([status, label]) => (
            <div key={status} className="flex items-center gap-1.5">
              <span
                className="inline-block w-3 h-3 rounded-full"
                style={{ backgroundColor: NODE_COLORS[status] }}
              />
              <Text className="text-xs text-gray-500">{label}</Text>
            </div>
          ),
        )}
      </div>

      {/* Milestones */}
      {milestones.length > 0 && (
        <div className="flex items-center gap-3 flex-wrap">
          <TrophyOutlined className="text-amber-500" />
          {milestones.map((m, i) => (
            <Tooltip key={i} title={m.label}>
              <Tag
                icon={m.achieved ? <StarFilled /> : <StarOutlined />}
                color={m.achieved ? 'gold' : 'default'}
                className="!rounded-full !px-3"
              >
                {m.label}
              </Tag>
            </Tooltip>
          ))}
        </div>
      )}

      {/* Graph area */}
      <Card
        className="shadow-md !rounded-xl border border-gray-100 overflow-hidden"
        bodyStyle={{ padding: 0 }}
      >
        {isEmpty ? (
          <div className="flex flex-col items-center justify-center py-20 text-gray-400">
            <TrophyOutlined className="text-4xl mb-3" />
            <Text type="secondary">暂无学习路径数据</Text>
          </div>
        ) : (
          <div ref={containerRef} className="w-full">
            <svg ref={svgRef} className="w-full" />
          </div>
        )}
      </Card>

      {/* Node detail popover */}
      {selectedNode && (
        <Popover
          content={
            <div className="space-y-1.5 min-w-[160px]">
              <Text strong className="text-sm">
                {selectedNode.label}
              </Text>
              <div>
                <Tag color={selectedNode.status === 'completed' ? 'green' : selectedNode.status === 'current' ? 'blue' : 'default'}>
                  {STATUS_LABELS[selectedNode.status]}
                </Tag>
              </div>
              {selectedNode.subject && (
                <Text className="text-xs text-gray-500 block">
                  学科：{selectedNode.subject}
                </Text>
              )}
            </div>
          }
          title={null}
          open={popoverOpen}
          onOpenChange={setPopoverOpen}
          trigger="click"
        >
          {/* Invisible anchor for positioning */}
          <span
            className="hidden"
            style={{
              position: 'fixed',
              left: popoverPos.x,
              top: popoverPos.y,
            }}
          />
        </Popover>
      )}

      {/* Keyboard hint */}
      <div className="text-center text-xs text-gray-400">
        滚轮缩放 | 拖拽移动节点 | 点击节点查看详情
      </div>
    </div>
  );
}
