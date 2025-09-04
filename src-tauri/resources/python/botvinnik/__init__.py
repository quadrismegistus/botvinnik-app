"""Botvinnik Python package for engine analysis utilities."""
from __future__ import annotations
import os
from typing import Optional, Any, Dict, List, Tuple, Iterable, Awaitable, TypeVar, Callable

import chess
import chess.engine
import asyncio
from typing import AsyncIterable
from hashstash import HashStash
from collections import defaultdict
import platform
import argparse
import json
import logging
import os
import socket


DEFAULT_MAX_DEPTH = 20
DEFAULT_MULTIPV = 256  # Always use 256 lines for comprehensive analysis
ENGINES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "engines"))
ENGINES = [x for x in os.listdir(ENGINES_DIR) if x and not x[0] == '.']
STASH = HashStash('botvinnik')
T = TypeVar('T')


from .utils import *
from .botvinnik import *