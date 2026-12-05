"""Run the checker: python3 -B -m chars_table_check."""
import sys

from .cli import main

sys.exit(main(sys.argv[1:], sys.stdout, sys.stderr))
