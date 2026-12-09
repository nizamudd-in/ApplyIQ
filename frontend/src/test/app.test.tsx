import { render, screen } from "@testing-library/react";
import { describe, expect, it, beforeEach } from "vitest";
import { App } from "@/App";
import { useAuthStore } from "@/store/authStore";

describe("AI JobPilot Frontend", () => {
  beforeEach(() => {
    useAuthStore.getState().clearSession();
    window.history.pushState({}, "", "/overview");
  });

  it("redirects unauthenticated users to login", () => {
    render(<App />);
    expect(screen.getByRole("heading", { name: /sign in/i })).toBeInTheDocument();
  });

  it("renders register page when navigated to /register", () => {
    window.history.pushState({}, "", "/register");
    render(<App />);
    expect(screen.getByRole("heading", { name: /create account/i })).toBeInTheDocument();
  });
});
