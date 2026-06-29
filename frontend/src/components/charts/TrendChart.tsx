import { useEffect, useMemo, useRef, useCallback } from 'react';
import ReactECharts from 'echarts-for-react';
import type { EChartsOption } from 'echarts';

// ── Exported color palettes ──────────────────────────────────────

export const COLOR_PALETTES = {
  DEFAULT: ['#3B82F6', '#EF4444', '#22C55E', '#F59E0B', '#8B5CF6', '#EC4899', '#06B6D4', '#F97316'],
  PASTEL: ['#93C5FD', '#FCA5A5', '#86EFAC', '#FDE68A', '#C4B5FD', '#F9A8D4', '#67E8F9', '#FDBA74'],
  BOLD: ['#1D4ED8', '#B91C1C', '#15803D', '#B45309', '#6D28D9', '#BE185D', '#0E7490', '#C2410C'],
  COOL: ['#3B82F6', '#6366F1', '#8B5CF6', '#A855F7', '#06B6D4', '#14B8A6', '#10B981', '#22C55E'],
  WARM: ['#EF4444', '#F97316', '#F59E0B', '#EAB308', '#F43F5E', '#EC4899', '#D946EF', '#A855F7'],
} as const;

// ── Types ────────────────────────────────────────────────────────

type DataRow = Record<string, unknown>;

interface TrendChartProps {
  /** Array of data objects, e.g. [{ date: '2024-01', score: 85, avg: 70 }] */
  data: DataRow[];
  /** Key for the X-axis category field */
  xField: string;
  /** Key(s) for the Y-axis value field(s). Pass an array for multiple lines. */
  yField: string | string[];
  /** Chart title text */
  title?: string;
  /** Primary color or color array for lines. Falls back to DEFAULT palette. */
  color?: string | string[];
  /** Chart height in px (default 350) */
  height?: number;
  /** Whether lines are smooth curves (default false) */
  smooth?: boolean;
  /** Whether to fill the area beneath the line (default false) */
  areaFill?: boolean;
  /** Custom Y-axis label */
  yLabel?: string;
  /** Custom X-axis label */
  xLabel?: string;
}

// ── Component ────────────────────────────────────────────────────

export default function TrendChart({
  data,
  xField,
  yField,
  title,
  color,
  height = 350,
  smooth = false,
  areaFill = false,
  yLabel,
  xLabel,
}: TrendChartProps) {
  const chartRef = useRef<ReactECharts>(null);

  const yFields = useMemo(() => (Array.isArray(yField) ? yField : [yField]), [yField]);

  // Resolve colors
  const palette = useMemo<string[]>(() => {
    if (Array.isArray(color)) return color;
    if (typeof color === 'string') {
      // Single color -> repeat for every line so each line gets its own tint
      return yFields.map((_, i) => {
        // Lighten each subsequent line by reducing opacity via echarts color config
        return i === 0 ? color : color;
      });
    }
    return [...COLOR_PALETTES.DEFAULT];
  }, [color, yFields]);

  // Build option
  const option: EChartsOption = useMemo(() => {
    const xData = data.map((d) => d[xField]) as (string | number)[];

    const series = yFields.map((field, idx) => {
      const yData = data.map((d) => d[field]) as number[];
      return {
        name: field,
        type: 'line' as const,
        data: yData,
        smooth,
        symbol: 'circle' as const,
        symbolSize: 6,
        showSymbol: data.length <= 60,
        lineStyle: {
          width: 2,
          color: palette[idx % palette.length],
        },
        itemStyle: {
          color: palette[idx % palette.length],
        },
        areaStyle: areaFill
          ? {
              color: {
                type: 'linear' as const,
                x: 0,
                y: 0,
                x2: 0,
                y2: 1,
                colorStops: [
                  { offset: 0, color: palette[idx % palette.length] + '40' },
                  { offset: 1, color: palette[idx % palette.length] + '08' },
                ],
              },
            }
          : undefined,
        emphasis: {
          focus: 'series' as const,
        },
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
        trigger: 'axis' as const,
        axisPointer: {
          type: 'cross' as const,
          crossStyle: { color: '#999' },
        },
        backgroundColor: 'rgba(255,255,255,0.96)',
        borderColor: '#E5E7EB',
        borderWidth: 1,
        textStyle: { color: '#374151', fontSize: 13 },
        extraCssText: 'box-shadow: 0 4px 12px rgba(0,0,0,0.1); border-radius: 8px;',
      },
      legend: {
        show: yFields.length > 1,
        bottom: 0,
        textStyle: { fontSize: 12, color: '#6B7280' },
        icon: 'roundRect',
      },
      grid: {
        left: 48,
        right: 24,
        top: title ? 40 : 16,
        bottom: yFields.length > 1 ? 40 : 24,
      },
      xAxis: {
        type: 'category' as const,
        data: xData,
        boundaryGap: false,
        name: xLabel,
        axisLine: { lineStyle: { color: '#D1D5DB' } },
        axisLabel: { color: '#6B7280', fontSize: 12 },
        axisTick: { show: false },
      },
      yAxis: {
        type: 'value' as const,
        name: yLabel,
        nameTextStyle: { color: '#6B7280', fontSize: 12 },
        axisLabel: { color: '#6B7280', fontSize: 12 },
        splitLine: { lineStyle: { color: '#F3F4F6', type: 'dashed' } },
      },
      dataZoom: [
        {
          type: 'slider' as const,
          show: data.length > 20,
          bottom: yFields.length > 1 ? 30 : 14,
          height: 16,
          borderColor: '#E5E7EB',
          backgroundColor: '#F9FAFB',
          fillerColor: 'rgba(59,130,246,0.15)',
          handleStyle: { color: '#3B82F6', borderColor: '#3B82F6' },
          textStyle: { fontSize: 10, color: '#6B7280' },
        },
        {
          type: 'inside' as const,
        },
      ],
      series,
      color: palette,
    };
  }, [data, xField, yFields, title, smooth, areaFill, palette, xLabel, yLabel]);

  // ── Responsive resize ──────────────────────────────────────────

  const handleResize = useCallback(() => {
    chartRef.current?.getEchartsInstance()?.resize();
  }, []);

  useEffect(() => {
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, [handleResize]);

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
      ref={chartRef}
      option={option}
      style={{ width: '100%', height }}
      notMerge
      lazyUpdate
    />
  );
}
