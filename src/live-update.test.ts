import { afterEach, describe, expect, it, vi } from "vitest";

import { ALL_STATES_MIN_INTERVAL_MS, createStrategyGenerate, shouldRegenerate } from "./strategy-common";
import type { HomeAssistant, JinjaboardWatch } from "./types";

const generate = createStrategyGenerate(() => ({ error: true }));

function hass(states: Record<string, unknown>, extra: Partial<HomeAssistant> = {}): HomeAssistant {
  return { callWS: vi.fn(), states, ...extra };
}

async function renderWith(config: object, watch: Partial<JinjaboardWatch> | undefined, result: unknown = { views: [] }) {
  const response = watch
    ? { config: result, watch: { entities: [], domains: [], all_states: false, ...watch } }
    : result;
  return generate({ type: "custom:jinjaboard", ...config }, { callWS: vi.fn().mockResolvedValue(response) });
}

afterEach(() => vi.useRealTimers());

describe("live_update", () => {
  it("unwraps a watch-only envelope", async () => {
    expect(await renderWith({ template: "a.yaml.j2" }, { entities: ["sensor.x"] }, { views: [1] })).toEqual({
      views: [1],
    });
  });

  it("regenerates when a watched entity's state object changes", async () => {
    const config = { type: "custom:jinjaboard", template: "w1.yaml.j2" };
    await renderWith(config, { entities: ["binary_sensor.test"] });
    const on = { state: "on" };
    const old = hass({ "binary_sensor.test": on, "sensor.other": {} });

    expect(shouldRegenerate(config, old, hass({ "binary_sensor.test": on, "sensor.other": {} }))).toBe(false);
    expect(shouldRegenerate(config, old, hass({ "binary_sensor.test": { state: "off" }, "sensor.other": {} }))).toBe(
      true,
    );
  });

  it("matches the raw legacy {type, options} shape Lovelace passes shouldRegenerate", async () => {
    await renderWith({ template: "w2.yaml.j2", globals: { b: 1, a: 2 } }, { entities: ["light.x"] });
    const raw = { type: "custom:jinjaboard", options: { globals: { a: 2, b: 1 }, template: "w2.yaml.j2" } };
    expect(shouldRegenerate(raw, hass({ "light.x": {} }), hass({ "light.x": {} }))).toBe(true);
  });

  it("regenerates on an added/changed/removed entity in a watched domain only", async () => {
    const config = { template: "w3.yaml.j2" };
    await renderWith(config, { domains: ["light"] });
    const base = { "light.a": {}, "switch.b": {} };
    const old = hass(base);
    const key = { type: "custom:jinjaboard", ...config };

    expect(shouldRegenerate(key, old, hass({ ...base, "switch.b": {} }))).toBe(false);
    expect(shouldRegenerate(key, old, hass({ ...base, "light.new": {} }))).toBe(true);
    expect(shouldRegenerate(key, old, hass({ "switch.b": base["switch.b"] }))).toBe(true);
  });

  it("rate-limits all_states", async () => {
    vi.useFakeTimers();
    const config = { type: "custom:jinjaboard", template: "w4.yaml.j2" };
    await renderWith(config, { all_states: true });
    const old = hass({ "a.b": {} });
    const changed = hass({ "a.b": {} });

    expect(shouldRegenerate(config, old, changed)).toBe(false);
    vi.advanceTimersByTime(ALL_STATES_MIN_INTERVAL_MS);
    expect(shouldRegenerate(config, old, changed)).toBe(true);
  });

  it("never regenerates on state changes without a watch (static or live_update: false)", async () => {
    const config = { type: "custom:jinjaboard", template: "w5.yaml.j2", live_update: false };
    await renderWith(config, { entities: ["sensor.x"] });
    await renderWith(config, undefined); // a later render reports nothing: forget the old watch
    expect(shouldRegenerate(config, hass({ "sensor.x": {} }), hass({ "sensor.x": {} }))).toBe(false);
  });

  it("keeps Lovelace's default registry-change regeneration", () => {
    const config = { type: "custom:jinjaboard", template: "w6.yaml.j2" };
    const states = {};
    expect(shouldRegenerate(config, hass(states, { areas: {} }), hass(states, { areas: {} }))).toBe(true);
  });
});
