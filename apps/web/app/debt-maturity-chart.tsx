"use client";

import { useEffect, useRef } from "react";
import * as echarts from "echarts/core";
import { BarChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";

echarts.use([BarChart, GridComponent, TooltipComponent, CanvasRenderer]);

export type MaturityPoint = { year: number; thereafter: boolean; amount: number | null };
const millions = new Intl.NumberFormat("en-US", { maximumFractionDigits: 6 });

export function DebtMaturityChart({ points }: { points: MaturityPoint[] }) {
  const target = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = target.current;
    if (!node) return;
    const chart = echarts.init(node);
    chart.setOption({
      animation: false,
      grid: { left: 67, right: 13, top: 14, bottom: 34 },
      tooltip: {
        trigger: "axis",
        confine: true,
        renderMode: "richText",
        valueFormatter: (value: unknown) =>
          typeof value === "number" ? `$${millions.format(value)}M` : "Unquantified",
      },
      xAxis: {
        type: "category",
        data: points.map(({ year, thereafter }) => thereafter ? `${year}+` : String(year)),
        axisLabel: { color: "#415870", hideOverlap: true, fontSize: 11 },
        axisTick: { show: false },
        axisLine: { lineStyle: { color: "#cbd8e1" } },
      },
      yAxis: {
        type: "value",
        min: 0,
        splitNumber: 4,
        axisLabel: { color: "#415870", formatter: "${value}M", fontSize: 11 },
        splitLine: { lineStyle: { color: "#e5edf3", type: "dashed" } },
      },
      series: [{
        name: "Disclosed principal",
        type: "bar",
        barMaxWidth: 53,
        data: points.map(({ amount, thereafter }) => amount === null ? null : ({
          value: amount / 1e6,
          itemStyle: { color: thereafter ? "#58728e" : "#08766c", borderRadius: [3, 3, 0, 0] },
        })),
      }],
    });

    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(node);
    return () => { observer.disconnect(); chart.dispose(); };
  }, [points]);

  return <div className="debt-chart" ref={target} aria-hidden="true" data-testid="debt-maturity-chart" />;
}
