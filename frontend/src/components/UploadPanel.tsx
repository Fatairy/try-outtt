import { useRef, useState } from "react";
import type { FormEvent } from "react";

interface Props {
  busy: boolean;
  onUpload: (file: File) => void;
}

export function UploadPanel({ busy, onUpload }: Props) {
  const [file, setFile] = useState<File | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (file && !busy) onUpload(file);
  }

  return (
    <form className="upload-panel" onSubmit={submit}>
      <div className="upload-copy">
        <span className="step-label">Schritt 1 · GAEB DA XML, GAEB 90, Excel oder PDF</span>
        <h2>Leistungsverzeichnis hochladen</h2>
        <p>
          X81, X83, X84, X86, GAEB 90 (D83, D84, D86), Excel (.xlsx) oder PDF mit Textebene
          (Ergebnis unsicher) · maximal 25 MB · lokale Verarbeitung
        </p>
      </div>
      <div className="upload-controls">
        <label className="file-picker">
          <input
            ref={inputRef}
            type="file"
            accept=".xml,.x81,.x83,.x84,.x86,.d83,.d84,.d86,.xlsx,.xlsm,.pdf"
            disabled={busy}
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          />
          <span>{file ? file.name : "GAEB-, GAEB-90-, Excel- oder PDF-Datei auswählen"}</span>
        </label>
        <button className="primary-button" type="submit" disabled={!file || busy}>
          {busy ? "Wird importiert und geprüft …" : "Importieren und prüfen"}
        </button>
      </div>
      {busy && (
        <div className="progress" role="status">
          <span className="progress-bar" />
          Das LV wird eingelesen; anschließend laufen R01–R10 automatisch.
        </div>
      )}
    </form>
  );
}
