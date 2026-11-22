import { flushSync } from "react-dom";

export type Direction = "forward" | "back";
/** How a navigation was animated: native View Transition, CSS fallback, or not at all. */
export type TransitionMode = "view-transition" | "css" | "none";

type StartViewTransition = (update: () => void) => unknown;

export function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Runs a state update as a direction-aware page transition.
 * Uses `document.startViewTransition` when available, otherwise tells the caller to play the
 * CSS fallback. With reduced motion the update runs immediately without any animation.
 */
export function navigateWithTransition(
  update: (mode: TransitionMode) => void,
  direction: Direction,
): TransitionMode {
  if (prefersReducedMotion()) {
    update("none");
    return "none";
  }
  const start = (document as Document & { startViewTransition?: StartViewTransition }).startViewTransition;
  if (typeof start === "function") {
    document.documentElement.dataset.storyDirection = direction;
    try {
      start.call(document, () => flushSync(() => update("view-transition")));
      return "view-transition";
    } catch {
      // Fall through to the CSS fallback if the browser rejects the transition.
    }
  }
  update("css");
  return "css";
}
