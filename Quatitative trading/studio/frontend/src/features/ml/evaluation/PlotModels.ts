import type {ChartModel,SvgShape} from './Evaluation';
import {finiteNumber as finite} from '../../../shared/format';
interface InputPoint{x:number;y:number|null;title?:string;r?:number}
interface PlotPoint extends InputPoint{y:number}
interface PlotSeries{name:string;className?:string;dotClass?:string;line?:boolean;points:InputPoint[]}
interface EpochOptions{series:PlotSeries[];bestEpoch?:number|null;xLabel?:string;yLabel?:string;ariaLabel?:string}
interface LineOptions{series:PlotSeries[];width?:number;height?:number;xMin?:number;xMax?:number;xTickValues?:number[];xTickLabels?:string[];xAxisLabel?:string;yAxisLabel?:string;ariaLabel?:string;yMinPad?:number;refX?:number|null}
interface ForecastRow{unit?:string;date?:string;target_date?:string;name?:string;symbol?:string;reference_value?:unknown;reference_close?:unknown;predicted_value?:unknown;actual_value?:unknown;predicted_close?:unknown;actual_close?:unknown;predicted_relative_move?:unknown;actual_relative_move?:unknown;predicted_return?:unknown;actual_return?:unknown}
function isPlotPoint(point:InputPoint):point is PlotPoint{return Number.isFinite(point.x)&&Number.isFinite(point.y)}
  function fmtSig(value:unknown, digits = 4) {
    const parsed = finite(value);
    if (parsed === null) return "-";
    if (parsed === 0) return "0";
    const abs = Math.abs(parsed);
    if (abs >= 10000) return `${(parsed / 1000).toFixed(1)}k`;
    if (abs >= 100) return parsed.toFixed(1);
    if (abs >= 10) return parsed.toFixed(2);
    if (abs >= 1) return parsed.toFixed(3);
    if (abs >= 0.01) return parsed.toFixed(4);
    return parsed.toPrecision(digits);
  }
  function niceTicks(min:number, max:number, target = 5) {
    let lo = Number.isFinite(min) ? min : 0;
    let hi = Number.isFinite(max) ? max : 1;
    if (lo === hi) {
      const pad = Math.abs(lo) > 1e-9 ? Math.abs(lo) * 0.1 : 1;
      lo -= pad;
      hi += pad;
    }
    const span = hi - lo;
    const rawStep = span / Math.max(1, target - 1);
    const magnitude = Math.pow(10, Math.floor(Math.log10(rawStep)));
    const normalized = rawStep / magnitude;
    const step = (normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 2.5 ? 2.5 : normalized <= 5 ? 5 : 10) * magnitude;
    const start = Math.floor(lo / step) * step;
    const end = Math.ceil(hi / step) * step;
    const ticks = [];
    for (let value = start; value <= end + step * 1e-6; value += step) ticks.push(Number(value.toPrecision(12)));
    return { ticks, min: start, max: end, step };
  }
  function tickIndexes(count:number, maxTicks = 6) {
    if (count <= 0) return [];
    if (count <= maxTicks) return Array.from({ length: count }, (_, index) => index);
    const result = new Set([0, count - 1]);
    for (let i = 1; i < maxTicks - 1; i += 1) result.add(Math.round((i * (count - 1)) / (maxTicks - 1)));
    return [...result].sort((a, b) => a - b);
  }
  function samplePoints<T>(points:T[], maxPoints = 320) {
    if (points.length <= maxPoints) return points;
    const result = [];
    const step = (points.length - 1) / (maxPoints - 1);
    for (let i = 0; i < maxPoints; i += 1) result.push(points[Math.round(i * step)]);
    return result;
  }
  function chartSvgOpen(width:number, height:number, ariaLabel:string):ChartModel {
    return {width,height,ariaLabel,shapes:[]};
  }
  // Reserve both endpoints before placing interior labels. Epochs can be
  // unevenly spaced even when we sample the same number of points per tick.
  function chartXLabels(ticks:number[], sx:(x:number)=>number, format:(tick:number,index:number)=>string|number, y:number):SvgShape[] {
    const labels = ticks.map((tick, i) => {
      const text = String(format(tick, i));
      const width = text.length * 7;
      const x = sx(tick);
      const offset = i === 0 ? 0 : i === ticks.length - 1 ? width : width / 2;
      return {text, left:x - offset, right:x - offset + width, x, anchor:(i === 0 ? "start" : i === ticks.length - 1 ? "end" : "middle") as "start"|"end"|"middle"};
    });
    let right = -Infinity;
    return labels.map(({text, left, right:end, x, anchor}, i):SvgShape|null => {
      if (left < right + 8 || (i > 0 && i < labels.length - 1 && end + 8 > labels.at(-1)!.left)) return null;
      right = end;
      return {tag:"text",attrs:{className:"ml-svg-tick", x:(x.toFixed(1)), y:(y), textAnchor:(anchor)},text:(text)};
    }).filter((row):row is SvgShape=>row!==null);
  }
  export function epochLineChartSvg({ series, bestEpoch, xLabel = "Epoch", yLabel = "Loss", ariaLabel = "Loss curve" }:EpochOptions):ChartModel|null {
    const width = 720;
    const height = 272;
    const margin = { left: 88, right: 16, top: 18, bottom: 42 };
    const plotW = width - margin.left - margin.right;
    const plotH = height - margin.top - margin.bottom;
    const prepared = series.map((entry) => ({
      ...entry,
      points: samplePoints(entry.points.filter(isPlotPoint)),
    }));
    const all = prepared.flatMap((entry) => entry.points);
    if (!all.length) return null;
    const xValues = all.map((point) => point.x);
    const yValues = all.map((point) => point.y);
    const xMin = Math.min(...xValues);
    const xMax = Math.max(...xValues);
    const yTicks = niceTicks(Math.min(...yValues), Math.max(...yValues), 5);
    const xSpan = xMax - xMin || 1;
    const ySpan = yTicks.max - yTicks.min || 1;
    const sx = (x:number) => margin.left + ((x - xMin) / xSpan) * plotW;
    const sy = (y:number) => margin.top + plotH - ((y - yTicks.min) / ySpan) * plotH;
    const primary = prepared.reduce<typeof prepared[number]|null>((best, entry) => (entry.points.length > (best?.points?.length || 0) ? entry : best), null);
    const xsUnique = [...new Set((primary || prepared[0]).points.map((point) => point.x))].sort((a, b) => a - b);
    const xTickList = tickIndexes(xsUnique.length, 6).map((index) => xsUnique[index]);
    const model = chartSvgOpen(width, height, ariaLabel);
    const parts = model.shapes;
    for (const tick of yTicks.ticks) {
      const y = sy(tick);
      parts.push({tag:"line",attrs:{className:"ml-svg-grid", x1:(margin.left), x2:(width - margin.right), y1:(y.toFixed(1)), y2:(y.toFixed(1))}});
      parts.push({tag:"text",attrs:{className:"ml-svg-tick", x:(margin.left - 7), y:((y + 3.2).toFixed(1)), textAnchor:"end"},text:(fmtAxis(tick))});
    }
    for (const tick of xTickList) {
      const x = sx(tick);
      parts.push({tag:"line",attrs:{className:"ml-svg-grid", x1:(x.toFixed(1)), x2:(x.toFixed(1)), y1:(margin.top), y2:(margin.top + plotH)}});
    }
    parts.push(...chartXLabels(xTickList, sx, tick => Math.round(tick * 100) / 100, margin.top + plotH + 16));
    parts.push({tag:"line",attrs:{className:"ml-svg-axis", x1:(margin.left), x2:(margin.left), y1:(margin.top), y2:(margin.top + plotH)}});
    parts.push({tag:"line",attrs:{className:"ml-svg-axis", x1:(margin.left), x2:(width - margin.right), y1:(margin.top + plotH), y2:(margin.top + plotH)}});
    parts.push({tag:"text",attrs:{className:"ml-svg-axis-label", x:(margin.left + plotW / 2), y:(height - 6), textAnchor:"middle"},text:(xLabel)});
    parts.push({tag:"text",attrs:{className:"ml-svg-axis-label", x:"13", y:(margin.top + plotH / 2), textAnchor:"middle", transform:"rotate(-90 13 " + (margin.top + plotH / 2) + ")"},text:(yLabel)});
    if (typeof bestEpoch==="number" && Number.isFinite(bestEpoch) && bestEpoch >= xMin && bestEpoch <= xMax) {
      const x = sx(bestEpoch);
      parts.push({tag:"line",attrs:{className:"ml-ref-line", x1:(x.toFixed(1)), x2:(x.toFixed(1)), y1:(margin.top), y2:(margin.top + plotH)}});
      const anchor = x > width - 120 ? "end" : "start";
      parts.push({tag:"text",attrs:{className:"ml-chart-annotation", x:((x + (anchor === "end" ? -4 : 4)).toFixed(1)), y:(margin.top - 5), textAnchor:(anchor)},text:"best " + (String(Math.round(bestEpoch * 100) / 100))});
    }
    for (const entry of prepared) {
      if (!entry.points.length) continue;
      if (entry.points.length > 1) {
        const pointsAttr = entry.points.map((point) => `${sx(point.x).toFixed(1)},${sy(point.y).toFixed(1)}`).join(" ");
        parts.push({tag:"polyline",attrs:{className:(entry.className), points:(pointsAttr)}});
      }
      for (const point of entry.points) {
        const cx = sx(point.x);
        const cy = sy(point.y);
        const title = `${entry.name} | ${xLabel.toLowerCase()} ${point.x} | ${yLabel.toLowerCase()} ${fmtSig(point.y, 4)}`;
        parts.push({tag:"circle",attrs:{className:(entry.dotClass), cx:(cx.toFixed(1)), cy:(cy.toFixed(1)), r:(entry.points.length > 120 ? 1.5 : 2.2)},title:(title)});
      }
    }
    return model;
  }
  export function fmtAxis(value:unknown) {
    const parsed = finite(value);
    if (parsed === null) return "";
    if (parsed === 0) return "0";
    const abs = Math.abs(parsed);
    if (abs >= 1000) return `${(parsed / 1000).toFixed(abs >= 10000 ? 0 : 1)}k`;
    if (abs >= 100) return parsed.toFixed(0);
    if (abs >= 10) return parsed.toFixed(1);
    if (abs >= 1) return parsed.toFixed(2);
    if (abs >= 0.01) return parsed.toFixed(3);
    return parsed.toPrecision(3);
  }
  function lineChartSvg({ width = 720, height = 272, series, xMin, xMax, xTickValues, xTickLabels, xAxisLabel, yAxisLabel, ariaLabel, yMinPad = 0.06, refX = null }:LineOptions):ChartModel|null {
    const margin = { left: 88, right: 16, top: 18, bottom: 44 };
    const plotW = width - margin.left - margin.right;
    const plotH = height - margin.top - margin.bottom;
    const valid = series.map((entry) => ({ ...entry, points: entry.points.filter(isPlotPoint) }));
    const all = valid.flatMap((entry) => entry.points);
    if (!all.length) return null;
    const loX = typeof xMin==="number" && Number.isFinite(xMin) ? xMin : Math.min(...all.map((point) => point.x));
    const hiX = typeof xMax==="number" && Number.isFinite(xMax) ? xMax : Math.max(...all.map((point) => point.x));
    const xSpan = hiX - loX || 1;
    const yRawMin = Math.min(...all.map((point) => point.y));
    const yRawMax = Math.max(...all.map((point) => point.y));
    const yPad = (yRawMax - yRawMin || Math.abs(yRawMax) || 1) * yMinPad;
    const yTicks = niceTicks(yRawMin - yPad, yRawMax + yPad, 5);
    const ySpan = yTicks.max - yTicks.min || 1;
    const sx = (x:number) => margin.left + ((x - loX) / xSpan) * plotW;
    const sy = (y:number) => margin.top + plotH - ((y - yTicks.min) / ySpan) * plotH;
    const model = chartSvgOpen(width, height, ariaLabel || "Chart");
    const parts = model.shapes;
    for (const tick of yTicks.ticks) {
      const y = sy(tick);
      parts.push({tag:"line",attrs:{className:"ml-svg-grid", x1:(margin.left), x2:(width - margin.right), y1:(y.toFixed(1)), y2:(y.toFixed(1))}});
      parts.push({tag:"text",attrs:{className:"ml-svg-tick", x:(margin.left - 7), y:((y + 3.2).toFixed(1)), textAnchor:"end"},text:(fmtAxis(tick))});
    }
    const ticks = Array.isArray(xTickValues) && xTickValues.length ? xTickValues : [loX, loX + xSpan / 2, hiX];
    ticks.forEach((tick) => {
      const x = sx(tick);
      parts.push({tag:"line",attrs:{className:"ml-svg-grid", x1:(x.toFixed(1)), x2:(x.toFixed(1)), y1:(margin.top), y2:(margin.top + plotH)}});
    });
    parts.push(...chartXLabels(ticks, sx, (tick, i) => xTickLabels?.[i] ?? tick, margin.top + plotH + 16));
    if (typeof refX==="number" && Number.isFinite(refX) && refX >= loX && refX <= hiX) {
      const x = sx(refX);
      parts.push({tag:"line",attrs:{className:"ml-ref-line", x1:(x.toFixed(1)), x2:(x.toFixed(1)), y1:(margin.top), y2:(margin.top + plotH)},title:"Zero residual"});
    }
    parts.push({tag:"line",attrs:{className:"ml-svg-axis", x1:(margin.left), x2:(margin.left), y1:(margin.top), y2:(margin.top + plotH)}});
    parts.push({tag:"line",attrs:{className:"ml-svg-axis", x1:(margin.left), x2:(width - margin.right), y1:(margin.top + plotH), y2:(margin.top + plotH)}});
    parts.push({tag:"text",attrs:{className:"ml-svg-axis-label", x:(margin.left + plotW / 2), y:(height - 6), textAnchor:"middle"},text:(xAxisLabel || "")});
    parts.push({tag:"text",attrs:{className:"ml-svg-axis-label", x:"13", y:(margin.top + plotH / 2), textAnchor:"middle", transform:"rotate(-90 13 " + (margin.top + plotH / 2) + ")"},text:(yAxisLabel || "")});
    for (const entry of valid) {
      if (!entry.points.length) continue;
      if (entry.points.length > 1 && entry.line !== false) {
        const pointsAttr = entry.points.map((point) => `${sx(point.x).toFixed(1)},${sy(point.y).toFixed(1)}`).join(" ");
        parts.push({tag:"polyline",attrs:{className:(entry.className || "ml-line-train"), points:(pointsAttr)}});
      }
      const dotClass = entry.dotClass || "ml-dot-train";
      for (const point of entry.points) {
        parts.push({tag:"circle",attrs:{className:(dotClass), cx:(sx(point.x).toFixed(1)), cy:(sy(point.y).toFixed(1)), r:(point.r || 2.6)},title:(point.title || entry.name)});
      }
    }
    return model;
  }
  export function stockPriceChartSvg(rows:ForecastRow[],fmtNum:(value:unknown,digits:number)=>string):ChartModel|null {
    if (!rows.length) return null;
    const excess = rows[0].unit === "decimal_excess_return";
    const percent = (value:unknown) => finite(value) === null ? null : 100 * Number(value);
    const points = rows.map((row, index) => ({ ...row, x: index,
      refPlot: row.reference_value ?? row.reference_close,
      predPlot: excess ? percent(row.predicted_value) : row.unit === "decimal_return" ? row.predicted_close : (row.predicted_value ?? row.predicted_close),
      actualPlot: excess ? percent(row.actual_value) : row.unit === "decimal_return" ? row.actual_close : (row.actual_value ?? row.actual_close) }));
    const yearSet = new Set(points.map((row) => String(row.date || "").slice(0, 4)));
    const labelFor = (date:unknown, index:number) => {
      const text = String(date || "");
      if (!text) return String(index);
      return yearSet.size > 1 ? text.slice(2) : text.slice(5);
    };
    const xTickValues = tickIndexes(points.length, 6).map((index) => index);
    const xTickLabels = xTickValues.map((index) => labelFor(points[index].date, index));
    const build = (key:"refPlot"|"predPlot"|"actualPlot", name:string, className:string, dotClass:string) => ({
      name, className, dotClass,
      points: points.map((row) => {
        const value = finite(row[key]);
        if (value === null) return { x: row.x, y: NaN };
        return { x: row.x, y: value, title: `${row.date}${row.target_date ? ` -> ${row.target_date}` : ""} | ${name} ${fmtNum(row[key], 2)}` };
      }),
    });
    return lineChartSvg({
      series: [
        ...excess ? [] : [build("refPlot", "Reference price", "ml-line-ref", "ml-dot-ref")],
        build("predPlot", excess ? "Predicted excess (%)" : "Predicted target price", "ml-line-pred", "ml-dot-pred"),
        build("actualPlot", excess ? "Actual excess (%)" : "Actual target price", "ml-line-actual", "ml-dot-actual"),
      ],
      xMin: 0, xMax: Math.max(0, points.length - 1), xTickValues, xTickLabels,
      xAxisLabel: "Forecast session",
      yAxisLabel: excess ? "Excess return (%)" : "Model adjusted price",
      ariaLabel: excess ? "Predicted and actual excess returns" : "Per-stock reference, predicted and actual target prices",
    });
  }
  export function scatterChartSvg(rows:ForecastRow[]):ChartModel|null {
    const data = rows.map((row) => ({
      ...row,
      px: finite(row.predicted_relative_move ?? row.predicted_return) === null ? NaN : Number(row.predicted_relative_move ?? row.predicted_return) * 100,
      py: finite(row.actual_relative_move ?? row.actual_return) === null ? NaN : Number(row.actual_relative_move ?? row.actual_return) * 100,
    })).filter((row) => Number.isFinite(row.px) && Number.isFinite(row.py));
    if (!data.length) return null;
    const width = 720;
    const height = 290;
    const margin = { left: 88, right: 16, top: 18, bottom: 44 };
    const plotW = width - margin.left - margin.right;
    const plotH = height - margin.top - margin.bottom;
    const values = data.flatMap((row) => [row.px, row.py]);
    const ticks = niceTicks(Math.min(...values), Math.max(...values), 5);
    const span = ticks.max - ticks.min || 1;
    const sx = (value:number) => margin.left + ((value - ticks.min) / span) * plotW;
    const sy = (value:number) => margin.top + plotH - ((value - ticks.min) / span) * plotH;
    const model = chartSvgOpen(width, height, "Predicted versus actual relative move scatter");
    const parts = model.shapes;
    for (const tick of ticks.ticks) {
      parts.push({tag:"line",attrs:{className:"ml-svg-grid", x1:(margin.left), x2:(width - margin.right), y1:(sy(tick).toFixed(1)), y2:(sy(tick).toFixed(1))}});
      parts.push({tag:"text",attrs:{className:"ml-svg-tick", x:(margin.left - 7), y:((sy(tick) + 3.2).toFixed(1)), textAnchor:"end"},text:(fmtAxis(tick)) + "%"});
      parts.push({tag:"line",attrs:{className:"ml-svg-grid", x1:(sx(tick).toFixed(1)), x2:(sx(tick).toFixed(1)), y1:(margin.top), y2:(margin.top + plotH)}});
    }
    parts.push(...chartXLabels(ticks.ticks, sx, tick => fmtAxis(tick) + "%", margin.top + plotH + 16));
    parts.push({tag:"line",attrs:{className:"ml-ref-line", x1:(sx(ticks.min).toFixed(1)), y1:(sy(ticks.min).toFixed(1)), x2:(sx(ticks.max).toFixed(1)), y2:(sy(ticks.max).toFixed(1))},title:"Perfect prediction (predicted = actual)"});
    parts.push({tag:"line",attrs:{className:"ml-svg-axis", x1:(margin.left), x2:(margin.left), y1:(margin.top), y2:(margin.top + plotH)}});
    parts.push({tag:"line",attrs:{className:"ml-svg-axis", x1:(margin.left), x2:(width - margin.right), y1:(margin.top + plotH), y2:(margin.top + plotH)}});
    parts.push({tag:"text",attrs:{className:"ml-svg-axis-label", x:(margin.left + plotW / 2), y:(height - 6), textAnchor:"middle"},text:"Predicted relative move (%)"});
    parts.push({tag:"text",attrs:{className:"ml-svg-axis-label", x:"13", y:(margin.top + plotH / 2), textAnchor:"middle", transform:"rotate(-90 13 " + (margin.top + plotH / 2) + ")"},text:"Actual relative move (%)"});
    for (const row of data) {
      const title = `${row.name || row.symbol} | ${row.date || ""} | predicted ${row.px.toFixed(2)}% | actual ${row.py.toFixed(2)}% | error ${(row.px - row.py).toFixed(2)}%`;
      parts.push({tag:"circle",attrs:{className:"ml-dot-pred", cx:(sx(row.px).toFixed(1)), cy:(sy(row.py).toFixed(1)), r:"2.6"},title:(title)});
    }
    return model;
  }
  export function residualHistogramSvg(rows:ForecastRow[]):ChartModel|null {
    const errors = rows.map((row) => {
      const predicted = finite(row.predicted_relative_move ?? row.predicted_return);
      const actual = finite(row.actual_relative_move ?? row.actual_return);
      return predicted === null || actual === null ? null : (predicted - actual) * 100;
    }).filter((value):value is number => value!==null && Number.isFinite(value));
    if (!errors.length) return null;
    const width = 720;
    const height = 280;
    const margin = { left: 88, right: 16, top: 18, bottom: 44 };
    const plotW = width - margin.left - margin.right;
    const plotH = height - margin.top - margin.bottom;
    let limit = Math.max(...errors.map((value) => Math.abs(value)));
    if (!(limit > 0)) limit = 1;
    limit *= 1.05;
    const binCount = 15;
    const binWidth = (limit * 2) / binCount;
    const bins = Array.from({ length: binCount }, (_, index) => ({
      from: -limit + index * binWidth, to: -limit + (index + 1) * binWidth, count: 0,
    }));
    for (const value of errors) {
      const index = Math.min(binCount - 1, Math.max(0, Math.floor((value + limit) / binWidth)));
      bins[index].count += 1;
    }
    const maxCount = Math.max(1, ...bins.map((bin) => bin.count));
    const yTicks = niceTicks(0, maxCount, 4);
    const yMax = Math.max(1, yTicks.max);
    const sx = (value:number) => margin.left + ((value + limit) / (limit * 2)) * plotW;
    const sy = (count:number) => margin.top + plotH - (count / yMax) * plotH;
    const model = chartSvgOpen(width, height, "Residual error histogram");
    const parts = model.shapes;
    for (const tick of yTicks.ticks) {
      parts.push({tag:"line",attrs:{className:"ml-svg-grid", x1:(margin.left), x2:(width - margin.right), y1:(sy(tick).toFixed(1)), y2:(sy(tick).toFixed(1))}});
      parts.push({tag:"text",attrs:{className:"ml-svg-tick", x:(margin.left - 7), y:((sy(tick) + 3.2).toFixed(1)), textAnchor:"end"},text:(String(Math.round(tick)))});
    }
    const xTickValues = [-limit, -limit / 2, 0, limit / 2, limit];
    for (const tick of xTickValues) {
      parts.push({tag:"line",attrs:{className:"ml-svg-grid", x1:(sx(tick).toFixed(1)), x2:(sx(tick).toFixed(1)), y1:(margin.top), y2:(margin.top + plotH)}});
    }
    parts.push(...chartXLabels(xTickValues, sx, tick => fmtAxis(tick) + "%", margin.top + plotH + 16));
    parts.push({tag:"line",attrs:{className:"ml-svg-axis", x1:(margin.left), x2:(margin.left), y1:(margin.top), y2:(margin.top + plotH)}});
    parts.push({tag:"line",attrs:{className:"ml-svg-axis", x1:(margin.left), x2:(width - margin.right), y1:(margin.top + plotH), y2:(margin.top + plotH)}});
    parts.push({tag:"text",attrs:{className:"ml-svg-axis-label", x:(margin.left + plotW / 2), y:(height - 6), textAnchor:"middle"},text:"Residual = predicted - actual relative move (%)"});
    parts.push({tag:"text",attrs:{className:"ml-svg-axis-label", x:"13", y:(margin.top + plotH / 2), textAnchor:"middle", transform:"rotate(-90 13 " + (margin.top + plotH / 2) + ")"},text:"Test rows"});
    bins.forEach((bin) => {
      if (!bin.count) return;
      const x = sx(bin.from) + 0.8;
      const w = Math.max(1, (bin.to - bin.from) / (limit * 2) * plotW - 1.6);
      const y = sy(bin.count);
      const h = Math.max(1, margin.top + plotH - y);
      const cls = (bin.from + bin.to) / 2 < 0 ? "ml-bar-neg" : "ml-bar-pos";
      parts.push({tag:"rect",attrs:{className:(cls), x:(x.toFixed(1)), y:(y.toFixed(1)), width:(w.toFixed(1)), height:(h.toFixed(1))},title:(`${fmtAxis(bin.from)}% to ${fmtAxis(bin.to)}% | ${bin.count} rows`)});
    });
    const mean = errors.reduce((sum, value) => sum + value, 0) / errors.length;
    if (Number.isFinite(mean) && mean >= -limit && mean <= limit) {
      const x = sx(mean);
      parts.push({tag:"line",attrs:{className:"ml-ref-line", x1:(x.toFixed(1)), x2:(x.toFixed(1)), y1:(margin.top), y2:(margin.top + plotH)},title:"Mean residual " + (fmtAxis(mean)) + "%"});
    }
    return model;
  }

