// ECharts components (tree-shaken core, SVG renderer): AxisRadar, MarginalCurve, Scatter.
import ReactEChartsCore from "echarts-for-react/lib/core";
import { LineChart, RadarChart, ScatterChart } from "echarts/charts";
import { GridComponent, MarkLineComponent, MarkPointComponent, RadarComponent, TooltipComponent } from "echarts/components";
import * as echarts from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useReducedMotion } from "motion/react";
import { copy } from "../copy.fr";
import { fmtInt } from "../data/format";
import type { Axis } from "../data/types";

echarts.use([RadarChart, LineChart, ScatterChart, GridComponent, TooltipComponent, RadarComponent,
  MarkPointComponent, MarkLineComponent, SVGRenderer]);

const FONT = { fontFamily: "IBM Plex Sans", color: "#6B7270", fontSize: 12 };
const ACCENT = "#0E6E64";
const ORANGE = "#C25A2C";

function Chart({ option, height, label }: { option: object; height: number; label: string }) {
  const reduce = useReducedMotion();
  return (
    <div role="img" aria-label={label}>
      <ReactEChartsCore echarts={echarts} option={{ animation: !reduce, textStyle: FONT, ...option }}
                        style={{ height, width: "100%" }} opts={{ renderer: "svg" }} notMerge={false} />
    </div>
  );
}

const AXES: Axis[] = ["A", "B", "C", "D"];

export function AxisRadar({ values, median, name }: {
  values: Record<Axis, number>; median: Record<Axis, number>; name: string;
}) {
  const label = `${name} : ` + AXES.map((a) => `${copy.axes[a]} ${Math.round(values[a] * 100)}`).join(", ");
  return (
    <Chart height={260} label={label} option={{
      tooltip: { trigger: "item" },
      radar: {
        indicator: AXES.map((a) => ({ name: copy.axes[a], max: 1 })),
        radius: "68%", splitNumber: 4,
        axisName: { color: "#1B1F1E", fontSize: 12 },
        splitLine: { lineStyle: { color: "#E6E4DF" } }, splitArea: { show: false },
        axisLine: { lineStyle: { color: "#E6E4DF" } },
      },
      series: [{
        type: "radar",
        data: [
          { value: AXES.map((a) => median[a]), name: copy.commune.median,
            lineStyle: { color: "#9AA09E", type: "dashed", width: 1.5 }, itemStyle: { color: "#9AA09E" },
            areaStyle: { opacity: 0 }, symbol: "none" },
          { value: AXES.map((a) => values[a]), name,
            lineStyle: { color: ORANGE, width: 2 }, itemStyle: { color: ORANGE },
            areaStyle: { color: ORANGE, opacity: 0.18 }, symbolSize: 5 },
        ],
      }],
    }} />
  );
}

export function MarginalCurve({ curve, N, elbowN }: { curve: number[]; N: number; elbowN: number }) {
  const data = curve.map((v, i) => [i + 1, v]);
  return (
    <Chart height={170} label={`${copy.simulateur.curve}. ${N} centres : ${fmtInt(curve[N - 1])} habitants.`} option={{
      grid: { left: 44, right: 12, top: 30, bottom: 28 },
      xAxis: { type: "value", min: 0, max: curve.length, interval: 5, axisLine: { lineStyle: { color: "#E6E4DF" } },
               axisTick: { show: false }, splitLine: { show: false } },
      yAxis: { type: "value", axisLabel: { formatter: (v: number) => `${Math.round(v / 1e5) / 10} M` },
               splitLine: { lineStyle: { color: "#F0EEEA" } } },
      tooltip: { trigger: "axis", valueFormatter: (v: number) => fmtInt(v) },
      series: [{
        type: "line", data, showSymbol: false, smooth: false, lineStyle: { color: ACCENT, width: 2 },
        areaStyle: { color: ACCENT, opacity: 0.08 },
        markPoint: { symbol: "circle", symbolSize: 10, itemStyle: { color: ACCENT, borderColor: "#fff", borderWidth: 2 },
                     label: { show: false }, data: [{ coord: [N, curve[N - 1]] }],
                     animationDurationUpdate: 250 },
        markLine: { symbol: "none", silent: true, lineStyle: { color: "#9AA09E", type: "dashed" },
                    label: { formatter: copy.simulateur.elbow, color: "#6B7270", fontSize: 11, position: "end", align: "right", padding: [0, 4, 0, 0] },
                    data: [{ xAxis: elbowN }] },
      }],
    }} />
  );
}

export function Scatter({ points, xLabel, yLabel }: {
  points: { x: number; y: number; name: string; rural: boolean }[]; xLabel: string; yLabel: string;
}) {
  return (
    <Chart height={300} label={`${yLabel} en fonction de ${xLabel}, ${points.length} communes`} option={{
      grid: { left: 48, right: 16, top: 16, bottom: 44 },
      xAxis: { type: "value", name: xLabel, nameLocation: "middle", nameGap: 28, min: 0, max: 100,
               splitLine: { show: false } },
      yAxis: { type: "value", name: yLabel, nameLocation: "middle", nameGap: 34,
               splitLine: { lineStyle: { color: "#F0EEEA" } } },
      tooltip: { trigger: "item", formatter: (p: { data: { name: string; value: number[] } }) =>
        `${p.data.name}<br/>${copy.score(p.data.value[0])} · pauvreté ${p.data.value[1]} %` },
      series: [{
        type: "scatter", symbolSize: 7,
        data: points.map((p) => ({ name: p.name, value: [p.x, p.y],
          itemStyle: { color: p.rural ? ORANGE : ACCENT, opacity: 0.75 } })),
      }],
    }} />
  );
}
