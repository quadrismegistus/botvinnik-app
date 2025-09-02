import {
  ActionIcon,
  Autocomplete,
  Input,
  MantineProvider,
  TextInput,
  Textarea,
  localStorageColorSchemeManager,
} from "@mantine/core";
import { Notifications } from "@mantine/notifications";
import { RouterProvider, createRouter } from "@tanstack/react-router";
import { getMatches } from "@tauri-apps/plugin-cli";
import { attachConsole, info } from "@tauri-apps/plugin-log";
import { getDefaultStore, useAtom, useAtomValue } from "jotai";
import { ContextMenuProvider } from "mantine-contextmenu";
import { useEffect, startTransition } from "react";
import { Helmet } from "react-helmet";
import {
  activeTabAtom,
  enginesAtom,
  persistEnginesAtom,
  fontSizeAtom,
  autoStartAnalysisAtom,
  enableAllAtom,
  nativeBarAtom,
  pieceSetAtom,
  primaryColorAtom,
  spellCheckAtom,
  storedDocumentDirAtom,
  tabsAtom,
} from "./state/atoms";

import "@/styles/chessgroundBaseOverride.css";
import "@/styles/chessgroundColorsOverride.css";

import "@mantine/charts/styles.css";
import "@mantine/core/styles.css";
import "@mantine/dates/styles.css";
import "@mantine/notifications/styles.css";
import "@mantine/tiptap/styles.css";

import "mantine-contextmenu/styles.css";
import "mantine-datatable/styles.css";

import "@/styles/global.css";

import { commands } from "./bindings";
import { requiredEngineSettings, saveEngines, type LocalEngine, resolveBundledEngine } from "@/utils/engines";
import { openFile } from "./utils/files";

const colorSchemeManager = localStorageColorSchemeManager({
  key: "mantine-color-scheme",
});

import ErrorComponent from "@/components/ErrorComponent";
import { documentDir, resolve } from "@tauri-apps/api/path";
import { routeTree } from "./routeTree.gen";
import { DndProvider } from "react-dnd";
import { HTML5Backend } from "react-dnd-html5-backend";

export type Dirs = {
  documentDir: string;
};

const router = createRouter({
  routeTree,
  defaultErrorComponent: ErrorComponent,
  context: {
    loadDirs: async () => {
      const store = getDefaultStore();
      // Detect Tauri by checking for __TAURI__ global object  
      const isTauri = '__TAURI__' in window;
      const doc = store.get(storedDocumentDirAtom) || (
        isTauri ? await resolve(await documentDir(), "EnCroissant") : "EnCroissant"
      );
      const dirs: Dirs = { documentDir: doc };
      return dirs;
    },
  },
});

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}

export default function App() {
  const primaryColor = useAtomValue(primaryColorAtom);
  const pieceSet = useAtomValue(pieceSetAtom);
  const [, setTabs] = useAtom(tabsAtom);
  const [, setActiveTab] = useAtom(activeTabAtom);
  const [engines, setEngines] = useAtom(enginesAtom);
  const autoStart = useAtomValue(autoStartAnalysisAtom);
  const [, enableAll] = useAtom(enableAllAtom);
  const persist = getDefaultStore().get(persistEnginesAtom) as any;

  useEffect(() => {
    (async () => {
      // Detect Tauri by checking for __TAURI__ global object
      const isTauri = '__TAURI__' in window;
      
      // Debug logging for platform detection
      try {
        console.info(`[APP] Platform detection - isTauri: ${isTauri}, hasTauriGlobal: ${'__TAURI__' in window}`);
      } catch {}
      
      let detach: () => void = () => {};
      if (isTauri) {
        try { await commands.closeSplashscreen(); } catch {}
        try { detach = await attachConsole(); } catch {}
        try { info("React app started successfully (desktop)"); } catch {}
      } else {
        try { console.info("React app started successfully (web)"); } catch {}
      }

      // Ensure a default WASM engine is present in all environments
      try {
        const hasWasm = engines.some(
          (e: any) => e.type === "local" && ((e as any).path?.startsWith?.("wasm:") || e.name.includes("WASM")),
        );
        if (!hasWasm) {
          const newEngine: LocalEngine = {
            type: "local",
            name: "Stockfish (WASM)",
            version: "17.1",
            path: "wasm:stockfish-17.1",
            image: "",
            elo: 3500,
            loaded: !isTauri, // in desktop, keep disabled by default if native is available
            settings: [
              { name: "MultiPV", value: 5 },
              { name: "Threads", value: 1 },
              { name: "Hash", value: 16 },
            ],
          } as any;
          const updated = [...engines, newEngine];
          setEngines(updated);
          try { await (persist as any)(updated as any); } catch {}
        }
      } catch {}

      if (isTauri) {
        // Try to add bundled native Stockfish and enable it by default.
        // Also migrate persisted WASM engine to be disabled in desktop.
        try {
          const nativeEngine = await resolveBundledEngine();
          if (nativeEngine) {
            try { info(`[ENGINE] resolved native engine path: ${nativeEngine.path}`); } catch {}
            let updated = [...engines];
            const hasNative = updated.some((e: any) => (e as any).path === nativeEngine.path);
            // Ensure WASM engine is disabled by default in desktop
            updated = updated.map((e: any) =>
              (e?.path?.startsWith?.("wasm:") || String(e?.name || "").includes("WASM"))
                ? { ...e, loaded: false }
                : e,
            );
            if (!hasNative) {
              updated.push(nativeEngine);
            } else {
              // Ensure native is enabled
              updated = updated.map((e: any) =>
                (e as any).path === nativeEngine.path ? { ...e, loaded: true } : e,
              );
            }
            setEngines(updated);
            try { await (persist as any)(updated as any); } catch {}

            // Auto-enable engines for analysis in desktop mode
            try {
              if (autoStart) startTransition(() => enableAll(true));
            } catch {}
          } else {
            try { info("[ENGINE] native engine not found; staying on WASM"); } catch {}
          }
        } catch {}

        try {
          const matches = await getMatches();
          if (matches.args.file.occurrences > 0) {
            try { info(`Opening file from command line: ${matches.args.file.value}`); } catch {}
            if (typeof matches.args.file.value === "string") {
              const file = matches.args.file.value;
              openFile(file, setTabs, setActiveTab);
            }
          }
        } catch {}
      }

      return () => {
        try { detach(); } catch {}
      };
    })();
  }, []);

  const fontSize = useAtomValue(fontSizeAtom);
  const spellCheck = useAtomValue(spellCheckAtom);

  useEffect(() => {
    document.documentElement.style.fontSize = `${fontSize}%`;
  }, [fontSize]);

  return (
    <>
      <Helmet>
        <link rel="stylesheet" href={`/pieces/${pieceSet}.css`} />
      </Helmet>
      <MantineProvider
        colorSchemeManager={colorSchemeManager}
        defaultColorScheme="dark"
        theme={{
          primaryColor,
          components: {
            ActionIcon: ActionIcon.extend({
              defaultProps: {
                variant: "transparent",
                color: "gray",
              },
            }),
            TextInput: TextInput.extend({
              defaultProps: {
                spellCheck: spellCheck,
              },
            }),
            Autocomplete: Autocomplete.extend({
              defaultProps: {
                spellCheck: spellCheck,
              },
            }),
            Textarea: Textarea.extend({
              defaultProps: {
                spellCheck: spellCheck,
              },
            }),
            Input: Input.extend({
              defaultProps: {
                // @ts-ignore
                spellCheck: spellCheck,
              },
            }),
          },
          colors: {
            dark: [
              "#C1C2C5",
              "#A6A7AB",
              "#909296",
              "#5c5f66",
              "#373A40",
              "#2C2E33",
              "#25262b",
              "#1A1B1E",
              "#141517",
              "#101113",
            ],
          },
        }}
      >
        <DndProvider backend={HTML5Backend}>
          <ContextMenuProvider>
            <Notifications />
            <RouterProvider router={router} />
          </ContextMenuProvider>
        </DndProvider>
      </MantineProvider>
    </>
  );
}
