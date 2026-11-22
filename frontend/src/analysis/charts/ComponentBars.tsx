import "../charts.css";
import { formatEuro, type Dec } from "../api";
import { COMPONENT_LABELS, COMPONENT_ORDER, num } from "./scale";

/**
 * Four small span bars (low-high per cost component) on one shared, zero-anchored scale.
 * The widest span is marked as the main driver of the price risk.
 */
export function ComponentBars({ bounds }: { bounds: Record<string, [Dec, Dec]> }) {
  const rows = COMPONENT_ORDER.map((key) => {
    const pair = bounds[key];
    const lo = pair ? num(pair[0]) : null;
    const hi = pair ? num(pair[1]) : null;
    return { key, pair, lo, hi, span: lo !== null && hi !== null ? Math.max(0, hi - lo) : null };
  });
  const values = rows.flatMap((r) => [r.lo, r.hi]).filter((v): v is number => v !== null);
  const d0 = Math.min(0, ...values);
  const d1 = Math.max(0, ...values) || 1;
  const pct = (v: number) => `${(((v - d0) / (d1 - d0)) * 100).toFixed(3)}%`;
  const widest = rows.reduce<number>((m, r) => Math.max(m, r.span ?? 0), 0);

  return (
    <figure className="viz-root component-bars">
      <figcaption>Kostentreiber je Einheit (Spanne unten bis oben)</figcaption>
      <ul>
        {rows.map((row) => {
          const label = COMPONENT_LABELS[row.key];
          const known = row.lo !== null && row.hi !== null;
          const driver = known && widest > 0 && row.span === widest;
          const text = known ? `${formatEuro(row.pair![0])} bis ${formatEuro(row.pair![1])}` : "unbekannt";
          return (
            <li key={row.key} className={driver ? "component-bars__row is-driver" : "component-bars__row"}>
              <span className="component-bars__label">{label}</span>
              <svg role="img" aria-label={`${label}: ${text}`} width="100%" height="14" className="component-bars__svg">
                <line x1="0%" x2="100%" y1="7" y2="7" className={known ? "viz-rail" : "viz-rail viz-rail--unknown"} />
                {known &&
                  (row.span! > 0 ? (
                    <rect x={pct(row.lo!)} width={pct(d0 + row.span!)} y="2" height="10" rx="4" className="component-bars__span" />
                  ) : (
                    <circle cx={pct(row.lo!)} cy="7" r="4" className="component-bars__span" />
                  ))}
              </svg>
              <span className="component-bars__value">
                {text}
                {driver && <em> Haupttreiber</em>}
              </span>
            </li>
          );
        })}
      </ul>
    </figure>
  );
}
