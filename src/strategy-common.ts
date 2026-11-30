import { renderTemplate } from "./ws";
import type {
  HomeAssistant,
  JinjaboardDebugEnvelope,
  JinjaboardDebugInfo,
  JinjaboardErrorCode,
  JinjaboardWatch,
  JinjaboardWsError,
  StrategyConfig,
} from "./types";

interface ErrorPresentation {
  icon: string;
  title: string;
  /** Only set for codes whose backend message doesn't already spell out the fix. */
  hint?: string;
}

const ERROR_PRESENTATIONS: Record<JinjaboardErrorCode, ErrorPresentation> = {
  path_missing: {
    icon: "🗂️",
    title: "Template File Not Found",
    hint: "Check the `template:` path in your dashboard/view/section config — it's relative to the Home Assistant config directory.",
  },
  path_traversal: {
    icon: "🚫",
    title: "Path Outside Config Directory",
    hint: "Every template and `!include` path must resolve inside the Home Assistant config directory — look for a stray `../` or an incorrect base path.",
  },
  template_not_authorized: {
    icon: "🔒",
    title: "Template Not Authorized",
  },
  include_not_found: {
    icon: "🔗",
    title: "Include Not Found",
    hint: "One of this template's `!include`/`!include_dir_*` targets, a `macros:` entry, or a `globals:` file path couldn't be found on disk.",
  },
  template_error: {
    icon: "🧩",
    title: "Template Error",
    hint: "Dashboard `globals:` are only reachable as `jjb.globals.<name>`, and `!include ... vars:` as `jjb.inc.<name>` — a bare variable name is never populated.",
  },
  yaml_parse_error: {
    icon: "📄",
    title: "Invalid YAML Output",
  },
  globals_error: {
    icon: "🌐",
    title: "Invalid Globals File",
    hint: "A `globals:` file must contain a valid YAML mapping at the top level — it's parsed as plain YAML, not rendered through Jinja.",
  },
  strategy_not_found: {
    icon: "💾",
    title: "Strategy Not Saved",
    hint: "JinjaBoard only renders strategy configs saved in the dashboard — save your changes and reload.",
  },
  invalid_strategy: {
    icon: "🛠️",
    title: "Invalid Strategy Config",
  },
  render_timeout: {
    icon: "⏱️",
    title: "Render Timed Out",
    hint: "The template took too long to render — check for expensive loops over `states()`/`areas()`/`devices()`.",
  },
};

const DEFAULT_PRESENTATION: ErrorPresentation = { icon: "⚠️", title: "JinjaBoard Render Error" };

// The card's fenced code block renders with `white-space: pre` (needed to
// keep the message monospaced) and only `overflow-x: auto` for anything
// past the card's width — confirmed live: that scrollbar is easy to miss
// entirely, especially for the long, single-line messages an include-chain
// error produces (`in included file 'x' (included at line N): in included
// file 'y' ...`), silently hiding most of the message instead of wrapping
// it. Soft-wrapping the prose onto multiple lines ourselves, at word
// boundaries, keeps it visible without needing card-level CSS control (a
// markdown card's `content` is plain text; there's no `card_mod`-style
// styling hook available here).
// A default single-column masonry card is ~458px wide in practice (measured
// live) — at the markdown card's 12px monospace code font that's ~63
// characters before the browser's own horizontal scrollbar would kick in.
// 60 leaves a small margin rather than wrapping right at the edge.
const CODE_BLOCK_WRAP_WIDTH = 60;

/**
 * Word-wraps only the message's first line (the prose sentence, e.g.
 * "Rendered template output was not valid YAML. ... Raw output
 * (truncated):"), leaving everything from the first embedded newline
 * onward completely untouched.
 *
 * That second part is verbatim, structured content — currently the
 * yaml_parse_error preview of the actual rendered YAML — not prose:
 * reflowing it at word boundaries destroys the very line breaks/
 * indentation the reader needs to spot the problem (confirmed live: a
 * wrapped continuation line loses the original line's leading indentation
 * entirely, which is exactly the kind of detail a YAML indentation bug
 * report can't afford to lose). Left alone, `overflow-x: auto` on the
 * code block lets a too-long raw-output line scroll horizontally instead.
 */
function formatMessageForCodeBlock(message: string, width = CODE_BLOCK_WRAP_WIDTH): string {
  const newlineIndex = message.indexOf("\n");
  if (newlineIndex === -1) {
    return wrapLine(message, width);
  }
  return wrapLine(message.slice(0, newlineIndex), width) + message.slice(newlineIndex);
}

function wrapLine(line: string, width: number): string {
  if (line.length <= width) {
    return line;
  }
  const words = line.split(" ");
  const wrapped: string[] = [];
  let current = "";
  for (const word of words) {
    if (current && current.length + 1 + word.length > width) {
      wrapped.push(current);
      current = word;
    } else {
      current = current ? `${current} ${word}` : word;
    }
  }
  if (current) {
    wrapped.push(current);
  }
  return wrapped.join("\n");
}

export function errorCard(error: JinjaboardWsError) {
  const presentation = (error.code && ERROR_PRESENTATIONS[error.code]) || DEFAULT_PRESENTATION;
  // `message` is typed as required, but `error` is only ever `as`-cast into
  // this shape from a caught WS rejection (see createStrategyGenerate) —
  // the fallback guards against that cast being wrong at runtime.
  // eslint-disable-next-line @typescript-eslint/no-base-to-string
  const message = error.message ?? String(error);

  const sections = [
    `## ${presentation.icon} ${presentation.title}`,
    "```\n" + formatMessageForCodeBlock(message) + "\n```",
  ];
  if (presentation.hint) {
    sections.push(`💡 ${presentation.hint}`);
  }
  sections.push(`---\nError code: \`${error.code ?? "unknown"}\``);

  return {
    type: "markdown",
    // HA's markdown card auto-detects `{{`/`{%` anywhere in `content` and
    // sends the whole string through core's own `render_template` WS
    // command for live evaluation (`hasTemplate()` in home-assistant-
    // frontend's markdown card). Both the backend's own message (which
    // routinely quotes back a snippet of the user's broken Jinja source)
    // and this file's own static hint text (e.g. the literal `{% for %}`
    // in the yaml_parse_error hint) are near-guaranteed to contain that
    // syntax — without escaping, the card would try to render our error
    // text as a template against a context where none of it is defined,
    // producing a blank card instead of the error. `{% raw %}...{% endraw
    // %}` is Jinja's own literal-text escape, so core's renderer still
    // gets dispatched to (satisfying `hasTemplate()`) but passes the whole
    // thing through unevaluated.
    content: `{% raw %}\n${sections.join("\n\n")}\n{% endraw %}`,
  };
}

/**
 * Narrows `value` to the subtree at dot-separated `path` (e.g.
 * `"views.2.cards.0"`) — a numeric segment indexes into an array the same
 * as any other key, since bracket notation on a JS array accepts a
 * numeric-looking string (`arr["0"] === arr[0]`), so no separate
 * `Number()`/`isNaN` branching is needed. Returns `undefined` if the path
 * doesn't resolve.
 */
function selectByPath(value: unknown, path: string): unknown {
  return path.split(".").reduce<unknown>((acc, segment) => {
    if (acc === undefined || acc === null || segment === "") return acc;
    return (acc as Record<string, unknown>)[segment];
  }, value);
}

/**
 * Resolves what to log as the "Result" entry for a given `debug` option:
 * the full config for `true`/`undefined`, one selected subtree for a
 * single path string, or an object keyed by each path (mapped to its own
 * selected subtree) for a list — so a multi-path `debug:` list logs each
 * requested subtree distinctly instead of collapsing them together.
 */
function selectDebugSubtree(fullConfig: unknown, outputPath: boolean | string | string[] | undefined): unknown {
  if (typeof outputPath === "string") return selectByPath(fullConfig, outputPath);
  if (Array.isArray(outputPath)) {
    return Object.fromEntries(outputPath.map((path) => [path, selectByPath(fullConfig, path)]));
  }
  return fullConfig;
}

/**
 * The result is wrapped (`{config, debug?, watch?}`) only when the backend
 * had something to attach — a non-admin's truthy `debug` is silently
 * downgraded server-side, and `watch` is only sent when the render read any
 * state — so the frontend must check the actual response shape, never
 * assume the wrapped envelope just because it asked for one.
 */
function isEnvelope(value: unknown): value is JinjaboardDebugEnvelope {
  if (typeof value !== "object" || value === null || !("config" in value)) return false;
  const { debug, watch } = value as { debug?: unknown; watch?: unknown };
  return (typeof debug === "object" && debug !== null) || (typeof watch === "object" && watch !== null);
}

/**
 * Finds the most specific file a dot-path's content came from: checks
 * successively shorter prefixes of `path` against `origins`
 * (`"views.2.cards.0"` -> `"views.2.cards"` -> `"views.2"` -> `"views"`,
 * longest/most-specific first), falling back to `rootPath` if nothing
 * matches — meaning that content lives directly in the root file (or
 * came from a scalar `!include` that couldn't be attributed by identity,
 * see `includes.py::_render_included_file`).
 */
function resolveOrigin(path: string, origins: Record<string, string>, rootPath: string): string {
  const segments = path.split(".");
  for (let length = segments.length; length > 0; length--) {
    const prefix = segments.slice(0, length).join(".");
    if (prefix in origins) return origins[prefix];
  }
  return rootPath;
}

function logRawText(path: string, text: string, rootPath: string, vars: Record<string, unknown> | undefined): void {
  console.groupCollapsed(path === rootPath ? "Raw template output (root)" : `Raw template output: ${path}`);
  console.log(text);
  // Root is never included in `include_vars` (it never has `inc_vars`),
  // and a file `!include`d without a `vars:` mapping has no entry either
  // — only shown when there's actually something to show.
  if (vars) console.log("Vars:", vars);
  console.groupEnd();
}

/**
 * Partitions a non-`true`/`undefined` `debug` value into **file
 * selectors** — entries that exactly match a key in `rawTexts`, i.e. a
 * touched file's own display path, the same string already shown as the
 * label on its `Raw template output: <path>` console group — and **path
 * selectors**, everything else, resolved as a dot-path into the parsed
 * result like before. Lets an author debug a specific `!include` directly
 * by name (e.g. copy-pasted from a prior `debug: true` run) without first
 * having to find its dot-path in the output.
 */
function splitDebugOption(
  entries: string[],
  rawTexts: Record<string, string>,
): { pathSelectors: string[]; fileSelectors: string[] } {
  return {
    fileSelectors: entries.filter((entry) => entry in rawTexts),
    pathSelectors: entries.filter((entry) => !(entry in rawTexts)),
  };
}

function logDebugToConsole(
  template: string,
  info: JinjaboardDebugInfo,
  outputPath: boolean | string | string[] | undefined,
  fullConfig: unknown,
): void {
  const isFullDump = outputPath === true || outputPath === undefined;
  const debugEntries: string[] =
    typeof outputPath === "string" ? [outputPath] : Array.isArray(outputPath) ? outputPath : [];
  const { pathSelectors, fileSelectors } = splitDebugOption(debugEntries, info.raw_texts);

  // A debug value made entirely of file selectors doesn't correspond to
  // one unambiguous subtree of the parsed result (a file's content might
  // appear more than once, or be unidentifiable at all past an
  // !include_dir_merge_* boundary) — Result is shown in full, same as
  // `debug: true`, whenever there's no path selector to narrow it by.
  const narrowResult = pathSelectors.length > 0;
  const resultLabel = narrowResult ? `Result (${pathSelectors.join(", ")})` : "Result";
  const resultValue = narrowResult
    ? selectDebugSubtree(fullConfig, pathSelectors.length === 1 ? pathSelectors[0] : pathSelectors)
    : fullConfig;

  console.groupCollapsed(`Jinjaboard: ${template} (${info.duration_ms}ms)`);
  console.log(resultLabel, resultValue);

  // No filter at all: show every touched file, since there's no specific
  // subtree to narrow to. Otherwise show the union of explicit file
  // selectors and origin-resolved files from any path selectors, deduped
  // — e.g. two cards from the same include, or a file selector and a path
  // selector pointing at the same file, only log that file once.
  const filePaths = isFullDump
    ? Object.keys(info.raw_texts)
    : Array.from(
        new Set([
          ...fileSelectors,
          ...pathSelectors.map((path) => resolveOrigin(path, info.origins, info.root_path)),
        ]),
      );
  for (const path of filePaths) {
    if (path in info.raw_texts) logRawText(path, info.raw_texts[path], info.root_path, info.include_vars[path]);
  }

  console.groupEnd();
}

/**
 * Builds the static `generate(config, hass)` HA looks up on a strategy
 * custom element — shared across the dashboard/view/section strategies,
 * which differ only in the registered tag and the error-result shape
 * `buildErrorResult` returns (a full dashboard vs a bare `{cards: [...]}`).
 */
export function createStrategyGenerate(buildErrorResult: (error: JinjaboardWsError) => unknown) {
  return async function generate(config: StrategyConfig, hass: HomeAssistant): Promise<unknown> {
    const template = config?.template;
    if (!template) {
      return buildErrorResult({
        code: "template_error",
        message:
          "jinjaboard strategy: options.template is required (a path to the " +
          "template file, relative to the Home Assistant config directory).",
      });
    }

    const debugOption = config?.debug;
    const key = strategyKey(config);
    try {
      const result = await renderTemplate(hass, config);
      if (isEnvelope(result)) {
        if (result.debug) logDebugToConsole(template, result.debug, debugOption, result.config);
        setWatch(key, result.watch);
        return result.config;
      }
      setWatch(key, undefined);
      return result;
    } catch (err) {
      setWatch(key, undefined);
      if (debugOption) {
        console.error(`Jinjaboard: render failed for ${template}`, err);
      }
      return buildErrorResult(err as JinjaboardWsError);
    }
  };
}

// ---- live_update ------------------------------------------------------

/** Lovelace's own default `registryDependencies` (get-strategy.ts) — kept so
 * registry-driven templates (`area_entities()`, ...) still regenerate. */
const REGISTRY_KEYS = ["entities", "devices", "areas", "floors"] as const;

/** Iterating every state would otherwise re-render on *any* state change;
 * HA's own template entities rate-limit this case the same way. */
export const ALL_STATES_MIN_INTERVAL_MS = 60_000;

interface WatchEntry {
  watch: JinjaboardWatch;
  renderedAt: number;
}

/** Last render's dependencies, per strategy config (see `strategyKey`). */
const watches = new Map<string, WatchEntry>();

function setWatch(key: string, watch: JinjaboardWatch | undefined): void {
  if (watch) watches.set(key, { watch, renderedAt: Date.now() });
  else watches.delete(key);
}

/**
 * Identifies a strategy config across `generate()` and `shouldRegenerate()`.
 * Lovelace passes `generate()` the legacy-flattened config but
 * `shouldRegenerate()` the raw saved one (`{type, options}` — see
 * `StrategyConfig`), so flatten the same way, then serialize with sorted
 * keys so object identity and key order don't matter.
 */
function strategyKey(config: unknown): string {
  let value = config;
  if (
    typeof value === "object" &&
    value !== null &&
    Object.keys(value).length === 2 &&
    "options" in value &&
    typeof (value as { options: unknown }).options === "object"
  ) {
    const { options, ...rest } = value as { options: Record<string, unknown> };
    value = { ...rest, ...options };
  }
  return JSON.stringify(value, (_key, v: unknown) =>
    typeof v === "object" && v !== null && !Array.isArray(v)
      ? Object.fromEntries(Object.entries(v).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)))
      : v,
  );
}

function domainChanged(domains: string[], oldStates: Record<string, unknown>, newStates: Record<string, unknown>) {
  const inDomain = (id: string) => domains.includes(id.slice(0, id.indexOf(".")));
  for (const id in newStates) if (newStates[id] !== oldStates[id] && inDomain(id)) return true;
  for (const id in oldStates) if (!(id in newStates) && inDomain(id)) return true;
  return false;
}

/**
 * Lovelace's `checkStrategyShouldRegenerate` calls this on every `hass`
 * change (dashboard, view and section strategies alike); returning `true`
 * makes it call `generate()` again. Compares only the state objects the last
 * render actually read — `hass.states` entries are replaced, never mutated,
 * on change, so identity comparison is enough and cheap.
 */
export function shouldRegenerate(config: StrategyConfig, oldHass: HomeAssistant, newHass: HomeAssistant): boolean {
  if (REGISTRY_KEYS.some((k) => oldHass[k] !== newHass[k])) return true;
  const oldStates = oldHass.states;
  const newStates = newHass.states;
  if (!oldStates || !newStates || oldStates === newStates) return false;
  const entry = watches.get(strategyKey(config));
  if (!entry) return false;
  const { entities, domains, all_states } = entry.watch;
  if (entities.some((id) => oldStates[id] !== newStates[id])) return true;
  if (domains.length > 0 && domainChanged(domains, oldStates, newStates)) return true;
  return all_states && Date.now() - entry.renderedAt >= ALL_STATES_MIN_INTERVAL_MS;
}

/**
 * Defines a strategy custom element whose error result is always a bare
 * `{cards: [...]}` — shared by the view and section strategies, which
 * otherwise only differ in their registered tag name. The dashboard
 * strategy doesn't use this: its error result is dashboard-shaped.
 */
export function defineSimpleStrategy(tagName: string): void {
  class SimpleStrategy extends HTMLElement {
    static generate = createStrategyGenerate((error) => ({ cards: [errorCard(error)] }));
    static shouldRegenerate = shouldRegenerate;
  }
  customElements.define(tagName, SimpleStrategy);
}
