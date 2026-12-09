#!/bin/sh
cd 'C:/repos/Wiring_Diagram_Generation_App' || exit 1
python -m unittest tests.test_topdown -v
echo "EXIT=$?"
