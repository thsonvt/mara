"""Choose one store for the lifetime of this process. Never fail over writes."""
import os
from types import ModuleType

from . import config, mongo

db: ModuleType
if config.STORAGE == "aurora":
    if not all(os.environ.get(key, "").strip() for key in ("AURORA_CLUSTER_ARN", "AURORA_SECRET_ARN")):
        raise RuntimeError("Aurora requires AURORA_CLUSTER_ARN and AURORA_SECRET_ARN")
    from . import aurora

    db = aurora
elif config.STORAGE == "mongodb":
    db = mongo
else:
    raise RuntimeError("MARA_STORAGE must be mongodb or aurora")
