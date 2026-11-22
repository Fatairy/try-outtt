import { useEffect, useState } from "react";
import "../charts.css";
import { riskColor } from "./scale";

const ARC = "M 20 100 A 80 80 0 0 1 180 100";

/** Minimalist half-circle gauge for the BoQ risk score (0-100); null = not assessable. */
export function RiskGauge({ score, label = "Risiko LV gesamt" }: { score: number | null; label?: string }) {
  // The arc grows from 0 on mount; CSS disables the transition under reduced motion.
  const [shown, setShown] = useState(0);
  useEffect(() => {
    if (score === null) return;
    const frame = requestAnimationFrame(() => setShown(score));
    return () => cancelAnimationFrame(frame);
  }, [score]);

  const aria = score === null ? `${label}: nicht bewertbar` : `${label}: ${score} von 100`;
  return (
    <figure className="viz-root risk-gauge">
      <svg role="img" aria-label={aria} viewBox="0 0 200 118" className="risk-gauge__svg">
        <path d={ARC} pathLength={100} className="risk-gauge__track" />
        {score !== null && (
          <path
            d={ARC}
            pathLength={100}
            className="risk-gauge__value"
            stroke={riskColor(score / 100)}
            strokeDasharray={`${shown} 100`}
          />
        )}
        <text x="100" y="92" textAnchor="middle" className="risk-gauge__number">
          {score === null ? "–" : score}
        </text>
        <text x="100" y="112" textAnchor="middle" className="risk-gauge__unit">
          von 100
        </text>
      </svg>
      <figcaption>{score === null ? "Risiko nicht bewertbar" : label}</figcaption>
    </figure>
  );
}
