"""Tests for the Prism Central v4 client (no Django required)."""

import copy

import pytest

from netbox_nutanix.client import CATEGORIES_PATH, V3_VMS_LIST_PATH, PrismClient, connect_and_fetch, normalize_vm

CLUSTERS = {
    "data": [
        {"extId": "c-1", "name": "LAB-General-1", "config": {"clusterFunction": ["AOS"]}},
        {"extId": "c-pc", "name": "PC-LAB", "config": {"clusterFunction": ["PRISM_CENTRAL"]}},
    ],
    "metadata": {"totalAvailableResults": 2},
}

SUBNETS = {"data": [{"extId": "s-1", "name": "subnet-Prod-VLAN-100"}], "metadata": {"totalAvailableResults": 1}}

FULL_VM = {
    "extId": "vm-1",
    "name": "web01.example.com",
    "description": "Example web server",
    "powerState": "ON",
    "numSockets": 2,
    "numCoresPerSocket": 2,
    "numThreadsPerCore": 1,
    "memorySizeBytes": 8 * 1024**3,
    "cluster": {"extId": "c-1"},
    "host": {"extId": "h-1"},
    "guestTools": {"guestOsVersion": "linux:64:Ubuntu-22.04"},
    "disks": [
        {"backingInfo": {"diskSizeBytes": 100 * 1024**3}, "diskAddress": {"busType": "SCSI", "index": 0}},
        {"backingInfo": {"diskSizeBytes": 50 * 1024**3}, "diskAddress": {"busType": "SCSI", "index": 1}},
    ],
    "cdRoms": [{"diskAddress": {"busType": "IDE", "index": 0}}],
    "nics": [
        {
            "nicBackingInfo": {"macAddress": "50:6B:8D:00:00:01", "isConnected": True},
            "nicNetworkInfo": {
                "subnet": {"extId": "s-1"},
                "ipv4Info": {"learnedIpAddresses": [{"value": "192.0.2.10"}, {"value": "192.0.2.11"}]},
            },
        },
        {
            # newer v4 field names
            "backingInfo": {"macAddress": "50:6b:8d:00:00:02", "isConnected": False},
            "networkInfo": {"subnet": {"extId": "s-unknown"}},
        },
    ],
}

MINIMAL_VM = {"extId": "vm-2", "name": "bare", "powerState": "OFF"}


class FakeResponse:
    def __init__(self, status, payload):
        self.status_code = status
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests

            raise requests.HTTPError(f"{self.status_code} error", response=self)


class FakeSession:
    """Routes GETs by URL path fragment."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []
        self.verify = True
        self.auth = None
        self.headers = {}

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, dict(params or {})))
        for fragment, handler in self.routes.items():
            if fragment in url:
                return handler(params or {})
        raise AssertionError(f"unexpected url {url}")

    def post(self, url, json=None, timeout=None):
        self.calls.append((url, dict(json or {})))
        for fragment, handler in self.routes.items():
            if fragment in url:
                return handler(json or {})
        raise AssertionError(f"unexpected url {url}")


def static(status, payload):
    return lambda params: FakeResponse(status, payload)


def make_client(routes):
    client = PrismClient("pc-lab.example.com", "user", "pw")
    client.session = FakeSession(routes)
    return client


def base_routes(vms):
    return {
        "/vmm/v4.0/ahv/config/vms": static(200, {"data": vms, "metadata": {"totalAvailableResults": len(vms)}}),
        "/clustermgmt/v4.0/config/clusters": static(200, CLUSTERS),
        "/networking/v4.0/config/subnets": static(200, SUBNETS),
    }


def test_normalize_vm():
    vm = normalize_vm(FULL_VM, {"c-1": "LAB-General-1"}, {"s-1": "subnet-Prod-VLAN-100"}, "pc-lab")
    assert vm["name"] == "web01.example.com"
    assert vm["uuid"] == "vm-1"
    assert vm["power_state"] == "on"
    assert vm["vcpus"] == 4
    assert vm["memory_mb"] == 8192
    assert vm["disk_mb"] == 150 * 1024
    assert vm["disks"] == [{"name": "Hard disk 1", "size_mb": 102400}, {"name": "Hard disk 2", "size_mb": 51200}]
    assert vm["cluster"] == "LAB-General-1"
    assert vm["host"] is None
    assert vm["datacenter"] == "pc-lab"
    assert vm["guest_os"] == "linux:64:Ubuntu-22.04"
    assert vm["notes"] == "Example web server"
    assert vm["primary_ip"] == "192.0.2.10"
    assert vm["ip_addresses"] == ["192.0.2.10", "192.0.2.11"]
    assert vm["interfaces"][0] == {
        "name": "eth1",
        "mac": "50:6b:8d:00:00:01",
        "connected": True,
        "ip_addresses": ["192.0.2.10", "192.0.2.11"],
        "subnet": "subnet-Prod-VLAN-100",
    }
    assert vm["interfaces"][1]["mac"] == "50:6b:8d:00:00:02"
    assert vm["interfaces"][1]["connected"] is False
    assert vm["interfaces"][1]["subnet"] is None


def test_minimal_vm():
    vm = normalize_vm(MINIMAL_VM, {}, {}, "pc-lab")
    assert vm["power_state"] == "off"
    assert vm["vcpus"] is None
    assert vm["memory_mb"] is None
    assert vm["disk_mb"] is None
    assert vm["disks"] == []
    assert vm["interfaces"] == []
    assert vm["ip_addresses"] == []
    assert vm["primary_ip"] is None
    assert vm["guest_os"] is None
    assert vm["notes"] == ""
    assert vm["cluster"] is None


def test_names_match_vsphere_convention():
    vm = normalize_vm(FULL_VM, {}, {}, "pc-lab")
    assert [i["name"] for i in vm["interfaces"]] == ["eth1", "eth2"]
    assert [d["name"] for d in vm["disks"]] == ["Hard disk 1", "Hard disk 2"]


def test_pagination_fetches_all_pages():
    vms = []
    for i in range(250):
        v = copy.deepcopy(MINIMAL_VM)
        v["extId"], v["name"] = f"vm-{i}", f"vm{i:03d}"
        vms.append(v)

    def paged(params):
        page, limit = int(params["$page"]), int(params["$limit"])
        start, end = page * limit, (page + 1) * limit
        return FakeResponse(200, {"data": vms[start:end], "metadata": {"totalAvailableResults": 250}})

    routes = base_routes([])
    routes["/vmm/v4.0/ahv/config/vms"] = paged
    client = make_client(routes)
    result = client.fetch_all_vms()
    assert len(result) == 250
    assert len({v["name"] for v in result}) == 250
    vm_calls = [p for u, p in client.session.calls if "/vms" in u]
    assert [c["$page"] for c in vm_calls] == [0, 1, 2]
    assert all(c["$limit"] == 100 for c in vm_calls)


def test_cluster_list_excludes_prism_central():
    client = make_client(base_routes([]))
    assert client.fetch_clusters() == {"c-1": "LAB-General-1"}


def test_fetch_all_vms_resolves_names():
    client = make_client(base_routes([FULL_VM]))
    (vm,) = client.fetch_all_vms()
    assert vm["cluster"] == "LAB-General-1"
    assert vm["interfaces"][0]["subnet"] == "subnet-Prod-VLAN-100"
    assert vm["datacenter"] == "pc-lab"


def test_lookup_403_degrades():
    routes = base_routes([FULL_VM])
    routes["/clustermgmt/v4.0/config/clusters"] = static(403, {"data": {"error": [{"message": "Access Denied"}]}})
    routes["/networking/v4.0/config/subnets"] = static(403, {"data": {"error": [{"message": "Access Denied"}]}})
    client = make_client(routes)
    (vm,) = client.fetch_all_vms()
    assert vm["cluster"] is None
    assert vm["interfaces"][0]["subnet"] is None
    assert vm["name"] == "web01.example.com"


@pytest.mark.parametrize(
    "status,expected",
    [
        (401, "Authentication failed: Invalid username or password"),
        (403, "Access denied: account lacks permission to list VMs"),
    ],
)
def test_auth_failure_message(monkeypatch, status, expected):
    routes = base_routes([])
    routes["/vmm/v4.0/ahv/config/vms"] = static(status, {"data": {"error": [{"message": "nope"}]}})
    monkeypatch.setattr("netbox_nutanix.client.requests.Session", lambda: FakeSession(routes))
    vms, error = connect_and_fetch("pc-lab.example.com", "user", "bad")
    assert vms is None
    assert error == expected


def test_bad_credentials_fail_on_first_lookup(monkeypatch):
    routes = {
        "/clustermgmt/v4.0/config/clusters": static(401, {}),
        "/networking/v4.0/config/subnets": static(401, {}),
        "/vmm/v4.0/ahv/config/vms": static(401, {}),
    }
    session = FakeSession(routes)
    monkeypatch.setattr("netbox_nutanix.client.requests.Session", lambda: session)
    vms, error = connect_and_fetch("pc-lab.example.com", "user", "bad")
    assert error == "Authentication failed: Invalid username or password"
    assert len(session.calls) == 1


def test_connection_error_message(monkeypatch):
    import requests

    class Boom(FakeSession):
        def get(self, url, params=None, timeout=None):
            raise requests.ConnectionError("no route to host")

    monkeypatch.setattr("netbox_nutanix.client.requests.Session", lambda: Boom({}))
    vms, error = connect_and_fetch("pc-lab.example.com", "user", "pw")
    assert vms is None
    assert error.startswith("Connection failed:")
    assert "no route to host" in error


CATEGORY_LOOKUP = {
    "k1": ("Environment", "Prod"),
    "k2": ("COST_Type", "B"),
    "k3": ("COST_Type", "A"),
}

CATEGORIES = {
    "data": [
        {"extId": "k1", "key": "Environment", "value": "Prod"},
        {"extId": "k2", "key": "COST_Type", "value": "B"},
    ],
    "metadata": {"totalAvailableResults": 2},
}


def test_normalize_vm_categories():
    raw = dict(MINIMAL_VM, categories=[{"extId": "k1"}, {"extId": "k2"}, {"extId": "k3"}])
    vm = normalize_vm(raw, {}, {}, "pc-lab", CATEGORY_LOOKUP)
    assert vm["categories"] == {"Environment": ["Prod"], "COST_Type": ["A", "B"]}


def test_unknown_category_ref_ignored():
    raw = dict(MINIMAL_VM, categories=[{"extId": "gone"}])
    assert normalize_vm(raw, {}, {}, "pc-lab", {})["categories"] == {}


def test_normalize_vm_no_categories_key():
    assert normalize_vm(FULL_VM, {}, {}, "pc-lab", {})["categories"] == {}
    assert normalize_vm(FULL_VM, {}, {}, "pc-lab")["categories"] is None


def test_fetch_all_vms_skips_categories_by_default():
    routes = base_routes([FULL_VM])
    routes[CATEGORIES_PATH] = static(200, CATEGORIES)
    client = make_client(routes)
    client.fetch_all_vms()
    assert not any(CATEGORIES_PATH in u for u, _ in client.session.calls)


def test_fetch_all_vms_with_categories():
    raw = dict(FULL_VM, categories=[{"extId": "k1"}, {"extId": "k2"}])
    routes = base_routes([raw])
    routes[CATEGORIES_PATH] = static(200, CATEGORIES)
    client = make_client(routes)
    (vm,) = client.fetch_all_vms(include_categories=True)
    assert vm["categories"] == {"Environment": ["Prod"], "COST_Type": ["B"]}


def test_categories_lookup_forbidden():
    raw = dict(FULL_VM, categories=[{"extId": "k1"}])
    routes = base_routes([raw])
    routes[CATEGORIES_PATH] = static(403, {"data": {"error": [{"message": "Access Denied"}]}})
    routes[V3_VMS_LIST_PATH] = static(403, {"message_list": [{"reason": "ACCESS_DENIED"}]})
    client = make_client(routes)
    (vm,) = client.fetch_all_vms(include_categories=True)
    assert vm["categories"] is None
    assert vm["name"] == "web01.example.com"


def test_categories_none_when_not_fetched():
    client = make_client(base_routes([FULL_VM]))
    (vm,) = client.fetch_all_vms()
    assert vm["categories"] is None


def test_categories_none_when_lookup_forbidden():
    raw = dict(FULL_VM, categories=[{"extId": "k1"}])
    routes = base_routes([raw])
    routes[CATEGORIES_PATH] = static(403, {"data": {"error": [{"message": "Access Denied"}]}})
    routes[V3_VMS_LIST_PATH] = static(403, {"message_list": [{"reason": "ACCESS_DENIED"}]})
    (vm,) = make_client(routes).fetch_all_vms(include_categories=True)
    assert vm["categories"] is None


FORBIDDEN = {"data": {"error": [{"message": "Access Denied"}]}}


def v3_page(entities, total=None):
    return {"entities": entities, "metadata": {"total_matches": len(entities) if total is None else total}}


def v3_vm(uuid, mapping):
    return {"metadata": {"uuid": uuid, "categories_mapping": mapping}}


def v3_routes(vms, v3_handler):
    routes = base_routes(vms)
    routes[CATEGORIES_PATH] = static(403, FORBIDDEN)
    routes[V3_VMS_LIST_PATH] = v3_handler
    return routes


def test_v3_fallback_when_v4_categories_forbidden():
    raw = dict(FULL_VM, categories=[{"extId": "k1"}])
    v3 = v3_page([v3_vm("vm-1", {"TeamAccessAssignment": ["TUCE"], "PPDMBackupSchedule": ["DCW_Daily_0200"]})])
    client = make_client(v3_routes([raw], static(200, v3)))
    (vm,) = client.fetch_all_vms(include_categories=True)
    assert vm["categories"] == {"TeamAccessAssignment": ["TUCE"], "PPDMBackupSchedule": ["DCW_Daily_0200"]}


def test_v3_fallback_sorts_values_and_reads_plain_categories():
    raw = dict(FULL_VM)
    entity = {"metadata": {"uuid": "vm-1", "categories": {"Env": "Prod"}}}
    client = make_client(v3_routes([raw], static(200, v3_page([entity]))))
    (vm,) = client.fetch_all_vms(include_categories=True)
    assert vm["categories"] == {"Env": ["Prod"]}
    entity = v3_vm("vm-1", {"COST": ["B", "A"]})
    client = make_client(v3_routes([raw], static(200, v3_page([entity]))))
    (vm,) = client.fetch_all_vms(include_categories=True)
    assert vm["categories"] == {"COST": ["A", "B"]}


def test_v3_fallback_vm_with_no_categories_is_empty():
    client = make_client(v3_routes([FULL_VM], static(200, v3_page([v3_vm("vm-1", {})]))))
    (vm,) = client.fetch_all_vms(include_categories=True)
    assert vm["categories"] == {}


def test_v3_fallback_vm_missing_from_v3_is_unknown():
    client = make_client(v3_routes([FULL_VM], static(200, v3_page([v3_vm("other", {"Env": ["Prod"]})]))))
    (vm,) = client.fetch_all_vms(include_categories=True)
    assert vm["categories"] is None


def test_v3_fallback_forbidden_leaves_categories_unknown():
    client = make_client(v3_routes([FULL_VM], static(403, {"message_list": [{"reason": "ACCESS_DENIED"}]})))
    (vm,) = client.fetch_all_vms(include_categories=True)
    assert vm["categories"] is None
    assert vm["name"] == "web01.example.com"


def test_v3_fallback_401_fails_the_sync(monkeypatch):
    routes = v3_routes([FULL_VM], static(401, {}))
    monkeypatch.setattr("netbox_nutanix.client.requests.Session", lambda: FakeSession(routes))
    vms, error = connect_and_fetch("pc-lab.example.com", "user", "pw", include_categories=True)
    assert vms is None
    assert error == "Authentication failed: Invalid username or password"


def test_v3_fallback_paginates():
    pages = {
        0: v3_page([v3_vm("vm-0", {"Env": ["A"]})], total=2),
        1: v3_page([v3_vm("vm-1", {"Env": ["B"]})], total=2),
    }
    bodies = []

    def handler(body):
        bodies.append(body)
        return FakeResponse(200, pages[body["offset"]])

    client = make_client(v3_routes([FULL_VM], handler))
    (vm,) = client.fetch_all_vms(include_categories=True)
    assert vm["categories"] == {"Env": ["B"]}
    assert [b["offset"] for b in bodies] == [0, 1]
    assert all(b["kind"] == "vm" for b in bodies)


def test_v3_not_called_when_v4_categories_work():
    routes = base_routes([dict(FULL_VM, categories=[{"extId": "k1"}])])
    routes[CATEGORIES_PATH] = static(200, CATEGORIES)
    client = make_client(routes)
    client.fetch_all_vms(include_categories=True)
    assert not any(V3_VMS_LIST_PATH in u for u, _ in client.session.calls)
