from pathlib import Path
import sys


sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from netapp_trend.cli import main


if __name__ == "__main__":
    main()
