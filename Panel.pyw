# Cift tiklayinca konsol penceresi olmadan kontrol panelini acar (derlemeden calistirmak icin).
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import run  # noqa: E402

run()
