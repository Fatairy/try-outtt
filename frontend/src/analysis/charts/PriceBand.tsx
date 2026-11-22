import "../charts.css";
import { formatEuro, type Dec } from "../api";
import { WARM_GAP, formatPercent, num, relativeGap, riskColor } from "./scale";

export interface PriceBandCaptions {
  low: string;
  fair: string;
  high: string;
}

const DEFAULT_CAPTIONS: PriceBandCaptions = { low: "unten", fair: "fair", high: "oben" };

/**
 * Horizontal low / fair / high band on a zero-anchored rail, so the band width reads as the
 * share of the price that is uncertain. Colour shifts cool -> warm with the relative gap.
 */
export function PriceBand({
  low,
  fair,
  high,
  label,
  captions = DEFAULT_CAPTIONS,
  variant = "compact",
}: {
  low: Dec | null;
  fair: Dec | null;
  high: Dec | null;
  label: string;
  captions?: PriceBandCaptions;
  variant?: "hero" | "compact";
}) {
  const lo = num(low);
  const hi = num(high);
  const mid = num(fair);
  const known = lo !== null && hi !== null && hi >= lo;
  const gap = known ? relativeGap(lo, hi, mid) : null;
  const color = riskColor(gap === null ? 0 : gap / WARM_GAP);

  // Zero-anchored domain (or the low end when negative), small headroom on the right.
  const d0 = known ? Math.min(0, lo) : 0;
  const d1 = known ? Math.max(hi, mid ?? hi) * 1.06 || 1 : 1;
  const pct = (v: number) => `${(((v - d0) / (d1 - d0)) * 96 + 2).toFixed(3)}%`;
  const width = (a: number, b: number) => `${(((b - a) / (d1 - d0)) * 96).toFixed(3)}%`;
  const height = variant === "hero" ? 40 : 28;
  const y = height / 2;
  const bandH = variant === "hero" ? 14 : 10;

  const aria = known
    ? `${label}: ${captions.low} ${formatEuro(low)}, ${captions.fair} ${formatEuro(fair)}, ${captions.high} ${formatEuro(high)}`
    : `${label}: Preisspanne unbekannt`;

  return (
    <figure className={`viz-root price-band price-band--${variant}`}>
      <svg role="img" aria-label={aria} width="100%" height={height} className="price-band__svg">
        <line x1="2%" x2="98%" y1={y} y2={y} className={known ? "viz-rail" : "viz-rail viz-rail--unknown"} />
        {known && (
          <>
            <rect
              data-testid="price-band-fill"
              data-x={pct(lo)}
              x={pct(lo)}
              y={y - bandH / 2}
              width={width(lo, hi)}
              height={bandH}
              rx={4}
              fill={color}
              className="price-band__fill"
            />
            <line x1={pct(lo)} x2={pct(lo)} y1={y - bandH / 2 - 4} y2={y + bandH / 2 + 4} className="price-band__tick" />
            <line x1={pct(hi)} x2={pct(hi)} y1={y - bandH / 2 - 4} y2={y + bandH / 2 + 4} className="price-band__tick" />
            {mid !== null && (
              <circle data-testid="price-band-fair" cx={pct(mid)} cy={y} r={variant === "hero" ? 7 : 5} className="price-band__fair" />
            )}
          </>
        )}
      </svg>
      {!known && <p className="viz-note">Preisspanne unbekannt</p>}
      <dl className="price-band__legend">
        <div>
          <dt>{captions.low}</dt>
          <dd>{formatEuro(low)}</dd>
        </div>
        <div className="price-band__legend-fair">
          <dt>{captions.fair}</dt>
          <dd>{formatEuro(fair)}</dd>
        </div>
        <div className="price-band__legend-high">
          <dt>{captions.high}</dt>
          <dd>{formatEuro(high)}</dd>
        </div>
      </dl>
      {gap !== null && (
        <p className="viz-note">
          <span className="viz-swatch" style={{ background: color }} aria-hidden="true" />
          Spanne {formatPercent(gap)} % des fairen Preises
        </p>
      )}
    </figure>
  );
}
