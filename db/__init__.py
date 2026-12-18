"""The single module that talks to Postgres (ADR-0001, design rule 3).

Everything that reads or writes the index goes through here, so splitting
disease areas across databases later changes this package only.
"""
