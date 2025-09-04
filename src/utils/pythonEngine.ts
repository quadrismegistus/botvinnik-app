import { invoke } from "@tauri-apps/api/core";

export type PythonEngineServer = {
  port: number;
  baseUrl: string;
};

export async function ensurePythonEngineServerStarted(
  movetimeMs?: number,
): Promise<PythonEngineServer> {
  const port = await invoke<number>("start_python_engine_server", {
    movetimeMs,
  });
  return { port, baseUrl: `http://127.0.0.1:${port}` };
}

export async function stopPythonEngineServer(): Promise<void> {
  await invoke("stop_python_engine_server");
}

export async function fetchBestMove(
  baseUrl: string,
  fen: string,
  movetimeMs?: number,
): Promise<string | null> {
  const url = new URL("/bestmove", baseUrl);
  url.searchParams.set("fen", fen);
  if (typeof movetimeMs === "number") {
    url.searchParams.set("movetimeMs", String(movetimeMs));
  }
  const res = await fetch(url.toString());
  if (!res.ok) {
    throw new Error(`Engine server error: ${res.status}`);
  }
  const json = (await res.json()) as { bestMove?: string | null };
  return json.bestMove ?? null;
}


