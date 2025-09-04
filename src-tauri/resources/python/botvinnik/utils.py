from . import *

def detect_stockfish_binary() -> str:
    """
    Detect the appropriate Stockfish binary for the current platform.
    Returns the filename of the best-matching Stockfish binary.
    Raises FileNotFoundError if no suitable binary is found.
    """
    system = platform.system()
    machine = platform.machine().lower()
    candidates = []

    if system == "Darwin":
        if "arm" in machine or "aarch64" in machine:
            candidates.append("stockfish-macos-m1-apple-silicon")
        if "x86_64" in machine or "amd64" in machine:
            candidates.append("stockfish-macos-x86-64-bmi2")
        candidates.append("stockfish")
    elif system == "Windows":
        candidates.append("stockfish-windows-x86-64-avx2.exe")
        candidates.append("stockfish")
    elif system == "Linux":
        # No bundled Linux binary by default, but allow fallback
        candidates.append("stockfish")
    else:
        candidates.append("stockfish")

    for candidate in candidates:
        candidate_path = os.path.join(ENGINES_DIR, candidate)
        if os.path.exists(candidate_path) and os.access(candidate_path, os.X_OK):
            return candidate_path

    raise FileNotFoundError(
        f"No suitable Stockfish binary found for platform {system} ({machine}) in {ENGINES_DIR}"
    )

def is_jupyter() -> bool:
    """Check if we're running in a Jupyter/IPython environment."""
    try:
        get_ipython()
        return True
    except NameError:
        return False

def run_sync(coro: Awaitable[T]) -> T:
    """
    Universal utility to run async functions synchronously.
    Works both inside and outside Jupyter environments.
    
    Args:
        coro: The coroutine/awaitable to run
        
    Returns:
        The result of the coroutine
        
    Raises:
        RuntimeError: If in Jupyter but nest_asyncio is not available
        
    Example:
        # Instead of:
        # result = asyncio.run(my_async_function())
        
        # Use:
        result = run_sync(my_async_function())
    """
    if is_jupyter():
        # We're in Jupyter/IPython
        try:
            import nest_asyncio
            nest_asyncio.apply()
            
            # Use the existing event loop
            loop = asyncio.get_event_loop()
            return loop.run_until_complete(coro)
            
        except ImportError:
            raise RuntimeError(
                "nest_asyncio is required to run async functions in Jupyter. "
                "Install with: pip install nest-asyncio"
            )
    else:
        # We're in a regular Python environment
        try:
            # Try to get the current loop
            loop = asyncio.get_running_loop()
            # If we get here, there's already a loop running, which shouldn't happen
            # in a regular script, but let's handle it anyway
            raise RuntimeError(
                "Cannot use run_sync when an event loop is already running. "
                "Use 'await' instead, or run from a different context."
            )
        except RuntimeError:
            # No loop is running, we can use asyncio.run
            return asyncio.run(coro)

def make_sync(async_func: Callable[..., Awaitable[T]]) -> Callable[..., T]:
    """
    Decorator to create a synchronous version of an async function.
    
    Args:
        async_func: The async function to wrap
        
    Returns:
        A synchronous function that calls run_sync internally
        
    Example:
        @make_sync
        async def my_async_function(x, y):
            await asyncio.sleep(1)
            return x + y
            
        # Now you can call it synchronously:
        result = my_async_function(1, 2)
    """
    def sync_wrapper(*args, **kwargs):
        return run_sync(async_func(*args, **kwargs))
    
    # Preserve function metadata
    sync_wrapper.__name__ = async_func.__name__
    sync_wrapper.__doc__ = async_func.__doc__
    sync_wrapper.__annotations__ = async_func.__annotations__
    
    return sync_wrapper



async def create_engine(
    engine_path: str = None,
    *,
    threads: Optional[int] = None,
    hash_mb: Optional[int] = None,
    show_wdl: bool = True,
    configure_options: bool = True,
    debug: bool = False
) -> chess.engine.Protocol:
    """
    Create and configure a chess engine with comprehensive setup.
    
    Args:
        engine_path: Path to engine binary (auto-detected if None)
        threads: Number of threads (defaults to engine default)
        hash_mb: Hash table size in MB (defaults to engine default)
        show_wdl: Enable Win/Draw/Loss statistics if supported
        configure_options: Whether to automatically configure supported options
        debug: Enable debug output
        
    Returns:
        Configured chess engine protocol
    """
    if engine_path is None:
        engine_path = detect_stockfish_binary()
    
    if debug:
        print(f"Creating engine from: {engine_path}")
    
    # Create the engine connection
    transport, engine = await chess.engine.popen_uci(engine_path)
    
    try:
        if debug:
            print(f"Engine ID: {engine.id}")
            print(f"Available options: {list(engine.options.keys())}")
        
        if configure_options:
            # Configure engine with only supported options (excluding automatically managed ones)
            opts = {}
            
            # Check what options are available and only set supported ones
            available_options = engine.options
            
            # MultiPV is automatically managed by python-chess, don't set it here
            # It will be passed to the analysis() method instead
            
            if show_wdl and "UCI_ShowWDL" in available_options:
                opts["UCI_ShowWDL"] = True
                
            # UCI_AnalyseMode is not supported by all engines, so skip it
            # if "UCI_AnalyseMode" in available_options:
            #     opts["UCI_AnalyseMode"] = True
            
            if threads and "Threads" in available_options:
                opts["Threads"] = threads
                
            if hash_mb and "Hash" in available_options:
                opts["Hash"] = hash_mb
            
            if debug:
                print(f"Configuring engine with options: {opts}")
                
            if opts:  # Only configure if we have options to set
                await engine.configure(opts)
                
        return engine
        
    except Exception as e:
        # Clean up engine if configuration fails
        try:
            await engine.quit()
        except:
            pass
        raise e

async def create_fast_engine(engine_path: str = None) -> chess.engine.Protocol:
    """Create an engine optimized for fast analysis."""
    return await create_engine(
        engine_path=engine_path,
        threads=4,
        hash_mb=256,
        show_wdl=True,
        debug=False
    )

async def create_powerful_engine(engine_path: str = None) -> chess.engine.Protocol:
    """Create an engine optimized for deep analysis."""
    return await create_engine(
        engine_path=engine_path,
        threads=8,
        hash_mb=1024,
        show_wdl=True,
        debug=False
    )

async def create_debug_engine(engine_path: str = None) -> chess.engine.Protocol:
    """Create an engine with debug output enabled."""
    return await create_engine(
        engine_path=engine_path,
        threads=2,
        hash_mb=128,
        show_wdl=True,
        debug=True
    )

async def check_engine_options(engine_path: str = None):
    """Check what options are available in the engine."""
    engine = await create_engine(engine_path=engine_path, configure_options=False, debug=True)
    
    try:
        print(f"Engine: {engine.id}")
        print("Available options:")
        for name, option in engine.options.items():
            managed = name.lower() in ['multipv', 'uci_chess960', 'uci_variant', 'ponder']
            managed_str = " (auto-managed)" if managed else ""
            print(f"  {name}: {option.type} (default: {option.default}){managed_str}")
            if option.type == "spin":
                print(f"    Range: {option.min} - {option.max}")
            elif option.type == "combo":
                print(f"    Options: {option.var}")
    finally:
        await engine.quit()






def get_cached_analysis(fen: str, max_depth: int = DEFAULT_MAX_DEPTH, engine_path: str = None) -> List[Dict[str, Any]]:
    if engine_path is None:
        engine_path = detect_stockfish_binary()
    if engine_path is None:
        raise ValueError("engine_path is required")
    if max_depth is None:
        max_depth = DEFAULT_MAX_DEPTH
    
    engine_name = get_engine_name(engine_path)
    stash_key = (fen, max_depth, engine_name)
    o = []
    for depth in range(max_depth + 1):
        stash_key = (fen, depth, engine_name)
        info = STASH.get(stash_key, [])
        o.extend(info)
    return o

def set_cached_analysis(info_by_depth: Dict[int, List[Dict[str, Any]]], fen: str, engine_path: str = None):
    if engine_path is None:
        engine_path = detect_stockfish_binary()
    if engine_path is None:
        raise ValueError("engine_path is required")
    if info_by_depth is None:
        raise ValueError("info_by_depth is required")
    engine_name = get_engine_name(engine_path)
    for depth, info in info_by_depth.items():
        stash_key = (fen, depth, engine_name)
        STASH.set(stash_key, list(info))
        print(f"Cached analysis for depth {depth}: {len(info)} lines")
    
def get_engine_name(engine_path: str) -> str:
    return os.path.basename(engine_path).split('-')[0]
