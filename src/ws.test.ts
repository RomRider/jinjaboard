import { describe, expect, it, vi } from "vitest";

import { renderTemplate } from "./ws";
import type { HomeAssistant } from "./types";

function mockHass(callWS: HomeAssistant["callWS"]): HomeAssistant {
  return { callWS };
}

describe("renderTemplate", () => {
  it("sends only type, dashboard, strategy (lookup key) and client", async () => {
    const callWS = vi.fn().mockResolvedValue({ views: [] });
    const hass = mockHass(callWS);
    hass.panelUrl = "dashboard-home";
    const strategy = { type: "custom:jinjaboard", template: "home.yaml.j2", globals: { a: 1 }, debug: true };

    await renderTemplate(hass, strategy);

    const request = callWS.mock.calls[0][0] as Record<string, unknown>;
    expect(Object.keys(request).sort()).toEqual(["client", "dashboard", "strategy", "type"]);
    expect(request.type).toBe("jinjaboard/render");
    expect(request.dashboard).toBe("dashboard-home");
    expect(request.strategy).toBe(strategy);
  });

  it("falls back to the URL's first path segment when panelUrl is absent", async () => {
    const callWS = vi.fn().mockResolvedValue({ views: [] });
    window.history.pushState({}, "", "/my-dash/0");

    await renderTemplate(mockHass(callWS), { template: "home.yaml.j2" });

    expect(callWS).toHaveBeenCalledWith(expect.objectContaining({ dashboard: "my-dash" }));
    window.history.pushState({}, "", "/");
  });

  it("gathers user_agent and viewport unconditionally, and language/theme/browser_mod_id only when available", async () => {
    const callWS = vi.fn().mockResolvedValue({ views: [] });
    const hass = mockHass(callWS);
    hass.language = "en";
    hass.themes = { darkMode: true };
    localStorage.setItem("browser_mod-browser-id", "kitchen-tablet");

    await renderTemplate(hass, { template: "home.yaml.j2" });

    const request = callWS.mock.calls[0][0] as { client: Record<string, unknown> };
    expect(request.client).toEqual({
      user_agent: window.navigator.userAgent,
      viewport: { width: window.innerWidth, height: window.innerHeight },
      browser_mod_id: "kitchen-tablet",
      language: "en",
      is_dark_theme: true,
    });

    localStorage.removeItem("browser_mod-browser-id");
  });

  it("omits language/is_dark_theme/browser_mod_id when hass/localStorage don't provide them", async () => {
    const callWS = vi.fn().mockResolvedValue({ views: [] });
    const hass = mockHass(callWS);

    await renderTemplate(hass, { template: "home.yaml.j2" });

    const request = callWS.mock.calls[0][0] as { client: Record<string, unknown> };
    expect(request.client).not.toHaveProperty("browser_mod_id");
    expect(request.client).not.toHaveProperty("language");
    expect(request.client).not.toHaveProperty("is_dark_theme");
  });

  it("resolves with the WS result on success", async () => {
    const result = { views: [{ title: "Home" }] };
    const hass = mockHass(vi.fn().mockResolvedValue(result));

    await expect(renderTemplate(hass, { template: "home.yaml.j2" })).resolves.toBe(result);
  });

  it("propagates a WS rejection", async () => {
    const error = { code: "template_error", message: "boom" };
    const hass = mockHass(vi.fn().mockRejectedValue(error));

    await expect(renderTemplate(hass, { template: "home.yaml.j2" })).rejects.toBe(error);
  });
});
