#!/usr/bin/env python3
"""Launch the CSV schedule grid application."""

import os
import sys
import runpy

if __name__ == '__main__':
	sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
	runpy.run_module('course_scheduling.cs_cli', run_name='__main__')
