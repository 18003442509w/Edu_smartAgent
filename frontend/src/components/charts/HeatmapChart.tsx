import { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';
import type { EChartsOption } from 'echarts';
import type { VisualMapComponentOption } from 'echarts';

// ── Types ────────────────────────────────────────────────────────

interface HeatmapChartProps {
  /** Data as [xIndex, yIndex, value] tuples */
  data: [number, number, number][];
  /** Labels for the X axis (columns) */
  xLabels: string[];
  /** Labels for the Y axis (rows) */
  yLabels: string[];
  /** Chart title */
  title?: string;
  /** Chart height in px (default: 350) — width auto-fills container */
  height?: number;
  /** Min/max value bounds (auto-calculated if not provided) */
  valueRange?: [number, number];
  /** Label for the visual-map component */
  legendLabel?: string;
}

// ── Color stops: green → yellow → red ───────────────────────────

const COLOR_STOPS: VisualMapComponentOption['inRange'] = {
  color: ['#22C55E', '#4ADE80', '#A3E635', '#FDE047', '#FBBF24', '#F59E0B', '#F97316', '#EF4444'],
};

// ── Component ────────────────────────────────────────────────────

export default function HeatmapChart({
  data,
  xLabels,
  yLabels,
  title,
  height = 350,
  valueRange,
  legendLabel = 'Value',
}: HeatmapChartProps) {
  const option: EChartsOption = useMemo(() => {
    // Auto-calculate value range if not provided
    const values = data.map((d) => d[2]);
    const min = valueRange?.[0] ?? Math.min(...values);
    const max = valueRange?.[1] ?? Math.max(...values);

    return {
      title: title
        ? {
            text: title,
            left: 'center',
            top: 4,
            textStyle: { fontSize: 15, fontWeight: 600, color: '#1F2937' },
          }
        : undefined,
      tooltip: {
        position: 'top' as const,
        backgroundColor: 'rgba(255,255,255,0.96)',
        borderColor: '#E5E7EB',
        borderWidth: 1,
        textStyle: { color: '#374151', fontSize: 13 },
        extraCssText: 'box-shadow: 0 4px 12px rgba(0,0,0,0.1); border-radius: 8px;',
        formatter: (params: { data: [number, number, number] }) => {
          const [xi, yi, val] = params.data;
          return `
            <div style="font-weight:600;margin-bottom:4px;">
              ${xLabels[xi] ?? `Col ${xi}`} / ${yLabels[yi] ?? `Row ${yi}`}
            </div>
            <div>${legendLabel}: <strong>${val}</strong></div>
          `;
        },
      },
      grid: {
        left: 100,
        right: 56,
        top: title ? 44 : 16,
        bottom: 40,
      },
      xAxis: {
        type: 'category' as const,
        data: xLabels,
        position: 'top' as const,
        axisLine: { lineStyle: { color: '#D1D5DB' } },
        axisLabel: {
          rotate: xLabels.length > 8 ? 45 : 0,
          color: '#374151',
          fontSize: 12,
        },
        axisTick: { show: false },
        splitArea: { show: false },
      },
      yAxis: {
        type: 'category' as const,
        data: yLabels,
        inverse: true,
        axisLine: { lineStyle: { color: '#D1D5DB' } },
        axisLabel: { color: '#374151', fontSize: 12 },
        axisTick: { show: false },
        splitArea: { show: false },
      },
      visualMap: {
        min,
        max,
        calculable: true,
        orient: 'vertical' as const,
        right: 8,
        top: 'center',
        text: [legendLabel, ''],
        textStyle: { color: '#6B7280', fontSize: 11 },
        inRange: COLOR_STOPS,
        itemWidth: 16,
        itemHeight: 160,
        showLabel: true,
      },
      series: [
        {
          type: 'heatmap' as const,
          data,
          label: {
            show: true,
            fontSize: 11,
            fontWeight: 500,
            color: '#1F2937',
          },
          emphasis: {
            itemStyle: {
              shadowBlur: 10,
              shadowColor: 'rgba(0,0,0,0.3)',
            },
          },
          itemStyle: {
            borderWidth: 1,
            borderColor: '#FFFFFF',
          },
        },
      ],
      // Hover crosshair
      axisPointer: {
        type: 'cross' as const,
        crossStyle: { color: '#999' },
      },
    } as EChartsOption;
  }, [data, xLabels, yLabels, title, valueRange, legendLabel]);

  if (!data || data.length === 0) {
    return (
      <div
        style={{ height, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#9CA3AF' }}
      >
        No data available
      </div>
    );
  }

  return (
    <ReactECharts
      option={option}
      style={{ width: '100%', height }}
      notMerge
      lazyUpdate
    />
  );
}
