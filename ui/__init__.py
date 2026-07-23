"""Streamlit UI layer — a thin shell over the engine and db modules.

Architectural rule #1: NO financial logic lives here. Pages only gather inputs,
call engine/db functions, and render results.
"""
