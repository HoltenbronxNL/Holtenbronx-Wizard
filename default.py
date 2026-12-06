# -*- coding: utf-8 -*-
"""NOVA Wizard — entry point."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resources', 'lib'))

import wizard  # noqa: E402

wizard.run()
