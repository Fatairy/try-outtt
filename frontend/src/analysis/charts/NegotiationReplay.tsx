import { useEffect, useMemo, useState } from "react";
import "../charts.css";
import { formatEuro, type Hold, type Interval, type Side } from "../api";
import { SIDE_LABELS, leverLabel, num, prefersReducedMotion, toDec, useSafeId } from "./scale";

const STEP_MS = 900;
const VIEW_W = 640;
const VIEW_H = 236;
const X0 = 78;
const X1 = 492;
const Y0 = 18;
const Y1 = 204;

export const ZERO_STEPS_CAPTION = "Beide Seiten halten belegte Werte – Spanne = Belegspanne";

type Point = [number, number];

function lerp(a: Point, b: Point, f: number): Point {
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f];
}

function pointsUpTo(points: Point[], pos: number): Point[] {
  const k = Math.min(points.length - 1, Math.floor(pos));
  const out = points.slice(0, k + 1);
  if (k < points.length - 1 && pos > k) out.push(lerp(points[k], points[k + 1], pos - k));
  return out;
}

const path = (pts: Point[]) => pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");

function uniqueLevers(ids: readonly string[]): string[] {
  return [...new Set(ids.map(leverLabel))];
}

function holdsText(holds: Hold[] | undefined): string {
  return holds && holds.length > 0 ? uniqueLevers(holds.map((h) => h.lever_id)).join(", ") : "keine";
}

function Lock({ x, y }: { x: number; y: number }) {
  return (
    <g transform={`translate(${x.toFixed(1)},${y.toFixed(1)})`} className="replay__lock">
      <circle r="9" className="replay__lock-ring" />
      <path d="M -2.6 -1 v -2.2 a 2.6 2.6 0 0 1 5.2 0 v 2.2" className="replay__lock-shackle" />
      <rect x="-4" y="-1" width="8" height="6.5" rx="1.5" className="replay__lock-body" />
    </g>
  );
}

/**
 * Animated replay of the negotiation: the seller (Bieter) line starts at H and descends,
 * the buyer (Auftraggeber) line starts at L and ascends, one concession per step.
 * The shaded area between them is the remaining gap ("Risiko-Spanne").
 */
export function NegotiationReplay({ interval, autoPlay = true }: { interval: Interval; autoPlay?: boolean }) {
  const steps = useMemo(() => [...interval.steps].sort((a, b) => a.step - b.step), [interval.steps]);
  const n = steps.length;
  const [reduced] = useState(prefersReducedMotion);
  const [pos, setPos] = useState(() => (reduced ? n : 0));
  const [playing, setPlaying] = useState(() => autoPlay && !reduced && n > 0);
  const clipId = useSafeId("replay-clip");

  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    let last: number | null = null;
    const tick = (time: number) => {
      const dt = last === null ? 0 : time - last;
      last = time;
      setPos((p) => Math.min(n, p + dt / STEP_MS));
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, n]);

  useEffect(() => {
    if (playing && pos >= n) setPlaying(false);
  }, [playing, pos, n]);

  // Values for geometry only; labels use the original decimal strings.
  const H = num(interval.H);
  const L = num(interval.L);
  const high = num(interval.high_ep);
  const low = num(interval.low_ep);
  const sellerValues = [H, ...steps.map((s) => num(s.p_seller))];
  const buyerValues = [L, ...steps.map((s) => num(s.p_buyer))];
  const all = [...sellerValues, ...buyerValues, high, low].filter((v): v is number => v !== null);
  if (all.length === 0 || high === null || low === null) {
    return <p className="viz-note">Für den Verhandlungsverlauf fehlen Preise.</p>;
  }
  const vMin = Math.min(...all);
  const vMax = Math.max(...all);
  const pad = (vMax - vMin) * 0.08 || Math.max(Math.abs(vMax) * 0.05, 1);
  const y = (v: number) => Y1 - ((v - (vMin - pad)) / (vMax + pad - (vMin - pad))) * (Y1 - Y0);
  const x = (i: number) => (n === 0 ? X0 : X0 + (i / n) * (X1 - X0));

  // Missing intermediate values carry the previous value forward (never drawn as 0).
  const carry = (values: (number | null)[], fallback: number) => {
    let previous = values[0] ?? fallback;
    return values.map((v, i): Point => {
      previous = v ?? previous;
      return [x(i), y(previous)];
    });
  };
  const sellerPts: Point[] = n === 0 ? [[X0, y(high)], [X1, y(high)]] : carry(sellerValues, high);
  const buyerPts: Point[] = n === 0 ? [[X0, y(low)], [X1, y(low)]] : carry(buyerValues, low);
  const atEnd = pos >= n;
  const shownPos = n === 0 ? 1 : pos;
  const seller = pointsUpTo(sellerPts, shownPos);
  const buyer = pointsUpTo(buyerPts, shownPos);
  const sHead = seller[seller.length - 1];
  const bHead = buyer[buyer.length - 1];
  const current = Math.min(n, Math.floor(pos));
  const step = current > 0 ? steps[current - 1] : null;

  // Direct labels at the right, pushed apart so they never collide.
  let sLabelY = sHead[1];
  let bLabelY = bHead[1];
  if (bLabelY - sLabelY < 30) {
    const middle = (sLabelY + bLabelY) / 2;
    sLabelY = middle - 15;
    bLabelY = middle + 15;
  }
  const sellerNow = atEnd ? interval.high_ep : current === 0 ? interval.H : step!.p_seller;
  const buyerNow = atEnd ? interval.low_ep : current === 0 ? interval.L : step!.p_buyer;
  const gapAmount = formatEuro(toDec(Math.max(0, high - low)));
  const ticks = [vMin, (vMin + vMax) / 2, vMax];
  const tickEvery = n > 12 ? Math.ceil(n / 12) : 1;

  const aria =
    n === 0
      ? `Verhandlung ohne Schritte: Bieter hält ${formatEuro(interval.high_ep)}, Auftraggeber hält ${formatEuro(interval.low_ep)}, Risiko-Spanne ${gapAmount}`
      : `Verhandlung in ${n} Schritten: Bieter von ${formatEuro(interval.H)} auf ${formatEuro(interval.high_ep)}, Auftraggeber von ${formatEuro(interval.L)} auf ${formatEuro(interval.low_ep)}, Risiko-Spanne ${gapAmount}`;

  const togglePlay = () => {
    if (playing) {
      setPlaying(false);
      return;
    }
    if (reduced) {
      setPos(n);
      return;
    }
    if (pos >= n) setPos(0);
    setPlaying(true);
  };
  const goTo = (target: number) => {
    setPlaying(false);
    setPos(Math.max(0, Math.min(n, target)));
  };

  return (
    <figure className="viz-root replay">
      <div className="replay__legend" aria-hidden="true">
        <span className="replay__key replay__key--seller">Bieter</span>
        <span className="replay__key replay__key--buyer">Auftraggeber</span>
        <span className="replay__key replay__key--gap">Risiko-Spanne</span>
      </div>
      <svg role="img" aria-label={aria} viewBox={`0 0 ${VIEW_W} ${VIEW_H}`} className="replay__svg">
        <defs>
          <clipPath id={clipId}>
            <rect x={X0 - 12} y={0} width={VIEW_W - X0} height={VIEW_H} />
          </clipPath>
        </defs>
        {ticks.map((t, i) => (
          <g key={i}>
            <line x1={X0} x2={X1} y1={y(t)} y2={y(t)} className="viz-grid" />
            <text x={X0 - 8} y={y(t) + 4} textAnchor="end" className="viz-axis-label">
              {formatEuro(toDec(t))}
            </text>
          </g>
        ))}
        {n > 0 &&
          Array.from({ length: n + 1 }, (_, i) =>
            i % tickEvery === 0 || i === n ? (
              <text key={i} x={x(i)} y={VIEW_H - 10} textAnchor="middle" className="viz-axis-label">
                {i === 0 ? "Start" : i}
              </text>
            ) : null,
          )}
        <g clipPath={`url(#${clipId})`}>
          <polygon points={path([...seller, ...[...buyer].reverse()])} className="replay__gap" />
          {n > 0 && <line x1={sHead[0]} x2={sHead[0]} y1={Y0} y2={Y1} className="replay__cursor" />}
          <polyline points={path(seller)} className="replay__line replay__line--seller" />
          <polyline points={path(buyer)} className="replay__line replay__line--buyer" />
          {n > 0 &&
            sellerPts.slice(0, current + 1).map((p, i) => (
              <g key={i}>
                <circle cx={p[0]} cy={p[1]} r={4} className="replay__dot replay__dot--seller" />
                <circle cx={buyerPts[i][0]} cy={buyerPts[i][1]} r={4} className="replay__dot replay__dot--buyer" />
              </g>
            ))}
          {atEnd && (
            <>
              {bHead[1] - sHead[1] > 18 && (
                <text x={X1 - 10} y={(sHead[1] + bHead[1]) / 2 + 4} textAnchor="end" className="replay__gap-label">
                  Risiko-Spanne
                </text>
              )}
              {(interval.holds.seller ?? []).length > 0 && <Lock x={X1} y={y(high)} />}
              {(interval.holds.buyer ?? []).length > 0 && <Lock x={X1} y={y(low)} />}
            </>
          )}
        </g>
        <text x={X1 + 18} y={sLabelY - 2} className="replay__end-name">
          Bieter
        </text>
        <text x={X1 + 18} y={sLabelY + 12} className="replay__end-value">
          {formatEuro(sellerNow)}
        </text>
        <text x={X1 + 18} y={bLabelY - 2} className="replay__end-name">
          Auftraggeber
        </text>
        <text x={X1 + 18} y={bLabelY + 12} className="replay__end-value">
          {formatEuro(buyerNow)}
        </text>
        {n > 0 &&
          Array.from({ length: n + 1 }, (_, i) => (
            <rect
              key={i}
              x={x(i) - (X1 - X0) / n / 2}
              y={Y0}
              width={(X1 - X0) / n}
              height={Y1 - Y0}
              className="replay__hit"
              onClick={() => goTo(i)}
            />
          ))}
      </svg>

      {n === 0 ? (
        <figcaption className="replay__caption">{ZERO_STEPS_CAPTION}</figcaption>
      ) : (
        <>
          <div className="replay__controls">
            <button type="button" className="secondary-button" onClick={togglePlay}>
              {playing ? "Pause" : "Abspielen"}
            </button>
            <button type="button" className="secondary-button" onClick={() => goTo(Math.ceil(pos) - 1)} disabled={pos <= 0}>
              Vorheriger Schritt
            </button>
            <button type="button" className="secondary-button" onClick={() => goTo(Math.floor(pos) + 1)} disabled={atEnd}>
              Nächster Schritt
            </button>
            <input
              type="range"
              min={0}
              max={n}
              step={1}
              value={current}
              aria-label="Verhandlungsschritt"
              onChange={(e) => goTo(Number(e.target.value))}
            />
          </div>
          <figcaption className="replay__caption" aria-live="polite" data-testid="replay-status">
            {step === null ? (
              <>
                Ausgangslage: Bieter fordert {formatEuro(interval.H)}, Auftraggeber bietet {formatEuro(interval.L)}.
              </>
            ) : (
              <>
                Schritt {current} von {n}:{" "}
                {step.conceder === "both" ? "Beide Seiten geben nach." : `${SIDE_LABELS[step.conceder]} gibt nach.`}
                {step.moved.length > 0 && (
                  <span className="replay__levers">
                    {uniqueLevers(step.moved).map((lever) => (
                      <span key={lever} className="replay__chip">
                        {lever}
                      </span>
                    ))}
                  </span>
                )}
              </>
            )}
          </figcaption>
        </>
      )}

      {atEnd && (
        <div className="replay__holds" data-testid="replay-holds">
          {(["seller", "buyer"] as Side[]).map((side) => (
            <p key={side}>
              <strong>{SIDE_LABELS[side]} hält:</strong> {holdsText(interval.holds[side])}
            </p>
          ))}
          <p>
            <strong>Risiko-Spanne:</strong> {gapAmount} ({formatEuro(interval.low_ep)} bis {formatEuro(interval.high_ep)})
          </p>
        </div>
      )}

      {n > 0 && (
        <table className="viz-sr-only">
          <caption>Verhandlungsschritte</caption>
          <thead>
            <tr>
              <th>Schritt</th>
              <th>Nachgebend</th>
              <th>Preis Bieter</th>
              <th>Preis Auftraggeber</th>
              <th>Bewegte Hebel</th>
            </tr>
          </thead>
          <tbody>
            {steps.map((s) => (
              <tr key={s.step}>
                <td>{s.step}</td>
                <td>{SIDE_LABELS[s.conceder] ?? s.conceder}</td>
                <td>{formatEuro(s.p_seller)}</td>
                <td>{formatEuro(s.p_buyer)}</td>
                <td>{s.moved.length > 0 ? uniqueLevers(s.moved).join(", ") : "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </figure>
  );
}
