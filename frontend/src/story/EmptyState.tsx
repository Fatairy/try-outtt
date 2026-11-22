/** Shown while no project exists: an abstract BoQ sheet turning into a price band. No numbers. */
export function EmptyState() {
  return (
    <figure className="story-empty" aria-labelledby="story-empty-caption">
      <svg viewBox="0 0 320 140" width="320" height="140" aria-hidden="true">
        <g className="sheet">
          <rect x="16" y="14" width="96" height="112" rx="6" />
          <path d="M30 34h68M30 50h52M30 66h60M30 82h44M30 98h56M30 114h36" />
        </g>
        <path className="flow" d="M124 70c24 0 30-22 52-22s28 22 52 22" />
        <path className="flow" d="M124 70c24 0 30 22 52 22s28-22 52-22" />
        <g className="band">
          <path className="band-area" d="M236 40h68v60h-68z" />
          <path className="band-mid" d="M236 70h68" />
          <path className="band-edge" d="M236 40h68M236 100h68" />
        </g>
      </svg>
      <figcaption id="story-empty-caption">
        <strong>Noch kein Leistungsverzeichnis geladen</strong>
        <span>Laden Sie oben eine GAEB- oder Excel-Datei hoch. Alle Kapitel füllen sich nur mit Daten aus Ihrer Datei.</span>
      </figcaption>
    </figure>
  );
}
