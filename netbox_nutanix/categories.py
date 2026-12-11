"""Map Nutanix VM categories onto NetBox custom fields and tags.

Django-free so it can be unit tested; views.py does the ORM work. A VM's
categories arrive from the client as {key: [sorted values]}.
"""

import hashlib
import logging
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

SUPPORTED_CF_TYPES = {"text", "longtext", "select", "multiselect"}
TAG_MAX_LENGTH = 100  # NetBox Tag.name / Tag.slug max_length


@dataclass(frozen=True)
class CategoryField:
    """One Nutanix category key mapped to a VirtualMachine custom field."""

    key: str
    cf_name: str
    cf_type: str
    choices: Optional[frozenset] = None  # allowed values for select/multiselect


def cf_value(values: list, field: CategoryField):
    """Shape a key's values for its custom field type; None clears the field."""
    if field.choices is not None:
        skipped = [v for v in values if v not in field.choices]
        if skipped:
            logger.debug(f"Category {field.key} values {skipped} are not choices of custom field {field.cf_name}")
        values = [v for v in values if v in field.choices]
    if not values:
        return None
    if field.cf_type == "multiselect":
        return list(values)
    if field.cf_type == "select":
        if len(values) > 1:
            logger.debug(
                f"Category {field.key} has several values {values}; select field {field.cf_name} keeps the first"
            )
        return values[0]
    return ", ".join(values)


def desired_cf_values(categories: dict, fields: list) -> dict:
    """Custom field name -> value Nutanix says it should hold (None when the key is absent).

    categories=None means unknown (not fetched), so no field is touched.
    """
    if categories is None:
        return {}
    return {f.cf_name: cf_value(categories.get(f.key, []), f) for f in fields}


def tag_name(key: str, value: str) -> str:
    return f"{key}: {value}"


def desired_tag_names(categories: dict, tag_keys: list) -> set:
    if categories is None:
        return set()
    names = set()
    for key in tag_keys:
        for value in categories.get(key, []):
            name = tag_name(key, value)
            if len(name) > TAG_MAX_LENGTH:
                logger.debug(f"Category tag '{name[:40]}...' longer than {TAG_MAX_LENGTH} characters, skipped")
                continue
            names.add(name)
    return names


def fallback_slug(base: str, name: str) -> str:
    """Slug for a tag whose natural slug is taken by a differently named tag."""
    suffix = hashlib.sha1(name.encode()).hexdigest()[:8]
    return f"{base[: TAG_MAX_LENGTH - len(suffix) - 1]}-{suffix}"


def _is_category_tag(name: str, tag_keys: list) -> bool:
    return any(name.startswith(f"{key}: ") for key in tag_keys)


def stale_tag_names(current: set, categories: dict, tag_keys: list) -> set:
    """Current tags under a mapped key whose value Nutanix no longer reports."""
    if categories is None:
        return set()
    desired = desired_tag_names(categories, tag_keys)
    return {name for name in current if _is_category_tag(name, tag_keys) and name not in desired}


def _same(a, b) -> bool:
    if isinstance(a, list) and isinstance(b, list):
        return sorted(a) == sorted(b)
    return (a or None) == (b or None)


def categories_differ(categories: dict, fields: list, cf_data: dict, tag_keys: list, current_tag_names: set) -> bool:
    """True when mapped custom fields or category tags don't match Nutanix."""
    if categories is None:
        return False
    for cf_name, value in desired_cf_values(categories, fields).items():
        if not _same(value, cf_data.get(cf_name)):
            return True
    current = {name for name in current_tag_names if _is_category_tag(name, tag_keys)}
    return current != desired_tag_names(categories, tag_keys)
