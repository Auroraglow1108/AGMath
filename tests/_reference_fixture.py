import json


def add_reference_fixture(folder):
    references = [
        {"book_id": "matrix-notes", "title": "Synthetic Matrix Notes",
         "text": "An invertible square matrix has a nonzero determinant."},
        {"book_id": "analysis-notes", "title": "Synthetic Analysis Notes",
         "text": "For a continuous function, the limit agrees with its value. A differentiable function has a derivative."},
        {"book_id": "hash-notes", "title": "Synthetic Hash Notes",
         "text": "A hash table maps a key to a bucket by using a hash function."},
    ]
    for row in references:
        row.update(author="AGMath test fixture", source="https://example.org/agmath-fixture",
                   locator="Example 1", license="Synthetic test material")
    (folder / "knowledge.json").write_text(json.dumps(references), encoding="utf-8")
    (folder / "public-books.json").write_text(json.dumps({
        "book_count": len(references),
        "chunk_count": len(references),
        "books": [
            {"id": row["book_id"], "title": row["title"], "author": row["author"],
             "source": row["source"], "license": row["license"], "chunks": 1}
            for row in references
        ],
    }), encoding="utf-8")
