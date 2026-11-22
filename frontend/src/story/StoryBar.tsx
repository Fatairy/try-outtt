import type { ReactElement } from "react";
import { CHAPTERS, chapterIndex, isLocked, type ChapterId } from "./chapters";
import { navigateWithTransition, type Direction, type TransitionMode } from "./transition";

const ICONS: Record<ChapterId, ReactElement> = {
  upload: <path d="M10 13V4M6 8l4-4 4 4M4 15v1.5h12V15" />,
  check: <path d="M5 4h10v12H5zM8 9l1.5 1.5L12.5 7.5M8 13h4" />,
  group: <path d="M3 5h6v4H3zM11 5h6v4h-6zM7 13h6v4H7zM6 9v2h8V9M10 11v2" />,
  negotiate: <path d="M3 9l4-3 3 2 3-2 4 3M5 11l3 3M8 9l4 4M15 11l-3 3" />,
  risk: <path d="M3 15h14M5 15c1-6 3-9 5-9s4 3 5 9M10 9v3M10 13.6v.1" />,
  report: <path d="M6 3h6l3 3v11H6zM12 3v3h3M8.5 10h4M8.5 13h4" />,
};

interface StoryBarProps {
  active: ChapterId;
  hasProject: boolean;
  /** Called with the target chapter; the update runs inside the page transition. */
  onNavigate: (chapter: ChapterId, direction: Direction, mode: TransitionMode) => void;
}

/** Slim progress path across the top with the six chapters of the estimator's story. */
export function StoryBar({ active, hasProject, onNavigate }: StoryBarProps) {
  const activeIndex = Math.max(0, chapterIndex(active));
  const progress = CHAPTERS.length > 1 ? activeIndex / (CHAPTERS.length - 1) : 0;

  function go(target: ChapterId) {
    const targetIndex = chapterIndex(target);
    if (targetIndex === activeIndex) return;
    const direction: Direction = targetIndex > activeIndex ? "forward" : "back";
    navigateWithTransition((mode) => onNavigate(target, direction, mode), direction);
  }

  return (
    <nav className="story-bar" aria-label="Story-Leiste">
      <svg className="story-path" viewBox="0 0 100 4" preserveAspectRatio="none" aria-hidden="true">
        <line x1="0" y1="2" x2="100" y2="2" className="story-path-track" />
        <line x1="0" y1="2" x2={100 * progress} y2="2" className="story-path-fill" />
      </svg>
      <ol>
        {CHAPTERS.map((chapter, index) => {
          const locked = isLocked(chapter, hasProject);
          const state = index === activeIndex ? "current" : index < activeIndex ? "done" : "next";
          return (
            <li key={chapter.id} className={`story-chapter ${state}${locked ? " locked" : ""}`}>
              <button
                type="button"
                disabled={locked}
                aria-current={index === activeIndex ? "step" : undefined}
                title={locked ? "Erst ein LV hochladen" : chapter.caption}
                onClick={() => go(chapter.id)}
              >
                <span className="story-node" aria-hidden="true">
                  <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
                    {locked ? <path d="M6 9h8v7H6zM7.5 9V7a2.5 2.5 0 0 1 5 0v2" /> : ICONS[chapter.id]}
                  </svg>
                </span>
                <span className="story-text">
                  <strong>
                    <span className="story-number">{index + 1}</span> {chapter.title}
                    {locked && <span className="visually-hidden"> (gesperrt)</span>}
                  </strong>
                  <small>{chapter.caption}</small>
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
