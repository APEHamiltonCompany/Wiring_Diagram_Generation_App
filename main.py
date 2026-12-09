#!/usr/bin/env python3
"""Entry point for the Wire Diagram desktop application.

Launches the two-mode PySide6 GUI:
  * Mode 1 - Sales Order (.xlsx) + customer-supplied devices -> Power
             Distribution CSV
  * Mode 2 - Power Distribution CSV -> full-fidelity .drawio wiring diagram

Options:
  --project-folder PATH   project folder whose .projectdata store receives the
                          SO/CPR check results (defaults to asking the user)
  --cpr-url URL           SharePoint CPR link to check the order against
  --edit-diagram PATH     open a generated .drawio for editing at startup
"""
import argparse
import sys
import os

# Allow running both as a module and as a frozen / script executable.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _parse_args(argv=None):
    """parse_known_args so a stray argument never stops the GUI from starting."""
    parser = argparse.ArgumentParser(prog="wirediagram", add_help=True,
                                     description="Wire Diagram Builder")
    parser.add_argument("--project-folder", default="", metavar="PATH",
                        help="project folder that holds the .projectdata store")
    parser.add_argument("--cpr-url", default="", metavar="URL",
                        help="SharePoint CPR link to check the order against")
    parser.add_argument("--edit-diagram", default="", metavar="PATH",
                        help="open a generated .drawio for editing at startup")
    parser.add_argument("--sp-auth", default="", metavar="URL", help=argparse.SUPPRESS)
    args, _unknown = parser.parse_known_args(argv)
    return args


if __name__ == "__main__":
    args = _parse_args()
    if args.sp_auth:
        from app.sharepoint.auth import run_auth_window
        sys.exit(run_auth_window(args.sp_auth))
    from app.gui import main
    main(project_folder=args.project_folder or None, cpr_url=args.cpr_url or None,
         edit_diagram=args.edit_diagram or None)
