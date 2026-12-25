from qdrant_client import models


def build_filter(
    source_ids: list[str],
    allowed_roles: list[str],
    language: str | None = None,
    path_prefix: str | None = None,
) -> models.Filter:
    """Access control is enforced here, inside the query - never after it
    (§7: "Access filters are applied inside the query, never after it")."""
    must: list[models.Condition] = [
        models.FieldCondition(key="source_id", match=models.MatchAny(any=source_ids)),
        models.FieldCondition(key="allowed_roles", match=models.MatchAny(any=allowed_roles)),
    ]
    if language:
        must.append(models.FieldCondition(key="language", match=models.MatchValue(value=language)))
    if path_prefix:
        must.append(models.FieldCondition(key="path", match=models.MatchText(text=path_prefix)))
    return models.Filter(must=must)
