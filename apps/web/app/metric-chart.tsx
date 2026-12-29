"use client";

import { useEffect, useRef } from "react";
import * as echarts from "echarts/core";
import { LineChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import {
  basisRuns, chartSlots, dateLabel, displayValue, periodKey, pointBasis, statusLabel, type ChartPoint,
} from "./metric-format";

echarts.use([LineChart, GridComponent, TooltipComponent, CanvasRenderer]);

// Chart coordinates may round. The table and CSV carry the exact values.
function chartValue(value: string, unit: string) {
  return Number(value) * (unit === "USD" ? 1e-6 : unit === "fraction" ? 100 : 1);
}

function axisLabel(value: number, unit: string) {
  const amount = Math.abs(value).toLocaleString("en-US", { maximumFractionDigits: 2 });
  const sign = value < 0 ? "−" : "";
  if (unit === "USD") return `${sign}$${amount}M`;
  if (unit === "JPY_millions") return `${sign}¥${amount}M`;
  if (unit === "GBP_millions") return `${sign}£${amount}M`;
  return `${sign}${amount}${unit === "fraction" ? "%" : "×"}`;
}

export function MetricChart({ points, unit, name, selected, onPoint }: {
  points: ChartPoint[]; unit: string; name: string; selected?: string; onPoint?: (period: string) => void;
}) {
  const target = useRef<HTMLDivElement>(null);
  const select = useRef(onPoint);
  useEffect(() => { select.current = onPoint; }, [onPoint]);
  useEffect(() => {
    if (!target.current) return;
    const node = target.current;
    const chart = echarts.init(node);
    const slots = chartSlots(points);
    chart.setOption({
      animation: false,
      grid: { left: unit === "JPY_millions" ? 92 : 68, right: 24, top: 24, bottom: 44 },
      tooltip: { trigger: "axis", formatter: (items: unknown) => {
        const { dataIndex } = (items as { dataIndex: number }[])[0];
        const { label, point } = slots[dataIndex];
        const content = document.createElement("div");
        content.className = "chart-tooltip";
        content.textContent = point ? [
          `${label} · ends ${dateLabel(point.period_end)}`,
          `${name}: ${point.value === null ? statusLabel(point.status) : displayValue(point.value, unit, true)}`,
          pointBasis(point),
        ].join("\n") : `${label}\nNo filing period in this dataset`;
        return content;
      } },
      xAxis: {
        type: "category", boundaryGap: true, data: slots.map(({ label }) => label),
        axisLabel: { color: "#64748b", fontSize: 12, hideOverlap: true, margin: 13 },
        axisTick: { show: false }, axisLine: { onZero: false, lineStyle: { color: "#d9e1e7" } },
      },
      yAxis: {
        type: "value", axisLabel: { color: "#64748b", fontSize: 12, formatter: (value: number) => axisLabel(value, unit) },
        splitLine: { lineStyle: { color: "#e8eef1", type: "dashed" } },
      },
      // Each reporting basis gets its own line. Withheld and absent periods break the line.
      series: basisRuns(points).map((run, index) => ({
        type: "line", name, connectNulls: false,
        data: slots.map(({ point }) => point && point.value !== null && run.points.includes(point)
          ? chartValue(point.value, unit) : null),
        symbol: "circle", lineStyle: { width: 2.6 },
        symbolSize: (_: unknown, { dataIndex }: { dataIndex: number }) => {
          const { point } = slots[dataIndex];
          return point && periodKey(point) === selected ? 13 : 7;
        },
        itemStyle: { color: index % 2 === 0 ? "#087f73" : "#4268b7" },
        areaStyle: { color: index % 2 === 0 ? "#e3f4ee" : "#edf2fd", opacity: 0.45 },
      })),
    });
    // Accept a click anywhere in a period's column so small markers stay easy to select.
    chart.getZr().on("click", ({ offsetX, offsetY }) => {
      if (!chart.containPixel("grid", [offsetX, offsetY])) return;
      const [index] = chart.convertFromPixel("grid", [offsetX, offsetY]);
      const point = slots[Math.round(index)]?.point;
      if (point) select.current?.(periodKey(point));
    });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(node);
    return () => { observer.disconnect(); chart.dispose(); };
  }, [points, unit, name, selected]);
  return <div ref={target} className="chart" aria-hidden="true" data-testid="metric-chart" />;
}
