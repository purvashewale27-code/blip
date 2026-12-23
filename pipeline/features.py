"""The DNS features of stage 2, for ONE query in plain Python.

The website uses this to score a query typed by a visitor. tests/test_pipeline.py
checks that it gives exactly the same values as the Spark version.
"""


def describe_query(name, query_type="A", queries_60s=1, unique_names_60s=1):
    return {
        "name_length": len(name),
        "name_parts": len(name.split(".")),
        "distinct_chars": len(set(name)),
        "digit_ratio": sum(c in "0123456789" for c in name) / len(name),
        "is_reverse_lookup": int(query_type == "PTR"),
        "queries_60s": queries_60s,
        "unique_names_60s": unique_names_60s,
    }
