# -*- coding: utf-8 -*-
"""The cache key decides whether two runs are comparable at all.

If the key omits any part of the request, changing that part silently returns
the old answers: zero tokens spent, and a report that says "no change". That is
worse than having no cache, because it manufactures agreement.
"""
from tcm_eval.providers import Provider
from tcm_eval.runner import _cache_path


def prov(**kw):
    base = dict(name="p", kind="openai", base_url="https://a.example/v1",
                model="m", api_key="k", temperature=0.0, max_tokens=1024)
    base.update(kw)
    return Provider(**base)


def key(p, prompt="q", system=None):
    return _cache_path(p, p.request_body(prompt, system)).name


def test_same_request_same_key():
    assert key(prov()) == key(prov())


def test_extra_body_fields_change_the_key():
    """The concrete bug this test exists for: providers.yaml carries
    `extra: {thinking: {type: disabled}}` for GLM. With the v0.1 key, turning
    reasoning back on hit the cache on every item and reported no change."""
    off = prov(extra={"thinking": {"type": "disabled"}})
    on = prov(extra={"thinking": {"type": "enabled"}})
    assert key(off) != key(on)
    assert key(prov()) != key(off)


def test_system_prompt_changes_the_key():
    assert key(prov(), system=None) != key(prov(), system="你是中医专家")


def test_base_url_changes_the_key():
    """Same model name behind a different endpoint is a different model."""
    assert key(prov()) != key(prov(base_url="https://b.example/v1"))


def test_sampling_parameters_change_the_key():
    assert key(prov()) != key(prov(temperature=0.7))
    assert key(prov()) != key(prov(max_tokens=2048))


def test_model_and_prompt_change_the_key():
    assert key(prov()) != key(prov(model="m2"))
    assert key(prov(), prompt="q1") != key(prov(), prompt="q2")


def test_key_is_order_independent_for_equivalent_bodies():
    """Serialisation order must not create spurious misses, or the cache decays
    to useless the first time a dict is built differently."""
    a = prov(extra={"a": 1, "b": 2})
    b = prov(extra={"b": 2, "a": 1})
    assert key(a) == key(b)


def test_keys_live_under_the_provider_directory():
    p = prov(name="glm")
    assert _cache_path(p, p.request_body("q")).parent.name == "glm"
