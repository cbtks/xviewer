"""Windows でダブルクリック起動するためのランチャー (pythonw で実行されコンソールが出ない)。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from xviewer.app import main  # noqa: E402

sys.exit(main())
