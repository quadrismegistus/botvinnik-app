import type { BestMoves, EngineOptions, GoMode, Score } from "@/bindings";
import { commands } from "@/bindings";
import { unwrap } from "@/utils/unwrap";

export type MoveScore = { uci: string; score: Score };

export async function getBestMoves(
  id: string,
  enginePath: string,
  tab: string,
  goMode: GoMode,
  options: EngineOptions,
): Promise<[number, BestMoves[]] | null> {
  try { console.info("[NATIVE] getBestMoves invoke", { id, enginePath, tab, goMode, options }); } catch {}
  const res = await commands.getBestMoves(id, enginePath, tab, goMode, options);
  return unwrap(res);
}

export async function scoreAllMoves(
  enginePath: string,
  goMode: GoMode,
  options: EngineOptions,
): Promise<MoveScore[]> {
  try { console.info("[NATIVE] scoreAllMoves invoke", { enginePath, goMode, options }); } catch {}
  const res = await commands.scoreAllMoves(enginePath, goMode, options);
  return unwrap(res);
}

export async function stopEngine(enginePath: string, tab: string): Promise<void> {
  try { console.info("[NATIVE] stopEngine invoke", { enginePath, tab }); } catch {}
  await unwrap(await commands.stopEngine(enginePath, tab));
}

export async function killEngine(enginePath: string, tab: string): Promise<void> {
  try { console.info("[NATIVE] killEngine invoke", { enginePath, tab }); } catch {}
  await unwrap(await commands.killEngine(enginePath, tab));
}

export async function getBundledStockfishPath(): Promise<string | null> {
  try {
    const path = unwrap(await commands.getBundledStockfishPath());
    try { console.info("[NATIVE] bundled path", { path }); } catch {}
    // Ensure the binary exists and is executable
    const exists = unwrap(await commands.fileExists(path));
    if (!exists) return null;
    try { await unwrap(await commands.setFileAsExecutable(path)); } catch {}
    return path;
  } catch {
    try { console.warn("[NATIVE] bundled path not found"); } catch {}
    return null;
  }
}


