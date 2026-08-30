"""Project paths. Data artifacts stay under data/; code stays under code/."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DATA_RAW_DIR = DATA_DIR / "raw"
DATA_CHUNKS_DIR = DATA_DIR / "chunks"
DATA_EMBEDDINGS_DIR = DATA_DIR / "embeddings"
DATA_VECTOR_DB_DIR = DATA_DIR / "vector_db"
