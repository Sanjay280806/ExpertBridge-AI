"use client";

import { useId, useState } from "react";

/**
 * One series of bars, one hue, so it needs no legend: the title names it. Thin bars with a 2px gap
 * and a rounded data end, a recessive baseline, a value on hover or focus, and the same numbers as
 * a table for screen readers and anyone who prefers one.
 */
export function BarChart({
  title,
  data,
  unit,
}: {
  title: string;
  data: { label: string; value: number }[];
  unit: string;
}) {
  const [active, setActive] = useState<number | null>(null);
  const tableId = useId();
  const max = Math.max(1, ...data.map((item) => item.value));
  const height = 140;
  if (!data.length) {
    return <p className="text-sm text-muted-foreground">Nothing in this period yet.</p>;
  }
  return (
    <figure className="space-y-2">
      <figcaption className="text-sm font-medium">{title}</figcaption>
      <div className="relative">
        <div
          className="flex items-end gap-0.5 border-b border-border"
          style={{ height }}
          role="img"
          aria-label={`${title}. The numbers are in the table below.`}
          aria-describedby={tableId}
        >
          {data.map((item, index) => (
            <button
              key={item.label}
              type="button"
              aria-label={`${item.label}: ${item.value} ${unit}`}
              className="group flex h-full min-w-2 flex-1 items-end outline-none"
              onMouseEnter={() => setActive(index)}
              onMouseLeave={() => setActive(null)}
              onFocus={() => setActive(index)}
              onBlur={() => setActive(null)}
            >
              <span
                className="block w-full max-w-10 rounded-t-[4px] bg-primary/80 group-hover:bg-primary group-focus-visible:bg-primary"
                style={{ height: `${(item.value / max) * 100}%`, minHeight: item.value ? 2 : 0 }}
              />
            </button>
          ))}
        </div>
        {active !== null && data[active] && (
          <div
            role="status"
            className="pointer-events-none absolute -top-2 right-0 rounded-md border bg-popover px-2 py-1 text-xs shadow-sm"
          >
            {data[active].label}:{" "}
            <span className="font-semibold tabular-nums">{data[active].value}</span> {unit}
          </div>
        )}
        <div className="mt-1 flex justify-between text-xs text-muted-foreground">
          <span>{data[0]?.label}</span>
          <span>{data.at(-1)?.label}</span>
        </div>
      </div>
      <details>
        <summary className="cursor-pointer text-xs text-muted-foreground">Show as table</summary>
        <table id={tableId} className="mt-2 w-full text-sm">
          <tbody>
            {data.map((item) => (
              <tr key={item.label} className="border-b last:border-0">
                <th scope="row" className="py-1 text-left font-normal">
                  {item.label}
                </th>
                <td className="py-1 text-right tabular-nums">{item.value}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
