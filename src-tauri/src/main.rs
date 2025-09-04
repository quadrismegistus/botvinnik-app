#![cfg_attr(
    all(not(debug_assertions), target_os = "windows"),
    windows_subsystem = "windows"
)]

mod chess;
mod db;
mod error;
mod fide;
mod fs;
mod lexer;
mod oauth;
mod opening;
mod pgn;
mod puzzle;

use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::{fs::create_dir_all, path::Path};

use chess::{BestMovesPayload, EngineProcess, ReportProgress};
use dashmap::DashMap;
use db::{DatabaseProgress, GameQueryJs, NormalizedGame, PositionStats};
use derivative::Derivative;
use fide::FidePlayer;
use log::LevelFilter;
use oauth::AuthState;
use specta_typescript::{BigIntExportBehavior, Typescript};
use sysinfo::SystemExt;
use tauri::path::BaseDirectory;
use tauri::{Manager, Window};
use tauri_plugin_log::{Target, TargetKind};

use crate::chess::{
    analyze_game, clear_engine_cache, get_cache_stats, get_engine_config, get_engine_logs, 
    kill_engine, kill_engines, stop_engine, score_all_moves,
};
use crate::db::{
    append_game, clear_games, convert_pgn, create_indexes, delete_database, delete_db_game,
    delete_empty_games, delete_indexes, export_to_pgn, get_player, get_players_game_info,
    get_tournaments, search_position,
};
use crate::fide::{download_fide_db, find_fide_player};
use crate::fs::{set_file_as_executable, DownloadProgress};
use crate::lexer::lex_pgn;
use crate::oauth::authenticate;
use crate::pgn::{count_pgn_games, delete_game, read_games, write_game};
use crate::puzzle::{get_puzzle, get_puzzle_db_info};
use crate::{
    chess::get_best_moves,
    db::{
        delete_duplicated_games, edit_db_info, get_db_info, get_games, get_players, merge_players,
    },
    fs::{download_file, file_exists, get_file_metadata},
    opening::{get_opening_from_fen, get_opening_from_name, search_opening_name},
};
use tokio::sync::{RwLock, Semaphore};

pub type GameData = (
    i32,
    i32,
    i32,
    Option<String>,
    Option<String>,
    Vec<u8>,
    Option<String>,
    i32,
    i32,
    i32,
);

#[derive(Derivative)]
#[derivative(Default)]
pub struct AppState {
    connection_pool: DashMap<
        String,
        diesel::r2d2::Pool<diesel::r2d2::ConnectionManager<diesel::SqliteConnection>>,
    >,
    line_cache: DashMap<(GameQueryJs, PathBuf), (Vec<PositionStats>, Vec<NormalizedGame>)>,
    db_cache: Mutex<Vec<GameData>>,
    #[derivative(Default(value = "Arc::new(Semaphore::new(2))"))]
    new_request: Arc<Semaphore>,
    pgn_offsets: DashMap<String, Vec<u64>>,
    fide_players: RwLock<Vec<FidePlayer>>,
    engine_processes: DashMap<(String, String), Arc<tokio::sync::Mutex<EngineProcess>>>,
    auth: AuthState,
    #[derivative(Default(value = "Arc::new(tokio::sync::Mutex::new(None))"))]
    python_server: Arc<tokio::sync::Mutex<Option<Child>>>,
    #[derivative(Default(value = "Arc::new(tokio::sync::Mutex::new(None))"))]
    python_server_port: Arc<tokio::sync::Mutex<Option<u16>>>,
}

const REQUIRED_DIRS: &[(BaseDirectory, &str)] = &[
    (BaseDirectory::AppData, "engines"),
    (BaseDirectory::AppData, "db"),
    (BaseDirectory::AppData, "presets"),
    (BaseDirectory::AppData, "puzzles"),
    (BaseDirectory::AppData, "documents"),
    (BaseDirectory::Document, "EnCroissant"),
];

#[tauri::command]
#[specta::specta]
async fn close_splashscreen(window: Window) -> Result<(), String> {
    window
        .get_webview_window("main")
        .expect("no window labeled 'main' found")
        .show()
        .unwrap();
    Ok(())
}

fn main() {
    let specta_builder = tauri_specta::Builder::new()
        .commands(tauri_specta::collect_commands!(
            close_splashscreen,
            find_fide_player,
            start_python_engine_server,
            stop_python_engine_server,
            get_best_moves,
            score_all_moves,
            analyze_game,
            stop_engine,
            kill_engine,
            kill_engines,
            get_engine_logs,
            memory_size,
            get_bundled_stockfish_path,
            get_puzzle,
            search_opening_name,
            get_opening_from_fen,
            get_opening_from_name,
            get_players_game_info,
            get_engine_config,
            file_exists,
            get_file_metadata,
            merge_players,
            convert_pgn,
            get_player,
            count_pgn_games,
            read_games,
            lex_pgn,
            is_bmi2_compatible,
            delete_game,
            delete_duplicated_games,
            delete_empty_games,
            clear_games,
            set_file_as_executable,
            delete_indexes,
            create_indexes,
            edit_db_info,
            append_game,
            delete_db_game,
            delete_database,
            export_to_pgn,
            authenticate,
            write_game,
            download_fide_db,
            download_file,
            get_tournaments,
            get_db_info,
            get_games,
            search_position,
            get_players,
            get_puzzle_db_info,
            clear_engine_cache,
            get_cache_stats
        ))
        .events(tauri_specta::collect_events!(
            BestMovesPayload,
            DatabaseProgress,
            DownloadProgress,
            ReportProgress
        ));

    #[cfg(debug_assertions)]
    specta_builder
        .export(
            Typescript::default().bigint(BigIntExportBehavior::BigInt),
            "../src/bindings/generated.ts",
        )
        .expect("Failed to export types");

    #[cfg(debug_assertions)]
    let log_targets = [TargetKind::Stdout, TargetKind::Webview];

    #[cfg(not(debug_assertions))]
    let log_targets = [
        TargetKind::Stdout,
        TargetKind::LogDir {
            file_name: Some(String::from("en-croissant.log")),
        },
    ];

    tauri::Builder::default()
        .plugin(tauri_plugin_window_state::Builder::new().build())
        .plugin(tauri_plugin_process::init())
        .plugin(
            tauri_plugin_log::Builder::default()
                .targets(log_targets.map(Target::new))
                .level(LevelFilter::Info)
                .build(),
        )
        .invoke_handler(specta_builder.invoke_handler())
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_http::init())
        .plugin(tauri_plugin_fs::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_os::init())
        .setup(move |app| {
            log::info!("Setting up application");

            log::info!("Checking for required directories");
            for (dir, path) in REQUIRED_DIRS.iter() {
                let path = app.path().resolve(path, *dir);
                if let Ok(path) = path {
                    if !Path::new(&path).exists() {
                        log::info!("Creating directory {}", path.to_string_lossy());
                        create_dir_all(&path).unwrap();
                    }
                };
            }

            // #[cfg(any(windows, target_os = "macos"))]
            // set_shadow(&app.get_webview_window("main").unwrap(), true).unwrap();

            specta_builder.mount_events(app);

            // Auto-open DevTools in debug builds to surface console by default
            #[cfg(debug_assertions)]
            if let Some(win) = app.get_webview_window("main") {
                let _ = win.open_devtools();
            }

            #[cfg(desktop)]
            app.handle().plugin(tauri_plugin_cli::init())?;

            #[cfg(desktop)]
            app.handle()
                .plugin(tauri_plugin_updater::Builder::new().build())?;

            log::info!("Finished rust initialization");

            Ok(())
        })
        .manage(AppState::default())
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}

#[tauri::command]
#[specta::specta]
fn is_bmi2_compatible() -> bool {
    #[cfg(any(target_arch = "x86", target_arch = "x86_64"))]
    if is_x86_feature_detected!("bmi2") {
        return true;
    }
    false
}

#[tauri::command]
#[specta::specta]
fn memory_size() -> u32 {
    let total_bytes = sysinfo::System::new_all().total_memory();
    (total_bytes / 1024 / 1024) as u32
}

#[tauri::command]
#[specta::specta]
fn get_bundled_stockfish_path(app: tauri::AppHandle) -> Result<String, crate::error::Error> {
    let resource_dir = app.path().resource_dir().map_err(|_| {
        std::io::Error::new(std::io::ErrorKind::NotFound, "resource_dir not available")
    })?;

    #[cfg(target_os = "macos")]
    let relative = {
        #[cfg(target_arch = "aarch64")]
        { std::path::Path::new("resources").join("engines").join("stockfish-macos-m1-apple-silicon") }
        #[cfg(target_arch = "x86_64")]
        { std::path::Path::new("resources").join("engines").join("stockfish-macos-x86-64-bmi2") }
    };

    #[cfg(target_os = "windows")]
    let relative = std::path::Path::new("resources").join("engines").join("stockfish-windows-x86-64-avx2.exe");

    #[cfg(not(any(target_os = "macos", target_os = "windows")))]
    return Err(crate::error::Error::NoMatchFound);

    let full = resource_dir.join(&relative);
    if full.exists() {
        return Ok(full.to_string_lossy().to_string());
    }

    // Development fallback: use path inside the repo (src-tauri/resources/engines/...)
    // This helps during `tauri dev` where resources may not yet be packaged to resource_dir
    let dev_root = std::env::current_dir().unwrap_or_else(|_| std::path::PathBuf::from("."));
    let dev_full = dev_root.join(&relative);
    if dev_full.exists() {
        return Ok(dev_full.to_string_lossy().to_string());
    }

    // Additional explicit dev fallback when current_dir is project root
    let explicit_dev_full = dev_root.join("src-tauri").join(&relative);
    if explicit_dev_full.exists() {
        return Ok(explicit_dev_full.to_string_lossy().to_string());
    }

    Err(crate::error::Error::NoMatchFound)
}

fn get_python_server_script_path(app: &tauri::AppHandle) -> Result<PathBuf, crate::error::Error> {
    let resource_dir = app.path().resource_dir().map_err(|_| {
        std::io::Error::new(std::io::ErrorKind::NotFound, "resource_dir not available")
    })?;

    let relative = std::path::Path::new("resources")
        .join("python")
        .join("engine_server.py");

    let full = resource_dir.join(&relative);
    if full.exists() {
        return Ok(full);
    }

    let dev_root = std::env::current_dir().unwrap_or_else(|_| std::path::PathBuf::from("."));
    let dev_full = dev_root.join(&relative);
    if dev_full.exists() {
        return Ok(dev_full);
    }

    let explicit_dev_full = dev_root.join("src-tauri").join(&relative);
    if explicit_dev_full.exists() {
        return Ok(explicit_dev_full);
    }

    Err(crate::error::Error::NoMatchFound)
}

fn resolve_python_executable() -> String {
    if let Ok(py) = std::env::var("PYTHON") {
        if !py.is_empty() {
            return py;
        }
    }
    // Prefer python3 on Unix-like systems
    if cfg!(target_os = "macos") || cfg!(target_os = "linux") {
        return String::from("python3");
    }
    String::from("python")
}

#[tauri::command]
#[specta::specta]
async fn start_python_engine_server(app: tauri::AppHandle, movetime_ms: Option<u32>) -> Result<u16, crate::error::Error> {
    // Return existing port if already running
    {
        let state = app.state::<AppState>();
        let mut guard = state.python_server.lock().await;
        if let Some(child) = guard.as_mut() {
            if child.try_wait().ok().flatten().is_none() {
                // still running
                let port_guard = state.python_server_port.lock().await;
                if let Some(port) = *port_guard {
                    return Ok(port);
                }
            }
        }
    }

    let script = get_python_server_script_path(&app)?;
    let stockfish_path = get_bundled_stockfish_path(app.clone())?;
    let python = resolve_python_executable();

    let mut cmd = Command::new(python);
    cmd.arg(script)
        .arg("--host")
        .arg("127.0.0.1")
        .arg("--port")
        .arg("8756")
        .arg("--stockfish")
        .arg(stockfish_path)
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());

    if let Some(ms) = movetime_ms {
        cmd.arg("--movetimeMs").arg(ms.to_string());
    }

    let mut child = cmd.spawn()?;
    let stdout = child.stdout.take().ok_or(crate::error::Error::NoStdout)?;
    let reader = BufReader::new(stdout);

    // Read first JSON line announcing the listening port
    let mut port: Option<u16> = None;
    for line in reader.lines().take(1) {
        if let Ok(text) = line {
            if let Ok(v) = serde_json::from_str::<serde_json::Value>(&text) {
                if v.get("listening").and_then(|b| b.as_bool()) == Some(true) {
                    if let Some(p) = v.get("port").and_then(|p| p.as_u64()) {
                        port = Some(p as u16);
                    }
                }
            }
        }
    }

    let port = port.ok_or(crate::error::Error::NoMatchFound)?;

    // Save child and port
    {
        let state = app.state::<AppState>();
        let mut guard = state.python_server.lock().await;
        *guard = Some(child);
        let mut pguard = state.python_server_port.lock().await;
        *pguard = Some(port);
    }

    Ok(port)
}

#[tauri::command]
#[specta::specta]
async fn stop_python_engine_server(app: tauri::AppHandle) -> Result<(), crate::error::Error> {
    let state = app.state::<AppState>();
    let mut guard = state.python_server.lock().await;
    if let Some(child) = guard.as_mut() {
        let _ = child.kill();
    }
    *guard = None;
    let mut pguard = state.python_server_port.lock().await;
    *pguard = None;
    Ok(())
}
