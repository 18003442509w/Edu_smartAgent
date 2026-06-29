import { useEffect, useRef, useState, useCallback, useMemo } from 'react';
import * as d3 from 'd3';

// ── Types ────────────────────────────────────────────────────────

export interface TreeNode {
  id: string;
  label: string;
  type?: string;
  color?: string;
  children?: TreeNode[];
  /** Internal: store collapsed children */
  _children?: TreeNode[];
  /** Set by d3.hierarchy */
  depth?: number;
  x?: number;
  y?: number;
}

interface MindmapTreeProps {
  root: TreeNode;
  height?: number;
  width?: number;
  /** Called when a node is clicked */
  onNodeClick?: (node: TreeNode) => void;
}

// ── Type-based color map ─────────────────────────────────────────

const TYPE_COLORS: Record<string, string> = {
  root: '#4F46E5',
  topic: '#3B82F6',
  concept: '#22C55E',
  skill: '#8B5CF6',
  fact: '#F59E0B',
  question: '#EC4899',
  default: '#6B7280',
};

const DEPTH_COLORS = [
  '#4F46E5', '#3B82F6', '#22C55E', '#F59E0B',
  '#8B5CF6', '#EC4899', '#06B6D4', '#F97316',
];

function nodeColor(d: TreeNode): string {
  if (d.color) return d.color;
  if (d.type && TYPE_COLORS[d.type]) return TYPE_COLORS[d.type];
  const depth = d.depth ?? 0;
  return DEPTH_COLORS[depth % DEPTH_COLORS.length];
}

// ── Tree helpers ─────────────────────────────────────────────────

function cloneTree(node: TreeNode): TreeNode {
  const copy: TreeNode = { ...node, children: undefined, _children: undefined };
  if (node.children) {
    copy.children = node.children.map(cloneTree);
  }
  if (node._children) {
    copy._children = node._children.map(cloneTree);
  }
  return copy;
}

function expandAll(node: TreeNode): void {
  if (node._children) {
    node.children = node._children;
    node._children = undefined;
  }
  if (node.children) {
    node.children.forEach(expandAll);
  }
}

function collapseAll(node: TreeNode): void {
  if (node.children && !node._children) {
    node._children = node.children;
    node.children = undefined;
  }
  if (node._children) {
    node._children.forEach(collapseAll);
  }
}

// ── Constants ────────────────────────────────────────────────────

const NODE_WIDTH = 140;
const NODE_HEIGHT = 40;
const HORIZONTAL_GAP = 160;
const VERTICAL_GAP = 20;

// ── Component ────────────────────────────────────────────────────

export default function MindmapTree({
  root,
  height = 550,
  width = 900,
  onNodeClick,
}: MindmapTreeProps) {
  const svgRef = useRef<SVGSVGElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const [actualWidth, setActualWidth] = useState(width);

  // Internal mutable tree state – initialized from root prop
  const [treeRoot, setTreeRoot] = useState<TreeNode>(() => cloneTree(root));
  const [renderKey, setRenderKey] = useState(0);

  // When root prop changes externally, reset internal state
  const rootFingerprint = useMemo(() => JSON.stringify(root), [root]);
  useEffect(() => {
    setTreeRoot(cloneTree(root));
    setRenderKey((k) => k + 1);
  }, [rootFingerprint]);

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

  // ── D3 tree layout ────────────────────────────────────────────

  useEffect(() => {
    if (!svgRef.current || !treeRoot) return;

    const svg = d3.select(svgRef.current);
    svg.selectAll('*').remove();

    const w = actualWidth;
    const h = height;
    const margin = { top: 40, right: 120, bottom: 40, left: 40 };
    const innerH = h - margin.top - margin.bottom;
    const innerW = w - margin.left - margin.right;

    // ── Defs: drop shadow ──────────────────────────────────────
    const defs = svg.append('defs');
    const filter = defs.append('filter')
      .attr('id', 'node-shadow')
      .attr('x', '-10%').attr('y', '-10%')
      .attr('width', '130%').attr('height', '130%');
    filter.append('feDropShadow')
      .attr('dx', 1).attr('dy', 2).attr('stdDeviation', 2)
      .attr('flood-color', '#00000025');

    // ── Zoom group ─────────────────────────────────────────────
    const gRoot = svg.append('g');

    const zoom = d3.zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.2, 3])
      .on('zoom', (event) => {
        gRoot.attr('transform', event.transform);
      });

    svg.call(zoom);

    const g = gRoot.append('g')
      .attr('transform', `translate(${margin.left},${margin.top})`);

    // ── Render function ────────────────────────────────────────
    function render(currentRoot: TreeNode) {
      // Clear previous drawing inside the group
      g.selectAll('*').remove();

      const hierarchy = d3.hierarchy<TreeNode>(
        currentRoot,
        (d) => d.children ?? d._children ?? null,
      );

      const treeLayout = d3.tree<TreeNode>()
        .size([innerH, innerW])
        .nodeSize([NODE_HEIGHT + VERTICAL_GAP, HORIZONTAL_GAP]);

      treeLayout(hierarchy);

      const descendants = hierarchy.descendants() as d3.HierarchyPointNode<TreeNode>[];

      // ── Links ──────────────────────────────────────────────
      g.selectAll<SVGPathElement, d3.HierarchyPointLink<TreeNode>>('path.link')
        .data(hierarchy.links())
        .join('path')
        .attr('class', 'link')
        .attr('fill', 'none')
        .attr('stroke', '#D1D5DB')
        .attr('stroke-width', 1.5)
        .attr('d', (d) => {
          const sy = (d.source as d3.HierarchyPointNode<TreeNode>).y;
          const sx = (d.source as d3.HierarchyPointNode<TreeNode>).x;
          const ty = (d.target as d3.HierarchyPointNode<TreeNode>).y;
          const tx = (d.target as d3.HierarchyPointNode<TreeNode>).x;
          const midY = (sy + ty) / 2;
          return `M${sy},${sx} C${midY},${sx} ${midY},${tx} ${ty},${tx}`;
        })
        .transition().duration(500);

      // ── Node groups ────────────────────────────────────────
      const nodeSelection = g.selectAll<SVGGElement, d3.HierarchyPointNode<TreeNode>>('g.node')
        .data(descendants, (d) => d.data.id)
        .join('g')
        .attr('class', 'node')
        .attr('transform', (d) => `translate(${d.y},${d.x})`)
        .style('cursor', 'pointer');

      // Rect background
      nodeSelection.selectAll<SVGRectElement, unknown>('rect.node-bg')
        .data((d) => [d])
        .join('rect')
        .attr('class', 'node-bg')
        .attr('x', 0)
        .attr('y', -NODE_HEIGHT / 2)
        .attr('width', NODE_WIDTH)
        .attr('height', NODE_HEIGHT)
        .attr('rx', 8)
        .attr('ry', 8)
        .attr('fill', (d) => nodeColor(d.data))
        .attr('filter', 'url(#node-shadow)')
        .attr('stroke', '#fff')
        .attr('stroke-width', 2);

      // Label text
      nodeSelection.selectAll<SVGTextElement, unknown>('text.node-label')
        .data((d) => [d])
        .join('text')
        .attr('class', 'node-label')
        .attr('x', NODE_WIDTH / 2)
        .attr('y', 0)
        .attr('text-anchor', 'middle')
        .attr('dy', '0.35em')
        .attr('fill', '#fff')
        .attr('font-size', 13)
        .attr('font-weight', 600)
        .attr('pointer-events', 'none')
        .text((d) => d.data.label);

      // Toggle indicator (only for nodes that have children or hidden children)
      nodeSelection.selectAll<SVGCircleElement, unknown>('circle.toggle-bg')
        .data((d) => (d.data.children || d.data._children ? [d] : []))
        .join('circle')
        .attr('class', 'toggle-bg')
        .attr('cx', NODE_WIDTH + 14)
        .attr('cy', 0)
        .attr('r', 10)
        .attr('fill', '#fff')
        .attr('stroke', '#D1D5DB')
        .attr('stroke-width', 1.5)
        .style('cursor', 'pointer')
        .on('click', (event, d) => {
          event.stopPropagation();
          toggleNode(d.data);
        });

      nodeSelection.selectAll<SVGTextElement, unknown>('text.toggle-symbol')
        .data((d) => (d.data.children || d.data._children ? [d] : []))
        .join('text')
        .attr('class', 'toggle-symbol')
        .attr('x', NODE_WIDTH + 14)
        .attr('y', 0)
        .attr('text-anchor', 'middle')
        .attr('dy', '0.35em')
        .attr('font-size', 12)
        .attr('font-weight', 700)
        .attr('fill', '#6B7280')
        .attr('pointer-events', 'none')
        .text((d) => {
          if (d.data.children) return '−'; // minus sign
          if (d.data._children) return '+';
          return '';
        });

      // Click on the node (not toggle)
      nodeSelection.on('click', (event, d) => {
        // Let toggle clicks be handled by the toggle circle handler
        const target = event.target as SVGElement;
        if (target.classList.contains('toggle-bg') || target.classList.contains('toggle-symbol')) {
          return;
        }
        toggleNode(d.data);
        onNodeClick?.(d.data);
      });

      // Smooth entry animation
      nodeSelection
        .style('opacity', 0)
        .transition().duration(400)
        .style('opacity', 1);
    }

    // ── Toggle helper (mutates treeState ref & re-renders) ────
    function toggleNode(node: TreeNode): void {
      const hasChildren = !!node.children;
      const hasHiddenChildren = !!node._children;

      if (hasChildren) {
        node._children = node.children;
        node.children = undefined;
      } else if (hasHiddenChildren) {
        node.children = node._children;
        node._children = undefined;
      } else {
        return; // leaf node – no toggle action
      }

      // Clone treeRoot to produce a new object reference so React sees a change
      setTreeRoot(cloneTree(treeRoot));
    }

    render(treeRoot);
  }, [treeRoot, actualWidth, height, onNodeClick, renderKey]);

  // ── Expand all / collapse all ─────────────────────────────────

  const handleExpandAll = useCallback(() => {
    expandAll(treeRoot);
    setTreeRoot(cloneTree(treeRoot));
  }, [treeRoot]);

  const handleCollapseAll = useCallback(() => {
    collapseAll(treeRoot);
    setTreeRoot(cloneTree(treeRoot));
  }, [treeRoot]);

  // ── Export PNG ─────────────────────────────────────────────────

  const handleExportPNG = useCallback(() => {
    const svgEl = svgRef.current;
    if (!svgEl) return;

    const serializer = new XMLSerializer();
    const svgString = serializer.serializeToString(svgEl);
    const svgBlob = new Blob([svgString], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(svgBlob);

    const canvas = document.createElement('canvas');
    canvas.width = actualWidth;
    canvas.height = height;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const img = new Image();
    img.onload = () => {
      ctx.fillStyle = '#fff';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0);
      URL.revokeObjectURL(url);

      const pngUrl = canvas.toDataURL('image/png');
      const link = document.createElement('a');
      link.download = 'mindmap.png';
      link.href = pngUrl;
      link.click();
    };
    img.src = url;
  }, [actualWidth, height]);

  // ── Empty state ────────────────────────────────────────────────

  if (!root) {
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
        No data to display
      </div>
    );
  }

  // ── Toolbar styles (local inline) ──────────────────────────────

  const btnStyle: React.CSSProperties = {
    padding: '4px 12px',
    fontSize: 12,
    border: '1px solid #D1D5DB',
    borderRadius: 6,
    background: '#fff',
    cursor: 'pointer',
    color: '#374151',
  };

  return (
    <div ref={containerRef} style={{ position: 'relative', width: '100%' }}>
      {/* Toolbar */}
      <div style={{ display: 'flex', gap: 8, marginBottom: 8 }}>
        <button onClick={handleExpandAll} style={btnStyle}>
          Expand All
        </button>
        <button onClick={handleCollapseAll} style={btnStyle}>
          Collapse All
        </button>
        <button onClick={handleExportPNG} style={btnStyle}>
          Export PNG
        </button>
      </div>

      <svg
        ref={svgRef}
        width={actualWidth}
        height={height}
        style={{ background: '#FAFBFC', borderRadius: 8, border: '1px solid #E5E7EB' }}
      />
    </div>
  );
}
