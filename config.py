import os

from dotenv import load_dotenv

load_dotenv()

EMBEDDING_DIMENSIONS = 1024
EMBEDDING_MODEL = "text-embedding-3-small"
INDEX_NAME = 'agora'
DEFAULT_NAMESPACE = "epub-v1-572219dd82b612da"
ACTIVE_NAMESPACE = os.getenv("AGORA_NAMESPACE") or DEFAULT_NAMESPACE  # empty = unset, never the legacy "" namespace
# Only released, reviewed editions should be made the default. Drafts use CLI selection.
DEFAULT_EDITION = None
ACTIVE_EDITION = os.getenv("AGORA_EDITION", DEFAULT_EDITION)
