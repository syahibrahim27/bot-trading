"use client";

import { createChart, type IChartApi } from "lightweight-charts";
import { useEffect, useRef } from "react";

export type CandlePoint = {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
};

export function CandleChart({ data }: { data: CandlePoint[] }) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (!containerRef.current) return;
    const chart: IChartApi = createChart(containerRef.current, {
      height: 320,
      layout: { background: { color: "transparent" }, textColor: "#cbd5e1" },
      grid: { vertLines: { color: "#263142" }, horzLines: { color: "#263142" } }
    });
    const series = chart.addCandlestickSeries();
    series.setData(data);
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [data]);
  return <div ref={containerRef} className="h-80 w-full" />;
}
