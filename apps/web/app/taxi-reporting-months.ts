export const TAXI_REPORTING_MONTHS = ["2024-01", "2024-02"] as const;
export type TaxiMonth = typeof TAXI_REPORTING_MONTHS[number];
export const DEFAULT_TAXI_MONTH = TAXI_REPORTING_MONTHS[0];

export function isTaxiMonth(value: string): value is TaxiMonth {
  return TAXI_REPORTING_MONTHS.some(month => month === value);
}

export function taxiAssistantHref(month: TaxiMonth): string {
  return month === DEFAULT_TAXI_MONTH ? "/metrics-assistant" : `/metrics-assistant?month=${month}`;
}

export function taxiMonthName(month: string, includeYear = false): string {
  return new Intl.DateTimeFormat("en-US", {
    month: "long", year: includeYear ? "numeric" : undefined, timeZone: "UTC",
  }).format(new Date(month + "-01T00:00:00Z"));
}
