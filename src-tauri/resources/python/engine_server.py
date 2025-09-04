#!/usr/bin/env python3
"""
Async WebSocket server exposing Stockfish analysis with real-time streaming.

Usage:
  python engine_server.py --host 127.0.0.1 --port 8756 \
    --stockfish "/absolute/path/to/stockfish"

The server provides real-time chess analysis using the botvinnik library's
async functions for optimal performance and concurrency.

WebSocket Messages:

Client -> Server:
  { "type": "healthz" }
  { "type": "bestmove", "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "movetimeMs": 200 }
  { "type": "analyze", "fen": "...", "maxDepth": 20 }
  { "type": "cancel" }

Server -> Client:
  { "ok": true }  // healthz response
  { "type": "bestmove", "bestMove": "e2e4" }
  { "type": "progress", "fen": "...", "depth": 15, "progress": 75, "lines": [...] }
  { "type": "done", "fen": "..." }
  { "type": "error", "error": "message" }
  { "type": "cancelled", "cancelled": true }

Features:
- Real-time streaming analysis with progress updates
- Concurrent WebSocket connections
- Async engine management with proper cleanup
- Unified move format with win chances and WDL statistics
- Automatic Stockfish binary detection
"""
from botvinnik import *
import websockets


def _resolve_stockfish_path(cli_path: str | None) -> str:
    # Priority: CLI flag > env > common defaults
    if cli_path:
        return cli_path
    env_path = os.environ.get("STOCKFISH_PATH")
    if env_path:
        return env_path

    # Fallbacks for dev when running from project root or bundled resources
    candidates = []
    # Allow consumer to lay engine next to this script in ../engines
    here = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(here, "..", "engines", "stockfish"))
    # Add platform-specific typical names
    candidates.extend([
        os.path.join(here, "..", "engines", "stockfish-macos-m1-apple-silicon"),
        os.path.join(here, "..", "engines", "stockfish-macos-x86-64-bmi2"),
        os.path.join(here, "..", "engines", "stockfish-windows-x86-64-avx2.exe"),
        os.path.join(here, "..", "engines", "stockfish"),
    ])

    for path in candidates:
        if os.path.exists(path):
            return path

    raise FileNotFoundError(
        "Could not resolve Stockfish path. Provide --stockfish or set STOCKFISH_PATH"
    )


class WebSocketHandler:
    """WebSocket handler for async engine analysis."""

    def __init__(self):
        self.engine = None
        self.default_movetime_ms = 200
        self.active_connections: Set[websockets.WebSocketServerProtocol] = set()
        self.current_search_id = 0
        self.cancel_requested = False

    async def send_json(self, websocket: websockets.WebSocketServerProtocol, payload: dict):
        """Send JSON message over WebSocket."""
        try:
            await websocket.send(json.dumps(payload))
        except Exception:
            # Connection might be closed
            pass

    async def handle_message(self, websocket: websockets.WebSocketServerProtocol, message: str):
        """Handle incoming WebSocket message."""
        try:
            data = json.loads(message)
            msg_type = data.get("type")

            if msg_type == "healthz":
                await self.send_json(websocket, {"ok": True})

            elif msg_type == "bestmove":
                await self.handle_bestmove(websocket, data)

            elif msg_type == "analyze":
                await self.handle_analyze(websocket, data)

            elif msg_type == "cancel":
                await self.handle_cancel(websocket)

            else:
                await self.send_json(websocket, {"error": "unknown_message_type"})

        except json.JSONDecodeError:
            await self.send_json(websocket, {"error": "invalid_json"})
        except Exception as e:
            await self.send_json(websocket, {"error": str(e)})

    async def handle_bestmove(self, websocket: websockets.WebSocketServerProtocol, data: dict):
        """Handle bestmove request."""
        if self.engine is None:
            await self.send_json(websocket, {"error": "engine_not_ready"})
            return

        fen = data.get("fen", "").strip()
        if not fen:
            await self.send_json(websocket, {"error": "missing_fen"})
            return

        movetime_ms = data.get("movetimeMs", self.default_movetime_ms)

        try:
            # Use the new async unified moves logic
            best_move = None
            async for move in iter_unified_moves_async(
                fen,
                max_depth=10,  # Shallow search for best move
                engine_path=self.engine_path if hasattr(self, 'engine_path') else None
            ):
                if move.get('rank') == 1:  # Best move
                    best_move = move['move']
                    break

            if best_move:
                await self.send_json(websocket, {"type": "bestmove", "bestMove": best_move})
            else:
                await self.send_json(websocket, {"error": "no_move_found"})

        except Exception as e:
            await self.send_json(websocket, {"error": str(e)})

    async def handle_analyze(self, websocket: websockets.WebSocketServerProtocol, data: dict):
        """Handle analyze request with real-time streaming."""
        if self.engine is None:
            await self.send_json(websocket, {"error": "engine_not_ready"})
            return

        fen = data.get("fen", "").strip()
        if not fen:
            await self.send_json(websocket, {"error": "missing_fen"})
            return

        max_depth = data.get("maxDepth", DEFAULT_MAX_DEPTH)

        # Start a new search id and clear cancel flag
        self.current_search_id += 1
        my_id = self.current_search_id
        self.cancel_requested = False

        try:
            # Use the new async unified moves logic for real-time streaming
            engine_path = self.engine_path if hasattr(self, 'engine_path') else None
            iterr = iter_unified_moves_async(
                fen,
                max_depth=max_depth,
                engine_path=engine_path,
                yield_all_depths=True
            )
            async for move in iterr:
                # Check for cancellation
                if self.cancel_requested or my_id != self.current_search_id:
                    try:
                        if self.engine:
                            await self.engine.quit()
                    except Exception:
                        pass
                    break

                # Send progress update
                # depth = moves_depth[0]['depth'] if moves_depth and 'depth' in moves_depth[0] else 0
                # payload = {
                #     "type": "progress",
                #     "fen": fen,
                #     "depth": depth,
                #     "progress": min(100, int((depth / max_depth) * 100)),
                #     "moves": moves_depth
                # }
                payload = move
                print(payload)

                try:
                    await websocket.send(json.dumps(payload))
                except Exception:
                    # Client disconnected, stop analysis
                    try:
                        if self.engine:
                            await self.engine.quit()
                    except Exception:
                        pass
                    break

            # Send completion message
            try:
                await websocket.send(json.dumps({"type": "done", "fen": fen}))
            except Exception:
                pass

        except Exception as e:
            try:
                await websocket.send(json.dumps({"type": "error", "error": str(e)}))
            except Exception:
                pass

    async def handle_cancel(self, websocket: websockets.WebSocketServerProtocol):
        """Handle cancel request."""
        self.cancel_requested = True
        try:
            if self.engine:
                await self.engine.quit()
        except Exception:
            pass
        await self.send_json(websocket, {"type": "cancelled", "cancelled": True})


def find_free_port(preferred: int) -> int:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", preferred))
            return preferred
    except OSError:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]


async def websocket_handler(websocket: websockets.WebSocketServerProtocol, path: str, handler: WebSocketHandler):
    """Handle individual WebSocket connections."""
    handler.active_connections.add(websocket)
    try:
        async for message in websocket:
            try:
                await handler.handle_message(websocket, message)
            except Exception as e:
                print(f"Error handling message: {e}")
                import traceback
                traceback.print_exc()
                await handler.send_json(websocket, {"error": f"Internal server error: {str(e)}"})
    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        handler.active_connections.discard(websocket)


async def run_server(host: str, port: int, stockfish_path: str, default_movetime_ms: int):
    """Run the async WebSocket server."""
    # Create handler instance
    handler = WebSocketHandler()
    handler.default_movetime_ms = default_movetime_ms
    handler.engine_path = stockfish_path

    # Create async engine
    try:
        handler.engine = await create_engine(engine_path=stockfish_path, show_wdl=True)
    except Exception as e:
        logging.error(f"Failed to create engine: {e}")
        return

    # Create WebSocket server
    def create_handler(web_socket_handler):
        async def connection_handler(websocket):
            try:
                await websocket_handler(websocket, "/", web_socket_handler)
            except Exception as e:
                print(f"Error in connection handler: {e}")
                import traceback
                traceback.print_exc()
        return connection_handler

    server = await websockets.serve(
        create_handler(handler),
        host,
        port
    )

    print(json.dumps({"listening": True, "host": host, "port": port}), flush=True)

    try:
        await server.wait_closed()
    finally:
        try:
            if handler.engine:
                await handler.engine.quit()
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(description="Async WebSocket server for Stockfish analysis")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind to")
    parser.add_argument("--port", type=int, default=8756, help="Port to bind to")
    parser.add_argument("--stockfish", default=None, help="Path to Stockfish binary")
    parser.add_argument("--movetimeMs", type=int, default=200, help="Default move time in milliseconds")
    args = parser.parse_args()

    # Resolve Stockfish path
    stockfish_path = _resolve_stockfish_path(args.stockfish)

    # Try to use the requested port, fall back to free port if needed
    try:
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind((args.host, args.port))
        port = args.port
    except OSError:
        print(f"Port {args.port} is in use, finding free port...")
        port = find_free_port(args.port)

    # Run async server
    try:
        asyncio.run(run_server(args.host, port, stockfish_path, args.movetimeMs))
    except KeyboardInterrupt:
        print("\nServer shutting down...")
    except Exception as e:
        logging.error(f"Server error: {e}")
        raise


if __name__ == "__main__":
    main()


