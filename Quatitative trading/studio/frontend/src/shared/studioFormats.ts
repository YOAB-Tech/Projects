import {finiteNumber,dateFormatter} from './format';
import type {Preferences} from '../features/settings/PreferencesController';
  export function numberValue(value:unknown, fallback = 0) {
    const number = Number(value);
    return Number.isFinite(number) ? number : fallback;
  }

export function createStudioFormats(preferences:()=>Preferences){
  const numberFormats = new Map<string,Intl.NumberFormat>();
  const integerFormat = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
  const moneyFormat = new Intl.NumberFormat("en-US", { style: "currency", currency: "CNY" });

  function formatNumber(value:unknown, digits = 2) {
    const number = finiteNumber(value);
    if (number === null) return "—";
    const compact = preferences().number_format === "compact" && Math.abs(number) >= 10_000;
    const key = `${digits}:${compact}`;
    if (!numberFormats.has(key)) {
      numberFormats.set(key, new Intl.NumberFormat("en-US", compact
        ? { notation: "compact", maximumFractionDigits: Math.max(1, digits - 1) }
        : { minimumFractionDigits: digits, maximumFractionDigits: digits }));
    }
    return numberFormats.get(key)!.format(number);
  }

  function formatInteger(value:unknown) {
    const number = finiteNumber(value);
    if (number === null) return "—";
    return integerFormat.format(number);
  }

  function formatMoney(value:unknown, compact = false) {
    const number = finiteNumber(value);
    if (number === null) return "—";
    if (compact && Math.abs(number) >= 1_000_000) {
      return `¥${(number / 1_000_000).toFixed(2)}m`;
    }
    if (compact && Math.abs(number) >= 100_000) {
      return `¥${(number / 1000).toFixed(1)}k`;
    }
    return moneyFormat.format(number);
  }

  function formatDate(value:unknown, includeTime = false) {
    return dateFormatter(preferences(), includeTime)(value);
  }

return {formatNumber,formatInteger,formatMoney,formatDate};
}
