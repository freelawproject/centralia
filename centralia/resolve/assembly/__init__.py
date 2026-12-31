"""The steps of `resolve.assemble`, one module per step.

`assemble` calls these in order. A step takes everything it reads as
arguments and imports nothing from `assemble`, so it can be read and tested
on its own.
"""
