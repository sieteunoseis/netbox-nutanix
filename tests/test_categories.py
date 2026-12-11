"""Tests for the Django-free category mapping helpers."""

from netbox_nutanix.categories import (
    SUPPORTED_CF_TYPES,
    CategoryField,
    categories_differ,
    cf_value,
    desired_cf_values,
    desired_tag_names,
    stale_tag_names,
    tag_name,
)

TEXT = CategoryField("COST_Type", "cost_type", "text")
MULTI = CategoryField("COST_Type", "cost_type", "multiselect")
SELECT = CategoryField("COST_Type", "cost_type", "select")


def test_cf_value_text_joins():
    assert cf_value(["A", "B"], TEXT) == "A, B"


def test_cf_value_multiselect_list():
    assert cf_value(["A", "B"], MULTI) == ["A", "B"]


def test_cf_value_select_first():
    assert cf_value(["A", "B"], SELECT) == "A"


def test_cf_value_empty_is_none():
    assert cf_value([], TEXT) is None
    assert cf_value([], MULTI) is None
    assert cf_value([], SELECT) is None


def test_cf_value_filters_to_choices():
    select = CategoryField("COST_Type", "cost_type", "select", frozenset({"B"}))
    multi = CategoryField("COST_Type", "cost_type", "multiselect", frozenset({"B"}))
    assert cf_value(["A", "B"], select) == "B"
    assert cf_value(["A", "B"], multi) == ["B"]
    assert cf_value(["A"], select) is None
    assert cf_value(["A"], multi) is None


def test_supported_cf_types():
    assert SUPPORTED_CF_TYPES == {"text", "longtext", "select", "multiselect"}
    assert "integer" not in SUPPORTED_CF_TYPES


def test_desired_cf_values_clears_absent():
    env = CategoryField("Environment", "environment", "text")
    assert desired_cf_values({"COST_Type": ["A"]}, [TEXT, env]) == {"cost_type": "A", "environment": None}


def test_key_in_both_cf_and_tags():
    categories = {"Environment": ["Prod"]}
    env = CategoryField("Environment", "environment", "text")
    assert desired_cf_values(categories, [env]) == {"environment": "Prod"}
    assert desired_tag_names(categories, ["Environment"]) == {"Environment: Prod"}


def test_tag_name():
    assert tag_name("Environment", "Prod") == "Environment: Prod"


def test_desired_tag_names():
    categories = {"Environment": ["Prod"], "COST_Type": ["A"]}
    assert desired_tag_names(categories, ["Environment"]) == {"Environment: Prod"}


def test_stale_tag_names():
    current = {"Environment: Dev", "Environment: Prod", "other"}
    assert stale_tag_names(current, {"Environment": ["Prod"]}, ["Environment"]) == {"Environment: Dev"}


def test_stale_tags_removed_when_key_absent():
    assert stale_tag_names({"Environment: Dev"}, {}, ["Environment"]) == {"Environment: Dev"}


def test_stale_tags_prefix_collision():
    assert stale_tag_names({"Environment: Prod"}, {}, ["Env"]) == set()


def test_categories_differ_true_false():
    categories = {"COST_Type": ["A", "B"], "Environment": ["Prod"]}
    tags = {"Environment: Prod", "unrelated"}
    assert not categories_differ(categories, [TEXT], {"cost_type": "A, B"}, ["Environment"], tags)
    assert categories_differ(categories, [TEXT], {"cost_type": "A"}, ["Environment"], tags)
    assert categories_differ(categories, [TEXT], {"cost_type": "A, B"}, ["Environment"], tags | {"Environment: Dev"})
    assert categories_differ(categories, [TEXT], {"cost_type": "A, B"}, ["Environment"], {"unrelated"})
    assert not categories_differ(categories, [MULTI], {"cost_type": ["B", "A"]}, [], set())


def test_categories_differ_empty_cf_matches_absent_key():
    env = CategoryField("Environment", "environment", "text")
    assert not categories_differ({}, [env], {}, [], set())
    assert not categories_differ({}, [env], {"environment": None}, [], set())
    assert categories_differ({}, [env], {"environment": "Prod"}, [], set())


def test_unknown_categories_change_nothing():
    env = CategoryField("Environment", "environment", "text")
    assert desired_cf_values(None, [env]) == {}
    assert desired_tag_names(None, ["Environment"]) == set()
    assert stale_tag_names({"Environment: Prod"}, None, ["Environment"]) == set()
    assert not categories_differ(None, [env], {"environment": "Prod"}, ["Environment"], {"Environment: Prod"})


def test_tag_name_too_long_skipped():
    assert desired_tag_names({"K": ["x" * 120]}, ["K"]) == set()
    assert desired_tag_names({"K": ["x" * 97]}, ["K"]) == {"K: " + "x" * 97}


def test_fallback_slug_unique_and_bounded():
    from netbox_nutanix.categories import fallback_slug

    a = fallback_slug("environment-prod", "Environment: Prod")
    b = fallback_slug("environment-prod", "Environment: prod")
    assert a != b
    assert a.startswith("environment-prod-")
    assert len(fallback_slug("x" * 100, "K: " + "x" * 97)) <= 100
