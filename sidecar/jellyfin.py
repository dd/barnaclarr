"""Tell Jellyfin which videos got new tracks, so no manual library scan is needed."""

import json
import logging
from pathlib import Path
from urllib.request import Request, build_opener

from .config import Config
from .sonarr import NoRedirect

LOG = logging.getLogger(__name__)


class Jellyfin:
    def __init__(self, config: Config):
        self.config = config

    def _path(self, path: Path) -> str:
        """The path as Jellyfin sees it, when its container mounts the media elsewhere."""
        for ours, theirs in self.config.jellyfin_paths.items():
            if path.is_relative_to(ours):
                return str(Path(theirs) / path.relative_to(ours))
        return str(path)

    def updated(self, videos: list[Path]):
        """Never fails a job: the tracks are in place, a later scan finds them too."""
        try:
            body = {"Updates": [{"Path": self._path(v), "UpdateType": "Modified"} for v in videos]}
            request = Request(
                f"{self.config.jellyfin_url.rstrip('/')}/Library/Media/Updated",
                data=json.dumps(body).encode(),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f'MediaBrowser Token="{self.config.jellyfin_key()}"',
                },
            )
            with build_opener(NoRedirect).open(request, timeout=10):
                LOG.info("jellyfin: asked to refresh %s", _count(videos))
        except (OSError, ValueError) as exc:
            # Only the kind of error and HTTP status: the URL may carry credentials.
            status = getattr(exc, "code", "")
            LOG.warning("jellyfin: refresh failed: %s %s", type(exc).__name__, status)


def _count(videos: list[Path]) -> str:
    return videos[0].name if len(videos) == 1 else f"{len(videos)} videos"
