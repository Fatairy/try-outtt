/**
 * The six chapters of the estimator's storyline ("Story-Leiste").
 * Each chapter points at an existing view of the app; several chapters may share a view
 * and are then told apart by an optional scroll anchor (`data-story-anchor` in the DOM).
 */
export type AppView = "findings" | "boq" | "pricing" | "analysis";

export type ChapterId = "upload" | "check" | "group" | "negotiate" | "risk" | "report";

export interface Chapter {
  id: ChapterId;
  title: string;
  caption: string;
  /** View to open; `null` means the upload area (no tab). */
  view: AppView | null;
  /** Optional `data-story-anchor` value to scroll to inside the view. */
  anchor?: string;
  /** Whether the chapter needs an uploaded project. */
  needsProject: boolean;
}

export const CHAPTERS: readonly Chapter[] = [
  { id: "upload", title: "Hochladen", caption: "LV einlesen", view: null, needsProject: false },
  { id: "check", title: "Prüfen", caption: "Regeln und Skimmer finden Fehler", view: "findings", needsProject: true },
  { id: "group", title: "Gruppieren", caption: "ähnliche Positionen bündeln", view: "analysis", anchor: "gruppieren", needsProject: true },
  { id: "negotiate", title: "Verhandeln", caption: "Bieter und Auftraggeber ringen um den Preis", view: "analysis", anchor: "verhandeln", needsProject: true },
  { id: "risk", title: "Risiko", caption: "die Spanne zeigt das Risiko", view: "analysis", anchor: "risiko", needsProject: true },
  { id: "report", title: "Bericht", caption: "Ergebnis exportieren", view: "analysis", anchor: "bericht", needsProject: true },
];

export function chapterIndex(id: ChapterId): number {
  return CHAPTERS.findIndex((chapter) => chapter.id === id);
}

/** The chapter that best represents a view opened directly (for example via the tabs). */
export function chapterForView(view: AppView, current: ChapterId): ChapterId {
  const currentChapter = CHAPTERS[chapterIndex(current)];
  if (currentChapter?.view === view) return current;
  if (view === "boq") return "check";
  return CHAPTERS.find((chapter) => chapter.view === view)?.id ?? current;
}

export function isLocked(chapter: Chapter, hasProject: boolean): boolean {
  return chapter.needsProject && !hasProject;
}
