import { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';
import type { EChartsOption } from 'echarts';
import * as echarts from 'echarts';

// ── Types ────────────────────────────────────────────────────────

export interface BoxPlotDataItem {
  name: string;
  min: number;
  Q1: number;
  median: number;
  Q3: number;
  max: number;
  outliers?: number[];
}

interface BoxPlotProps {
  data: BoxPlotDataItem[];
  title?: string;
  height?: number;
  colors?: string[];
  yLabel?: string;
}

// ── Default palette ──────────────────────────────────────────────

const DEFAULT_COLORS = [
  '#3B82F6', '#22C55E', '#F59E0B', '#EF4444',
  '#8B5CF6', '#EC4899', '#06B6D4', '#F97316',
  '#14B8A6', '#6366F1',
];

// ── Tooltip formatter ────────────────────────────────────────────

function formatTooltip(index: number, items: BoxPlotDataItem[]): string {
  const box = items[index];
  if (!box) return '';
  const outlierStr =
    box.outliers && box.outliers.length > 0
      ? `<div style="margin-top:4px;font-size:11px;color:#EF4444;">Outliers: ${box.outliers.join(', ')}</div>`
      : '';
  return `
    <div style="font-weight:600;margin-bottom:6px;font-size:14px;">${box.name}</div>
    <table style="font-size:12px;color:#374151;border-collapse:collapse;">
      <tr><td style="padding:1px 8px 1px 0;">Max</td><td style="font-weight:600;text-align:right;">${box.max}</td></tr>
      <tr><td style="padding:1px 8px 1px 0;">Q3</td><td style="font-weight:600;text-align:right;">${box.Q3}</td></tr>
      <tr style="color:#3B82F6;"><td style="padding:1px 8px 1px 0;">Median</td><td style="font-weight:700;text-align:right;">${box.median}</td></tr>
      <tr><td style="padding:1px 8px 1px 0;">Q1</td><td style="font-weight:600;text-align:right;">${box.Q1}</td></tr>
      <tr><td style="padding:1px 8px 1px 0;">Min</td><td style="font-weight:600;text-align:right;">${box.min}</td></tr>
    </table>
    ${outlierStr}
  `;
}

// ── Component ────────────────────────────────────────────────────

export default function BoxPlot({
  data,
  title,
  height = 400,
  colors,
  yLabel,
}: BoxPlotProps) {
  const palette = colors ?? DEFAULT_COLORS;

  const option: EChartsOption = useMemo(() => {
    const categories = data.map((d) => d.name);

    // Compute a reasonable Y-axis range with padding
    const allVals: number[] = [];
    data.forEach((d) => {
      allVals.push(d.min, d.Q1, d.median, d.Q3, d.max);
      if (d.outliers) allVals.push(...d.outliers);
    });
    const yMin = Math.min(...allVals);
    const yMax = Math.max(...allVals);
    const padding = (yMax - yMin) * 0.1 || 1;

    // Each box data entry: [xIndex, min, Q1, median, Q3, max]
    // We pass these so renderItem can unpack them via api.value()
    const boxSeriesData = data.map((d, i) => [
      i,
      d.min,
      d.Q1,
      d.median,
      d.Q3,
      d.max,
    ]);

    // ── Custom renderItem ─────────────────────────────────────

    function renderItem(
      _params: unknown,
      api: {
        value: (idx: number) => number;
        coord: (vals: number[]) => number[];
        size: (vals: number[]) => number[];
        visual: (key: string) => string;
      },
    ) {
      const catIndex = api.value(0); // x-axis index
      const boxMin = api.value(1);
      const boxQ1 = api.value(2);
      const boxMed = api.value(3);
      const boxQ3 = api.value(4);
      const boxMax = api.value(5);

      const color = palette[catIndex % palette.length];

      const boxWidth = api.size!([1, 0])[0] * 0.6;
      const xCenter = api.coord!([catIndex, boxMin])[0];

      const coordMin = api.coord!([catIndex, boxMin])[1];
      const coordQ1 = api.coord!([catIndex, boxQ1])[1];
      const coordMed = api.coord!([catIndex, boxMed])[1];
      const coordQ3 = api.coord!([catIndex, boxQ3])[1];
      const coordMax = api.coord!([catIndex, boxMax])[1];

      const whiskerTickW = boxWidth * 0.3;

      const children: echarts.graphic.ElementOption[] = [
        // Whisker: top cap (max)
        {
          type: 'line',
          shape: {
            x1: xCenter - whiskerTickW,
            x2: xCenter + whiskerTickW,
            y1: coordMax,
            y2: coordMax,
          },
          style: { stroke: color, lineWidth: 1.5 },
        },
        // Whisker: vertical line (max -> Q3)
        {
          type: 'line',
          shape: {
            x1: xCenter,
            x2: xCenter,
            y1: coordMax,
            y2: coordQ3,
          },
          style: { stroke: color, lineWidth: 1.2, lineDash: [3, 2] },
        },
        // Box: filled rect (Q3 -> Q1)
        {
          type: 'rect',
          shape: {
            x: xCenter - boxWidth / 2,
            y: coordQ3,
            width: boxWidth,
            height: coordQ1 - coordQ3,
          },
          style: {
            fill: color + '30',
            stroke: color,
            lineWidth: 2,
          },
        },
        // Median line inside box
        {
          type: 'line',
          shape: {
            x1: xCenter - boxWidth / 2,
            x2: xCenter + boxWidth / 2,
            y1: coordMed,
            y2: coordMed,
          },
          style: { stroke: color, lineWidth: 2.5 },
          z2: 1,
        },
        // Whisker: vertical line (Q1 -> min)
        {
          type: 'line',
          shape: {
            x1: xCenter,
            x2: xCenter,
            y1: coordQ1,
            y2: coordMin,
          },
          style: { stroke: color, lineWidth: 1.2, lineDash: [3, 2] },
        },
        // Whisker: bottom cap (min)
        {
          type: 'line',
          shape: {
            x1: xCenter - whiskerTickW,
            x2: xCenter + whiskerTickW,
            y1: coordMin,
            y2: coordMin,
          },
          style: { stroke: color, lineWidth: 1.5 },
        },
      ];

      return {
        type: 'group',
        children,
      };
    }

    // ── Outlier scatter series ──────────────────────────────────
    const outlierSeriesList: object[] = [];

    data.forEach((box, idx) => {
      if (box.outliers && box.outliers.length > 0) {
        outlierSeriesList.push({
          type: 'scatter',
          name: `${box.name} outliers`,
          data: box.outliers.map((v) => [idx, v]),
          symbolSize: 10,
          itemStyle: {
            color: palette[idx % palette.length],
            borderColor: '#fff',
            borderWidth: 1.5,
          },
          z: 10,
          tooltip: {
            formatter: (params: { value: [number, number] }) => {
              return `<strong>${box.name}</strong><br/>Outlier: ${params.value[1]}`;
            },
          },
        });
      }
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
        trigger: 'item',
        backgroundColor: 'rgba(255,255,255,0.96)',
        borderColor: '#E5E7EB',
        borderWidth: 1,
        textStyle: { color: '#374151', fontSize: 13 },
        extraCssText:
          'box-shadow: 0 4px 12px rgba(0,0,0,0.1); border-radius: 8px;',
        formatter: (params: { data: number[] }) => {
          const catIndex = params.data?.[0];
          if (catIndex === undefined) return '';
          return formatTooltip(catIndex, data);
        },
      },
      grid: {
        left: 56,
        right: 32,
        top: title ? 44 : 16,
        bottom: 32,
      },
      xAxis: {
        type: 'category',
        data: categories,
        axisLine: { lineStyle: { color: '#D1D5DB' } },
        axisLabel: { color: '#374151', fontSize: 12 },
        axisTick: { show: false },
      },
      yAxis: {
        type: 'value',
        name: yLabel,
        min: yMin - padding,
        max: yMax + padding,
        nameTextStyle: { color: '#6B7280', fontSize: 12 },
        axisLabel: { color: '#6B7280', fontSize: 12 },
        splitLine: { lineStyle: { color: '#F3F4F6', type: 'dashed' } },
      },
      series: [
        {
          type: 'custom',
          name: 'Box Plot',
          data: boxSeriesData,
          renderItem,
          encode: { x: [0], y: [1] },
          tooltip: {
            formatter: (params: { data: number[] }) => {
              const catIndex = params.data?.[0];
              if (catIndex === undefined) return '';
              return formatTooltip(catIndex, data);
            },
          },
        },
        ...outlierSeriesList,
      ],
    } as EChartsOption;
  }, [data, palette, title, yLabel]);

  if (!data || data.length === 0) {
    return (
      <div
        style={{
          height,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          color: '#9CA3AF',
        }}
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
