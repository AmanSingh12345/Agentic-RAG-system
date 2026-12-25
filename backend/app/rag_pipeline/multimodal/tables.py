"""§18: "Tables | Docling table extraction to Markdown | Whole table, with
caption and headers." A table is kept as one chunk (never split), since
splitting rows across chunks would break the ability to answer questions
that need the whole table."""


def table_to_markdown(table, doc) -> str:
    return table.export_to_markdown(doc)
