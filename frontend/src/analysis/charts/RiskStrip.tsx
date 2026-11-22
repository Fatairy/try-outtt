import { useState } from "react";
import "../charts.css";
import { riskColor } from "./scale";

export interface RiskCell {
  id: string;
  oz: string;
  score: number | null;
}

function cellText(cell: RiskCell): string {
  return `OZ ${cell.oz}: ${cell.score === null ? "nicht bewertbar" : `Risiko ${cell.score} von 100`}`;
}

/**
 * Heat row of item risk scores in BoQ order. Unknown scores are hatched, never drawn as 0.
 * Each cell is focusable and carries its own label; hover or focus shows a tooltip.
 */
export function RiskStrip({ cells }: { cells: RiskCell[] }) {
  const [active, setActive] = useState<number | null>(null);
  if (cells.length === 0) return null;
  const current = active === null ? null : cells[active];
  const known = cells.filter((c) => c.score !== null).length;

  return (
    <figure className="viz-root risk-strip">
      <figcaption>
        Risiko je Position in LV-Reihenfolge ({known} von {cells.length} bewertet)
      </figcaption>
      <div className="risk-strip__row" role="list" aria-label="Risiko je Position" onMouseLeave={() => setActive(null)}>
        {cells.map((cell, index) => (
          <span
            key={cell.id}
            role="listitem"
            tabIndex={0}
            aria-label={cellText(cell)}
            className={cell.score === null ? "risk-cell risk-cell--unknown" : "risk-cell"}
            style={cell.score === null ? undefined : { background: riskColor(cell.score / 100) }}
            onMouseEnter={() => setActive(index)}
            onFocus={() => setActive(index)}
            onBlur={() => setActive(null)}
          />
        ))}
        {current && active !== null && (
          <span
            className="viz-tooltip risk-strip__tooltip"
            role="tooltip"
            style={{ left: `${((active + 0.5) / cells.length) * 100}%` }}
          >
            <strong>OZ {current.oz}</strong>
            <span>{current.score === null ? "nicht bewertbar" : `${current.score} von 100`}</span>
          </span>
        )}
      </div>
      <div className="risk-strip__legend" aria-hidden="true">
        <span>0 niedrig</span>
        <span className="risk-strip__ramp" />
        <span>100 hoch</span>
        <span className="risk-cell risk-cell--unknown risk-strip__legend-swatch" />
        <span>schraffiert: nicht bewertbar</span>
      </div>
    </figure>
  );
}
