import { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';
import type { EChartsOption } from 'echarts';

// ── Types ────────────────────────────────────────────────────────

export interface RadarIndicator {
  name: string;
  max: number;
}

export interface RadarDataItem {
  name: string;
  value: number[];
}

interface RadarChartProps {
  /** Array of data series (each with name + values for every indicator) */
  data: RadarDataItem[];
  /** Indicator definitions (axis labels + max values) */
  indicators: RadarIndicator[];
  /** Chart title */
  title?: string;
  /** Color for the radar fill (default: '#3B82F6') */
  color?: string;
  /** Chart height in px (default: 350) */
  height?: number;
  /** Shape of radar: 'polygon' | 'circle' (default: 'polygon') */
  shape?: 'polygon' | 'circle';
  /** Whether to show values on the chart (default: true) */
  showValue?: boolean;
}

// ── Default palette for multiple series ──────────────────────────

const SERIES_PALETTE = [
  { line: '#3B82F6', fill: 'rgba(59,130,246,0.2)' },
  { line: '#22C55E', fill: 'rgba(34,197,94,0.2)' },
  { line: '#F59E0B', fill: 'rgba(245,158,11,0.2)' },
  { line: '#EF4444', fill: 'rgba(239,68,68,0.2)' },
  { line: '#8B5CF6', fill: 'rgba(139,92,246,0.2)' },
  { line: '#EC4899', fill: 'rgba(236,72,153,0.2)' },
  { line: '#06B6D4', fill: 'rgba(6,182,212,0.2)' },
  { line: '#F97316', fill: 'rgba(249,115,22,0.2)' },
];

// ── Component ────────────────────────────────────────────────────

export default function RadarChart({
  data,
  indicators,
  title,
  color,
  height = 350,
  shape = 'polygon',
  showValue = true,
}: RadarChartProps) {
  const option: EChartsOption = useMemo(() => {
    const indicatorList = indicators.map((ind) => ({
      name: ind.name,
      max: ind.max,
    }));

    const seriesData = data.map((item, idx) => {
      const paletteEntry = SERIES_PALETTE[idx % SERIES_PALETTE.length];
      const itemColor = idx === 0 && color ? color : paletteEntry.line;
      const itemFill = idx === 0 && color
        ? color.replace(')', ',0.2)').replace('rgb', 'rgba')
        : paletteEntry.fill;

      // If color is a hex string, convert to rgba for fill
      const fillColor = (() => {
        if (idx === 0 && color) {
          if (color.startsWith('#')) {
            const r = parseInt(color.slice(1, 3), 16);
            const g = parseInt(color.slice(3, 5), 16);
            const b = parseInt(color.slice(5, 7), 16);
            return `rgba(${r},${g},${b},0.2)`;
          }
          return itemFill;
        }
        return itemFill;
      })();

      return {
        name: item.name,
        value: item.value,
        lineStyle: {
          color: itemColor,
          width: 2,
        },
        areaStyle: {
          color: fillColor,
        },
        itemStyle: {
          color: itemColor,
        },
        ...(showValue && {
          label: {
            show: true,
            formatter: (params: { value: number }) => String(params.value),
            fontSize: 11,
            color: '#374151',
          },
        }),
      };
    });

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
        trigger: 'item' as const,
        backgroundColor: 'rgba(255,255,255,0.96)',
        borderColor: '#E5E7EB',
        borderWidth: 1,
        textStyle: { color: '#374151', fontSize: 13 },
        extraCssText: 'box-shadow: 0 4px 12px rgba(0,0,0,0.1); border-radius: 8px;',
      },
      legend: {
        show: data.length > 1,
        bottom: 0,
        data: data.map((d) => d.name),
        textStyle: { fontSize: 12, color: '#6B7280' },
      },
      radar: {
        center: ['50%', '52%'],
        radius: '60%',
        shape,
        indicator: indicatorList,
        axisName: {
          color: '#374151',
          fontSize: 12,
          borderRadius: 3,
          padding: [2, 4],
        },
        splitArea: {
          areaStyle: {
            color: ['rgba(59,130,246,0.03)', 'rgba(59,130,246,0.06)'],
          },
        },
        splitLine: {
          lineStyle: { color: 'rgba(59,130,246,0.15)' },
        },
        axisLine: {
          lineStyle: { color: 'rgba(59,130,246,0.25)' },
        },
      },
      series: [
        {
          type: 'radar' as const,
          data: seriesData,
          emphasis: {
            lineStyle: { width: 3 },
            areaStyle: { color: 'rgba(59,130,246,0.35)' },
          },
        },
      ],
    };
  }, [data, indicators, title, color, shape, showValue]);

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
