"""Base pipeline interface and shared utilities."""
import logging
from typing import Callable, Awaitable

logger = logging.getLogger(__name__)

# Type alias for the progress callback used by all pipelines.
# emit(step, label, status, progress, detail)
ProgressEmitter = Callable[[int, str, str, float, str], None]

# Type aliases for file I/O callbacks (abstracts local vs S3)
FileReader = Callable[[str, str], bytes]     # (session_id, key) -> bytes
FileWriter = Callable[[str, str, bytes], None]  # (session_id, key, data) -> None
