import { type BestMoves, type EngineOptions, type GoMode, type Score } from "@/bindings";
import type { Platform } from "@/bindings";
import useSWR from "swr";
import { z } from "zod";
import { getBestMoves as webGetBestMoves, scoreAllMoves as webScoreAllMoves, stopEngine as webStopEngine, killEngine as webKillEngine } from "@/utils/engines.web";
// Detect Tauri by checking for __TAURI__ global object
export const isTauri = typeof window !== "undefined" && '__TAURI__' in window;

// Debug logging for detection
try {
  if (typeof console !== "undefined") {
    console.info(`[ENGINE] Platform detection - isTauri: ${isTauri}, hasTauriGlobal: ${typeof window !== "undefined" ? '__TAURI__' in window : false}`);
  }
} catch {}

// Dynamic import for Tauri provider
let tauriProvider: typeof import("@/utils/engines.tauri") | null = null;
const getTauriProvider = async () => {
  if (!tauriProvider && isTauri) {
    try {
      tauriProvider = await import("@/utils/engines.tauri");
      console.info("[ENGINE] Tauri provider loaded successfully");
    } catch (e) {
      console.error("[ENGINE] Failed to load Tauri provider:", e);
    }
  }
  return tauriProvider;
};

export const requiredEngineSettings = ["MultiPV", "Threads", "Hash"];

const goModeSchema: z.ZodSchema<GoMode> = z.union([
  z.object({
    t: z.literal("Depth"),
    c: z.number(),
  }),
  z.object({
    t: z.literal("Time"),
    c: z.number(),
  }),
  z.object({
    t: z.literal("Nodes"),
    c: z.number(),
  }),
  z.object({
    t: z.literal("Infinite"),
  }),
]);

const engineSettingsSchema = z.array(
  z.object({
    name: z.string(),
    value: z.string().or(z.number()).or(z.boolean()).nullable(),
  }),
);

export type EngineSettings = z.infer<typeof engineSettingsSchema>;

const localEngineSchema = z.object({
  type: z.literal("local"),
  name: z.string(),
  version: z.string(),
  path: z.string(),
  image: z.string().nullish(),
  elo: z.number().nullish(),
  downloadSize: z.number().nullish(),
  downloadLink: z.string().nullish(),
  loaded: z.boolean().nullish(),
  go: goModeSchema.nullish(),
  enabled: z.boolean().nullish(),
  settings: engineSettingsSchema.nullish(),
});

export type LocalEngine = z.infer<typeof localEngineSchema>;

const remoteEngineSchema = z.object({
  type: z.enum(["chessdb", "lichess"]),
  name: z.string(),
  url: z.string(),
  image: z.string().nullish(),
  loaded: z.boolean().nullish(),
  enabled: z.boolean().nullish(),
  go: goModeSchema.nullish(),
  settings: engineSettingsSchema.nullish(),
});

export type RemoteEngine = z.infer<typeof remoteEngineSchema>;

export const engineSchema = z.union([localEngineSchema, remoteEngineSchema]);
export type Engine = z.infer<typeof engineSchema>;

export async function saveEngines(_engines: Engine[]): Promise<void> { /* no-op in web-first */ }

export async function stopEngine(engine: LocalEngine, tab: string): Promise<void> {
  try { console.info("[ENGINE] stopEngine request", { engine, tab }); } catch {}
  if (isTauri && engine.path && !engine.path.startsWith("wasm:")) {
    const provider = await getTauriProvider();
    if (provider) {
      try { console.info("[ENGINE] using NATIVE stopEngine", { path: engine.path }); } catch {}
      return provider.stopEngine(engine.path, tab);
    } else {
      try { console.warn("[ENGINE] Tauri provider not available, falling back to WASM"); } catch {}
    }
  }
  const name = engine?.name || "Stockfish (WASM)";
  try { console.info("[ENGINE] using WASM stopEngine", { name }); } catch {}
  return webStopEngine(name, tab) as any;
}

export async function killEngine(engine: LocalEngine, tab: string): Promise<void> {
  try { console.info("[ENGINE] killEngine request", { engine, tab }); } catch {}
  if (isTauri && engine.path && !engine.path.startsWith("wasm:")) {
    const provider = await getTauriProvider();
    if (provider) {
      try { console.info("[ENGINE] using NATIVE killEngine", { path: engine.path }); } catch {}
      return provider.killEngine(engine.path, tab);
    } else {
      try { console.warn("[ENGINE] Tauri provider not available, falling back to WASM"); } catch {}
    }
  }
  try { console.info("[ENGINE] using WASM killEngine"); } catch {}
  return webKillEngine();
}

export async function getBestMoves(
  engine: LocalEngine,
  tab: string,
  goMode: GoMode,
  options: EngineOptions,
): Promise<[number, BestMoves[]] | null> {
  try { console.info("[ENGINE] getBestMoves request", { engine, tab, goMode, options }); } catch {}
  if (isTauri && engine.path && !engine.path.startsWith("wasm:")) {
    const provider = await getTauriProvider();
    if (provider) {
      try { console.info("[ENGINE] using NATIVE getBestMoves", { path: engine.path }); } catch {}
      // Use engine.path as id and path for native provider
      return provider.getBestMoves(engine.path, engine.path, tab, goMode, options) as any;
    } else {
      try { console.warn("[ENGINE] Tauri provider not available, falling back to WASM"); } catch {}
    }
  }
  try { console.info("[ENGINE] using WASM getBestMoves", { name: engine.name }); } catch {}
  return webGetBestMoves(engine.name, tab, goMode, options) as any;
}

export type MoveScore = { uci: string; score: Score };

export async function scoreAllMoves(
  engine: LocalEngine,
  goMode: GoMode,
  options: EngineOptions,
): Promise<MoveScore[]> {
  try { console.info("[ENGINE] scoreAllMoves request", { engine, goMode, options }); } catch {}
  if (isTauri && engine.path && !engine.path.startsWith("wasm:")) {
    const provider = await getTauriProvider();
    if (provider) {
      try { console.info("[ENGINE] using NATIVE scoreAllMoves", { path: engine.path }); } catch {}
      return provider.scoreAllMoves(engine.path, goMode, options) as any;
    } else {
      try { console.warn("[ENGINE] Tauri provider not available, falling back to WASM"); } catch {}
    }
  }
  try { console.info("[ENGINE] using WASM scoreAllMoves", { name: engine.name }); } catch {}
  return webScoreAllMoves(engine.name, goMode, options) as any;
}



export function useDefaultEngines(_os: Platform | undefined, opened: boolean) {
  const list: LocalEngine[] = [] as any;
  // Always surface WASM engine in all environments
  list.push({
    type: "local",
    name: "Stockfish (WASM)",
    version: "17.1",
    path: "wasm:stockfish-17.1",
    image: "",
    elo: 3500,
    loaded: !isTauri, // in desktop, prefer native by default
    settings: [
      { name: "MultiPV", value: 5 },
      { name: "Threads", value: 1 },
      { name: "Hash", value: 16 },
    ],
  } as any);

  if (isTauri && tauriProvider && opened) {
    // Try to include bundled native stockfish if available
    // Fire-and-forget; caller can merge later if needed
  }
  return { defaultEngines: list as unknown as LocalEngine[], error: undefined, isLoading: false };
}

/**
 * Resolve the absolute path to a bundled Stockfish binary for the current platform.
 * Returns null if not available (e.g., unsupported OS or resource missing).
 */
export async function getBundledStockfishPath(): Promise<string | null> { return null; }
export async function resolveBundledEngine(): Promise<LocalEngine | null> {
  if (!isTauri) return null;
  const provider = await getTauriProvider();
  if (!provider) return null;
  try {
    const path = await provider.getBundledStockfishPath();
    if (!path) return null;
    return {
      type: "local",
      name: "Stockfish (Native)",
      version: "17",
      path,
      image: "",
      elo: 3600,
      loaded: true,
      settings: [
        { name: "MultiPV", value: 5 },
        { name: "Threads", value: 2 },
        { name: "Hash", value: 128 },
      ],
    } as any;
  } catch (e) {
    console.error("[ENGINE] Failed to resolve bundled engine:", e);
    return null;
  }
}
