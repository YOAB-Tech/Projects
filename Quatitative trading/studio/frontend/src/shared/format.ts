export function finiteNumber(value: unknown) {
  if (value === null || value === undefined || value === '') return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

export function formatPct(value: unknown, digits = 2, signed = false) {
  const numeric = finiteNumber(value);
  if (numeric === null) return '—';
  const number = numeric * 100;
  const sign = signed && number > 0 ? '+' : '';
  return `${sign}${number.toFixed(digits)}%`;
}

export function tone(value: unknown) {
  const number = finiteNumber(value);
  if (number === null) return 'neutral';
  if (number > 0) return 'positive';
  if (number < 0) return 'negative';
  return 'neutral';
}

// Create once per list render so every row uses the same locale and time zone.
export function dateFormatter(preferences: {date_format?: string; timezone?: string}, includeTime = false) {
  const locale = preferences.date_format === 'us' ? 'en-US' : 'en-GB';
  const timeZone = preferences.timezone === 'local' ? undefined : preferences.timezone;
  let formatter: Intl.DateTimeFormat;
  return (value: unknown) => {
    if (!value) return '—';
    const date = new Date(String(value).replace(' ', 'T'));
    if (Number.isNaN(date.getTime())) return String(value);
    formatter ??= new Intl.DateTimeFormat(locale, {
      year:'numeric', month:'2-digit', day:'2-digit',
      ...(timeZone ? {timeZone} : {}),
      ...(includeTime ? {hour:'2-digit', minute:'2-digit', hour12:false} : {}),
    });
    return formatter.format(date);
  };
}

export function statusLabel(status: string) {
  switch (status) {
    case 'completed': return 'Completed';
    case 'running': return 'Running · registry';
    case 'interrupted': return 'Interrupted';
    case 'failed': return 'Failed';
    case 'queued': return 'Queued';
    default: return 'Unknown';
  }
}
