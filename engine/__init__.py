"""Deal Engine — UI-agnostic financial engine.

Architectural rule #1: all financial logic lives in pure functions here. No
Streamlit imports, no print(), no database calls inside calculation functions.
"""
