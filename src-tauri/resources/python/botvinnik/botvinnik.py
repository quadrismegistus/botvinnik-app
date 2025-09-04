from . import *
from collections import defaultdict
from typing import List, Dict, Any, Iterable, Union, Optional, AsyncIterable, Tuple
import math
import pandas as pd

async def iter_unified_moves_by_depth_async(fen: str, max_depth: int = DEFAULT_MAX_DEPTH, engine_path: str = None, pending=False, **kwargs) -> AsyncIterable[Dict[str, Any]]:
    """
    Reformat raw python-chess analysis data into UnifiedMove format.
    """
    stack = []
    depth = None
    async for info in iter_unified_moves_async(fen, max_depth=max_depth, engine_path=engine_path, **kwargs):
        if depth is None:
            depth = info['depth']
        if depth != info['depth']:
            yield stack
            stack = []
            depth = info['depth']
        stack.append(info)
    if stack:
        yield stack

async def iter_unified_moves_async(fen: str, max_depth: int = DEFAULT_MAX_DEPTH, engine_path: str = None, pending=False, **kwargs) -> AsyncIterable[Dict[str, Any]]:
    """
    Reformat raw python-chess analysis data into UnifiedMove format.

    Args:
        analysis_stream: Async iterable of analysis info dicts
        fen: Position FEN string
        engine_name: Name of the engine for attribution

    Yields:
        Dict in UnifiedMove format matching TypeScript interface
    """
    board = chess.Board(fen)
    all_moves = []  # Collect all moves for ranking
    if pending:
        analysis_stream = pending_evaluate_fen_async(fen, max_depth=max_depth, engine_path=engine_path, **kwargs)
    else:
        analysis_stream = evaluate_fen_async(fen, max_depth=max_depth, engine_path=engine_path, **kwargs)

    engine_path = engine_path or detect_stockfish_binary()
    engine_name = get_engine_name(engine_path)

    async for info in analysis_stream:
        if not isinstance(info, dict) or 'pv' not in info or not info['pv']:
            continue

        # Extract basic move info
        first_move = info['pv'][0]
        move_uci = first_move.uci()
        move_san = board.san(first_move)

        # Convert score to unified format
        score_dict = None
        win_chance = None

        if 'score' in info:
            score = info['score']
            if score.is_mate():
                score_dict = {
                    "type": "mate",
                    "value": score.mate()
                }
                # Calculate win chance for mate scores
                mate_moves = abs(score.mate())
                if mate_moves <= 10:  # Close mates
                    win_chance = 90 if score.mate() > 0 else 10
                else:  # Distant mates
                    win_chance = 70 if score.mate() > 0 else 30
            else:
                cp_score = score.white().score() or 0
                score_dict = {
                    "type": "cp",
                    "value": cp_score
                }

                # Calculate win chance from centipawn score
                win_chance = 1 / (1 + math.exp(-cp_score / 400)) * 100

        # Extract WDL if available
        wdl_dict = None
        if 'wdl' in info:
            wdl = info['wdl']
            # PovWdl needs to be converted to Wdl using .relative
            try:
                wdl_relative = wdl.relative
                wdl_dict = {
                    "wins": int(wdl_relative.wins),
                    "draws": int(wdl_relative.draws),
                    "losses": int(wdl_relative.losses)
                }
            except (AttributeError, TypeError):
                # Fallback: try accessing directly if the WDL object is different
                try:
                    wdl_dict = {
                        "wins": int(wdl.wins),
                        "draws": int(wdl.draws),
                        "losses": int(wdl.losses)
                    }
                except AttributeError:
                    # If all else fails, skip WDL
                    wdl_dict = None

        # Convert PV to UCI and SAN lists
        pv_uci = [m.uci() for m in info['pv']]
        pv_san = []

        # Generate SAN moves and metadata
        temp_board = board.copy(stack=False)
        san_meta = []

        for move in info['pv']:
            try:
                san = temp_board.san(move)
                pv_san.append(san)

                # Generate metadata for this move
                from_sq = move.from_square
                to_sq = move.to_square
                piece = temp_board.piece_at(from_sq)

                meta = {
                    "san": san,
                    "pieceLetter": "",
                    "pieceColor": "white" if piece and piece.color else "black",
                    "isCapture": temp_board.is_capture(move)
                }

                if piece:
                    meta["pieceLetter"] = piece.symbol().lower()

                if from_sq is not None:
                    meta["fromSquare"] = chess.square_name(from_sq)
                    file_idx = chess.square_file(from_sq)
                    rank_idx = chess.square_rank(from_sq)
                    meta["fromSquareColor"] = "light" if (file_idx + rank_idx) % 2 == 0 else "dark"

                if to_sq is not None:
                    meta["toSquare"] = chess.square_name(to_sq)
                    file_idx = chess.square_file(to_sq)
                    rank_idx = chess.square_rank(to_sq)
                    meta["toSquareColor"] = "light" if (file_idx + rank_idx) % 2 == 0 else "dark"

                if move.promotion:
                    promo_piece = move.promotion
                    meta["promotion"] = promo_piece.symbol().lower()

                # Generate icon filename
                if piece:
                    pc = "l" if piece.color else "d"
                    sc = meta.get("fromSquareColor", "l")[0] if meta.get("fromSquareColor") else "l"
                    meta["iconFilename"] = f"Chess_{piece.symbol().lower()}{pc}{sc}45.svg"

                san_meta.append(meta)
                temp_board.push(move)

            except Exception:
                break

        # Get first move metadata for top-level move
        first_move_meta = san_meta[0] if san_meta else {}
        piece_letter = first_move_meta.get("pieceLetter", "")
        piece_color = first_move_meta.get("pieceColor", "white")
        piece_square_color = first_move_meta.get("fromSquareColor", "light")
        icon_filename = first_move_meta.get("iconFilename")

        # Build unified move dict
        unified_move = {
            "move": move_uci,
            "san": move_san,
            "source": "engine",
            "rank": info.get('multipv', 1),

            # Engine analysis
            "score": score_dict,
            "winChance": win_chance,
            "depth": info.get('depth', 0),
            "nodes": info.get('nodes', 0),
            "engineName": engine_name,
            "pv": pv_uci,
            "sanMoves": pv_san,

            # Metadata
            "sanMeta": san_meta,
            "pieceLetter": piece_letter,
            "pieceColor": piece_color,
            "pieceSquareColor": piece_square_color,
            "iconFilename": icon_filename,

            # WDL stats
            "wdl": wdl_dict,

            # Additional info
            "time": info.get('time', 0),
            "nps": info.get('nps', 0),
            "seldepth": info.get('seldepth', 0),
            "tbhits": info.get('tbhits', 0),
            "hashfull": info.get('hashfull', 0),
        }

        all_moves.append(unified_move)
    
    for move in postprocess_unified_moves(all_moves):
        yield move

def postprocess_unified_moves(all_moves: List[Dict[str, Any]]):
    # Post-process: calculate confidence and pctBest
    if all_moves:
        # Calculate confidence based on winChance
        max_win_chance = max((m.get('winChance', 0) or 0) for m in all_moves)
        for move in all_moves:
            win_chance = move.get('winChance', 50) or 50
            if max_win_chance > 0:
                move['confidence'] = (win_chance / max_win_chance) * 100
                move['pctBest'] = (win_chance / max_win_chance) * 100
            else:
                move['confidence'] = 50
                move['pctBest'] = 100
            yield move

def get_unified_moves(fen: str, *args, **kwargs) -> Iterable[Dict[str, Any]]:
    async def run_analysis():
        l = []
        async for move in iter_unified_moves_async(fen, *args, **kwargs):
            l.append(move)
        return l
    
    return run_sync(run_analysis())

def get_unified_moves_df(fen: str, *args, **kwargs) -> pd.DataFrame:
    return pd.DataFrame(get_unified_moves(fen, *args, **kwargs))

async def evaluate_all_moves(engine, fen, max_depth=DEFAULT_MAX_DEPTH, multipv=DEFAULT_MULTIPV, **kwargs):
    with await engine.analysis(
        chess.Board(fen), 
        chess.engine.Limit(depth=max_depth),
        multipv=multipv,
        **kwargs
    ) as analysis:
        async for info in analysis:
            yield info

async def evaluate_fen_async(
    fen: str = chess.STARTING_FEN,
    max_depth: int = DEFAULT_MAX_DEPTH,
    engine_path: str = None,
    *,
    threads: Optional[int] = None,
    hash_mb: Optional[int] = None,
    debug: bool = False,
    use_cache: bool = True,
    multipv: int = DEFAULT_MULTIPV,
    format_as_unified: bool = False,  # New parameter
    yield_all_depths: bool = False,
    **kwargs,
) -> AsyncIterable[Union[Dict[str, Any], Tuple[int, List[Dict[str, Any]]]]]:
    """
    Use python-chess with MultiPV to analyze all legal moves in real-time.
    Yields results by depth as they come in.
    """

    if use_cache:
        cached_analysis = get_cached_analysis(fen, max_depth, engine_path)
        if cached_analysis:
            for result in cached_analysis:
                depth = result.get('depth')
                if yield_all_depths or depth == max_depth:
                    yield result
            return

    # Use the unified create_engine function
    engine = await create_engine(
        engine_path=engine_path,
        threads=threads,
        hash_mb=hash_mb,
        show_wdl=True,
        debug=debug
    )

    info_by_depth = defaultdict(list)
    async for info in evaluate_all_moves(
        engine, 
        fen, 
        max_depth=max_depth, 
        multipv=multipv,
        **kwargs
    ):
        if type(info) == dict and 'depth' in info:
            depth = info.get('depth')
            if depth is not None:    
                info_by_depth[depth].append(info)
            if yield_all_depths or depth == max_depth:
                yield info

    set_cached_analysis(info_by_depth, fen, engine_path)



async def pending_evaluate_fen_async(fen: str = chess.STARTING_FEN, max_depth: int = DEFAULT_MAX_DEPTH, engine_path: str = None, n_tries: int = 10, sleep_time: float = 1, **kwargs):
    """
    Periodically check in on stash for cached analysis.
    """

    for _ in range(n_tries):
        info_l = get_cached_analysis(fen, max_depth, engine_path)
        if info_l is not None:
            for info in info_l:
                yield info
            return
        await asyncio.sleep(sleep_time)
    return



def evaluate_fen(fen: str = chess.STARTING_FEN, max_depth: int = DEFAULT_MAX_DEPTH, engine_path: str = None, **kwargs):
    """
    Synchronous wrapper for evaluate_fen_async that works in any environment.
    """
    async def run_evaluation():
        results = []
        async for info in evaluate_fen_async(fen, max_depth, engine_path, **kwargs):
            results.append(info)
        return results
    
    return run_sync(run_evaluation())

# Create sync versions of async functions using the decorator
check_engine_options_sync = make_sync(check_engine_options)
create_engine_sync = make_sync(create_engine)
create_fast_engine_sync = make_sync(create_fast_engine)
create_powerful_engine_sync = make_sync(create_powerful_engine)
create_debug_engine_sync = make_sync(create_debug_engine)


## Functions

