import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { StoryBar } from "../story/StoryBar";

function mockReducedMotion(reduce: boolean) {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    writable: true,
    value: vi.fn((query: string) => ({
      matches: reduce && query.includes("prefers-reduced-motion"),
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });
}

function mockViewTransition() {
  const start = vi.fn((update: () => void) => {
    update();
    return {};
  });
  Object.defineProperty(document, "startViewTransition", { configurable: true, writable: true, value: start });
  return start;
}

afterEach(() => {
  delete (document as unknown as Record<string, unknown>).startViewTransition;
  delete (window as unknown as Record<string, unknown>).matchMedia;
});

describe("StoryBar", () => {
  it("marks the active chapter as current step", () => {
    render(<StoryBar active="risk" hasProject onNavigate={vi.fn()} />);
    const current = screen.getByRole("button", { current: "step" });
    expect(current).toHaveTextContent("Risiko");
    expect(screen.getAllByRole("button")).toHaveLength(6);
  });

  it("shows chapters without data as locked instead of hiding them", () => {
    render(<StoryBar active="upload" hasProject={false} onNavigate={vi.fn()} />);
    const buttons = screen.getAllByRole("button");
    expect(buttons).toHaveLength(6);
    expect(buttons[0]).toBeEnabled();
    for (const button of buttons.slice(1)) {
      expect(button).toBeDisabled();
      expect(button).toHaveTextContent("(gesperrt)");
    }
  });

  it("navigates forward when a later chapter is clicked", () => {
    mockReducedMotion(false);
    const onNavigate = vi.fn();
    render(<StoryBar active="check" hasProject onNavigate={onNavigate} />);
    fireEvent.click(screen.getByRole("button", { name: /Bericht/ }));
    expect(onNavigate).toHaveBeenCalledWith("report", "forward", "css");
    fireEvent.click(screen.getByRole("button", { name: /Hochladen/ }));
    expect(onNavigate).toHaveBeenLastCalledWith("upload", "back", "css");
  });

  it("uses the View Transitions API when motion is allowed", () => {
    mockReducedMotion(false);
    const start = mockViewTransition();
    const onNavigate = vi.fn();
    render(<StoryBar active="check" hasProject onNavigate={onNavigate} />);
    fireEvent.click(screen.getByRole("button", { name: /Verhandeln/ }));
    expect(start).toHaveBeenCalledTimes(1);
    expect(onNavigate).toHaveBeenCalledWith("negotiate", "forward", "view-transition");
    expect(document.documentElement.dataset.storyDirection).toBe("forward");
  });

  it("skips the transition when reduced motion is requested", () => {
    mockReducedMotion(true);
    const start = mockViewTransition();
    const onNavigate = vi.fn();
    render(<StoryBar active="report" hasProject onNavigate={onNavigate} />);
    fireEvent.click(screen.getByRole("button", { name: /Prüfen/ }));
    expect(start).not.toHaveBeenCalled();
    expect(onNavigate).toHaveBeenCalledWith("check", "back", "none");
  });
});
