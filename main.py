#!/usr/bin/env python3
"""Entry point for the Wire Diagram desktop application.

Launches the two-mode PySide6 GUI:
  * Mode 1 - Sales Order (.xlsx) + customer-supplied devices -> Power
             Distribution CSV
  * Mode 2 - Power Distribution CSV -> full-fidelity .drawio wiring diagram

Options:
  --project-folder PATH   project folder whose .projectdata store receives the
                          SO/CPR check results (defaults to asking the user)
"""
import argparse
import sys
import os

# Allow running both as a module and as a frozen / script executable.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.gui import main  # noqa: E402


def _parse_args(argv=None):
    """parse_known_args so a stray argument never stops the GUI from starting."""
    parser = argparse.ArgumentParser(prog="wirediagram", add_help=True,
                                     description="Wire Diagram Builder")
    parser.add_argument("--project-folder", default="", metavar="PATH",
                        help="project folder that holds the .projectdata store")
    args, _unknown = parser.parse_known_args(argv)
    return args


if __name__ == "__main__":
    main(project_folder=_parse_args().project_folder or None)
