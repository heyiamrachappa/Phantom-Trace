#!/usr/bin/env python3
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dashboard.app import ForensicWorkstationApp

app = ForensicWorkstationApp()
app.run()
