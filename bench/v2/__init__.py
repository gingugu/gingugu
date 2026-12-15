"""Bench v2: a larger retrieval benchmark mined from real query logs.

v1 is a small hand-labelled golden set. v2 mines questions from the query log
and labels pooled candidates with an LLM judge, so the answer key scales
without hand labelling. The judge grades the benchmark, never the memory:
retrieval stays pure math.
"""
