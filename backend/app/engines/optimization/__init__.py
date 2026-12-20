"""Optimization engine: multi-objective cost / reliability / manufacturability.

Status: NOT IMPLEMENTED (Phase 1). Will use the LCSC price/stock data path
(proven: public endpoint returns USD ladder price + stock without auth) plus
electrical-constraint checking. Must never substitute a part that violates a
hard constraint.
"""
