"""Compatibility entry point for the site login skills."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))

from site_login import main as main
from site_login import open_2dfan as open_2dfan
from site_login import open_pikpak as open_pikpak
from site_login import open_verified as open_verified
from site_login import SessionError as SessionError


if __name__ == "__main__":
    main()
