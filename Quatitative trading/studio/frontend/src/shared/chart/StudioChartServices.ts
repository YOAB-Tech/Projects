import type {Preferences} from '../../features/settings/PreferencesController';
import {numberValue} from '../studioFormats';
interface TooltipSeries{applyOptions:(o:{lastValueVisible:boolean})=>void;options:()=>{lineColor?:string;color?:string}}
interface TooltipEvent{point?:{x:number;y:number};time?:string;seriesData:Map<TooltipSeries,{value?:number}>}
interface TooltipChart{chartElement:()=>HTMLElement;timeScale:()=>{width:()=>number};subscribeCrosshairMove:(handler:(e:TooltipEvent)=>void)=>void;unsubscribeCrosshairMove:(handler:(e:TooltipEvent)=>void)=>void}
  export function cssColor(name:string, fallback = "#e8a35d") {
    const value = getComputedStyle(document.documentElement)
      .getPropertyValue(name)
      .trim();
    return value || fallback;
  }

  export function seriesColor(index:number) {
    return cssColor(`--chart-series-${index}`, "#e8a35d");
  }

  export function strategyColor(strategyId:unknown) {
    const palette = Array.from({length: 8}, (_, index) => seriesColor(index + 1));
    const key = String(strategyId || "unattributed");
    let hash = 0;
    for (let index = 0; index < key.length; index += 1) {
      hash = ((hash << 5) - hash + key.charCodeAt(index)) | 0;
    }
    return palette[Math.abs(hash) % palette.length];
  }

  export function createStudioChartOptions(preferences:()=>Preferences){return function chartOptions(container:HTMLElement, showTime:boolean) {
    const background = preferences().chart_background || cssColor("--bg", "#101114");
    const gridColor = preferences().chart_grid
      ? cssColor("--chart-grid-color", "rgba(126, 129, 128, .22)")
      : "rgba(0, 0, 0, 0)";
    const border = cssColor("--line", "#2a2e30");
    const muted = cssColor("--muted", "#918e86");
    const soft = cssColor("--text-soft", "#bcb7ab");
    const crosshairLabel = cssColor("--chart-crosshair-label", soft);
    const fontSize = numberValue(preferences().chart_font_size, 11);
    return {
      width: Math.max(100, container.clientWidth),
      height: Math.max(40, container.clientHeight),
      layout: {
        background: { color: background },
        textColor: muted,
        fontFamily: cssColor("--mono", '"Cascadia Mono", Consolas, monospace'),
        fontSize,
      },
      grid: {
        vertLines: { color: gridColor },
        horzLines: { color: gridColor },
      },
      crosshair: {
        mode: 1,
        vertLine: { color: preferences().crosshair_color, width: 1, style: 3, labelBackgroundColor: crosshairLabel },
        horzLine: { color: preferences().crosshair_color, width: 1, style: 3, labelBackgroundColor: crosshairLabel },
      },
      rightPriceScale: {
        borderColor: border,
        scaleMargins: { top: 0.12, bottom: 0.1 },
      },
      timeScale: {
        borderColor: border,
        visible: showTime,
        timeVisible: false,
        lockVisibleTimeRangeOnResize: true,
        rightOffset: 2,
        minBarSpacing: 0.15,
      },
      handleScroll: { mouseWheel: true, pressedMouseMove: true },
      handleScale: { mouseWheel: true, pinch: true, axisPressedMouseMove: true },
      localization: { locale: "en-GB" },
    };
  }

}
  export function bindStudioChartValues(chart:TooltipChart, entries:[TooltipSeries,string][], format:(value:unknown)=>string) {
    const tip = document.createElement("div");
    tip.className = "chart-values";
    tip.hidden = true;
    const date = document.createElement("time");
    tip.append(date);
    const rows = entries.map(([series, label]) => {
      if (entries.length > 1) series.applyOptions({lastValueVisible:false});
      const row = document.createElement("div");
      const value = document.createElement("b");
      const options = series.options();
      row.style.borderColor = options.lineColor || options.color || "";
      row.append(label, value);
      tip.append(row);
      return {series, row, value};
    });
    // Keep the overlay inside the chart so chart.remove() disposes it too.
    const container = chart.chartElement();
    container.style.position = "relative";
    container.append(tip);
    const handler=({point,time,seriesData}:TooltipEvent)=>{
      if (!point || !time) {
        tip.hidden = true;
        return;
      }
      tip.classList.toggle("on-right", point.x < chart.timeScale().width() / 2);
      if (date.textContent === time && !tip.hidden) return;
      date.textContent = time;
      let visible = false;
      for (const {series, row, value} of rows) {
        const number = seriesData.get(series)?.value;
        row.hidden = !Number.isFinite(number);
        if (!row.hidden) {
          value.textContent = format(number);
          visible = true;
        }
      }
      tip.hidden = !visible;
    };
    chart.subscribeCrosshairMove(handler);
    return ()=>{chart.unsubscribeCrosshairMove(handler);tip.remove();};
  }

