"""Allow ``python -m tronity_driver``."""

import sys

from .cli import main

sys.exit(main())
