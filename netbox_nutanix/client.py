"""Nutanix Prism Central v4 REST API client.

Returns VMs normalized to the same dict shape the netbox-vcenter-server views use,
so the import/compare logic is shared in spirit with that plugin.
"""

import logging
from typing import Optional

import requests
import urllib3

logger = logging.getLogger(__name__)

PAGE_LIMIT = 100
VMS_PATH = "/api/vmm/v4.0/ahv/config/vms"
CLUSTERS_PATH = "/api/clustermgmt/v4.0/config/clusters"
SUBNETS_PATH = "/api/networking/v4.0/config/subnets"
CATEGORIES_PATH = "/api/prism/v4.0/config/categories"
# v3 fallback: VM records carry category names, readable by accounts denied the v4 category list
V3_VMS_LIST_PATH = "/api/nutanix/v3/vms/list"
V3_PAGE_LENGTH = 250

MIB = 1024 * 1024


class PrismAPIError(Exception):
    """Raised when Prism Central returns an error status for a required call."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _ref_id(ref) -> Optional[str]:
    return ref.get("extId") if isinstance(ref, dict) else None


def _bytes_to_mb(value) -> Optional[int]:
    return round(value / MIB) if value else None


def resolve_categories(refs, categories: dict) -> dict:
    """Turn a VM's category refs into {key: [sorted values]}; unknown refs are ignored."""
    resolved = {}
    for ref in refs or []:
        pair = categories.get(_ref_id(ref))
        if pair:
            key, value = pair
            resolved.setdefault(key, set()).add(value)
    return {key: sorted(values) for key, values in resolved.items()}


def normalize_vm(vm: dict, clusters: dict, subnets: dict, datacenter: str, categories: dict = None) -> dict:
    """Convert a v4 VM object to the plugin's normalized VM dict.

    Interfaces are named eth1..N and disks "Hard disk 1..N" (API order) to match the
    vSphere naming already on VMs migrated from VMware, so updates don't duplicate them.
    """
    sockets = vm.get("numSockets")
    vcpus = None
    if sockets:
        vcpus = sockets * (vm.get("numCoresPerSocket") or 1) * (vm.get("numThreadsPerCore") or 1)

    disks = []
    for index, disk in enumerate(vm.get("disks") or [], start=1):
        size_mb = _bytes_to_mb((disk.get("backingInfo") or {}).get("diskSizeBytes"))
        if size_mb is not None:
            disks.append({"name": f"Hard disk {index}", "size_mb": size_mb})

    interfaces = []
    ip_addresses = []
    for index, nic in enumerate(vm.get("nics") or [], start=1):
        backing = nic.get("nicBackingInfo") or nic.get("backingInfo") or {}
        network = nic.get("nicNetworkInfo") or nic.get("networkInfo") or {}
        learned = (network.get("ipv4Info") or {}).get("learnedIpAddresses") or []
        configured = ((network.get("ipv4Config") or {}).get("ipAddress") or {}).get("value")
        nic_ips = [ip["value"] for ip in learned if ip.get("value")]
        if configured and configured not in nic_ips:
            nic_ips.insert(0, configured)
        mac = backing.get("macAddress")
        interfaces.append(
            {
                "name": f"eth{index}",
                "mac": mac.lower() if mac else None,
                "connected": bool(backing.get("isConnected")),
                "ip_addresses": nic_ips,
                "subnet": subnets.get(_ref_id(network.get("subnet"))),
            }
        )
        for ip in nic_ips:
            if ip not in ip_addresses:
                ip_addresses.append(ip)

    return {
        "name": vm.get("name"),
        "uuid": vm.get("extId"),
        "power_state": "on" if vm.get("powerState") == "ON" else "off",
        "vcpus": vcpus,
        "memory_mb": _bytes_to_mb(vm.get("memorySizeBytes")),
        "disk_mb": sum(d["size_mb"] for d in disks) if disks else None,
        "disks": disks,
        "cluster": clusters.get(_ref_id(vm.get("cluster"))),
        "host": None,  # host names need clustermgmt hosts permission; not resolved in v1
        "datacenter": datacenter,
        "guest_os": (vm.get("guestTools") or {}).get("guestOsVersion"),
        "notes": (vm.get("description") or "").strip(),
        "ip_addresses": ip_addresses,
        "primary_ip": ip_addresses[0] if ip_addresses else None,
        "interfaces": interfaces,
        # None = categories unknown (not fetched / not readable), so nothing gets cleared
        "categories": None if categories is None else resolve_categories(vm.get("categories"), categories),
    }


class PrismClient:
    """Read-only client for Prism Central v4 APIs (HTTP Basic auth)."""

    def __init__(
        self,
        server: str,
        username: str,
        password: str,
        verify_ssl: bool = False,
        port: int = 9440,
        timeout: int = 60,
    ):
        self.server = server
        self.base_url = f"https://{server}:{port}"
        self.timeout = timeout
        self.session = requests.Session()
        self.session.auth = (username, password)
        self.session.verify = verify_ssl
        self.session.headers["Accept"] = "application/json"
        if not verify_ssl:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    def _get(self, path: str, params: dict = None) -> dict:
        response = self.session.get(f"{self.base_url}{path}", params=params, timeout=self.timeout)
        if response.status_code >= 400:
            raise PrismAPIError(response.status_code, f"{path} returned HTTP {response.status_code}")
        return response.json()

    def _post(self, path: str, body: dict) -> dict:
        response = self.session.post(f"{self.base_url}{path}", json=body, timeout=self.timeout)
        if response.status_code >= 400:
            raise PrismAPIError(response.status_code, f"{path} returned HTTP {response.status_code}")
        return response.json()

    def _list(self, path: str) -> list:
        """Fetch every page of a v4 list endpoint."""
        items = []
        page = 0
        while True:
            payload = self._get(path, {"$limit": PAGE_LIMIT, "$page": page})
            data = payload.get("data") or []
            if not isinstance(data, list):
                break
            items.extend(data)
            total = (payload.get("metadata") or {}).get("totalAvailableResults")
            if not data or len(data) < PAGE_LIMIT or (total is not None and len(items) >= total):
                break
            page += 1
        return items

    def _lookup(self, path: str) -> list:
        """List an optional lookup endpoint; permission errors degrade to an empty list.

        A 401 means the credentials are bad, so it is re-raised to fail the sync early.
        """
        try:
            return self._list(path)
        except PrismAPIError as e:
            if e.status == 401:
                raise
            logger.warning(f"Prism lookup {path} on {self.server} unavailable: {e}")
            return []

    def fetch_clusters(self) -> dict:
        """Map cluster extId -> name, excluding the Prism Central's own cluster entry."""
        clusters = {}
        for cluster in self._lookup(CLUSTERS_PATH):
            functions = (cluster.get("config") or {}).get("clusterFunction") or []
            if "PRISM_CENTRAL" in functions:
                continue
            clusters[cluster.get("extId")] = cluster.get("name")
        return clusters

    def fetch_subnets(self) -> dict:
        return {s.get("extId"): s.get("name") for s in self._lookup(SUBNETS_PATH)}

    def fetch_categories(self) -> Optional[dict]:
        """Map category extId -> (key, value); None when categories can't be read.

        Unlike other lookups, a failure must not look like "no categories", or every
        mapped custom field and tag would be cleared on the next update.
        """
        try:
            items = self._list(CATEGORIES_PATH)
        except PrismAPIError as e:
            if e.status == 401:
                raise
            logger.warning(f"Prism categories on {self.server} unavailable, skipping category sync: {e}")
            return None
        return {c.get("extId"): (c.get("key"), c.get("value")) for c in items}

    def fetch_v3_vm_categories(self) -> Optional[dict]:
        """Map VM uuid -> {key: [sorted values]} from the v3 VM list; None when unreadable.

        Used when the v4 category list is forbidden. v3 VM uuids equal v4 extIds.
        """
        result = {}
        offset = 0
        try:
            while True:
                body = {"kind": "vm", "length": V3_PAGE_LENGTH, "offset": offset}
                payload = self._post(V3_VMS_LIST_PATH, body)
                entities = payload.get("entities")
                if not isinstance(entities, list):
                    logger.warning(f"Prism v3 VM list on {self.server} returned no entities, skipping categories")
                    return None
                for entity in entities:
                    metadata = entity.get("metadata") or {}
                    mapping = metadata.get("categories_mapping")
                    if mapping is None:
                        mapping = {k: [v] for k, v in (metadata.get("categories") or {}).items()}
                    result[metadata.get("uuid")] = {k: sorted(set(v or [])) for k, v in mapping.items()}
                offset += len(entities)
                total = (payload.get("metadata") or {}).get("total_matches")
                if total is not None:
                    done = offset >= total
                else:
                    done = len(entities) < V3_PAGE_LENGTH
                if not entities or done:
                    break
        except PrismAPIError as e:
            if e.status == 401:
                raise
            logger.warning(f"Prism v3 VM categories on {self.server} unavailable, skipping category sync: {e}")
            return None
        return result

    def fetch_all_vms(self, include_categories: bool = False) -> list:
        logger.info(f"Fetching VMs from Prism Central {self.server}")
        clusters = self.fetch_clusters()
        subnets = self.fetch_subnets()
        categories = self.fetch_categories() if include_categories else None
        v3_categories = None
        if include_categories and categories is None:
            v3_categories = self.fetch_v3_vm_categories()
            if v3_categories is not None:
                logger.info(f"Using v3 VM categories on {self.server} ({len(v3_categories)} VMs)")
        datacenter = self.server.split(".")[0]
        vms = []
        for raw in self._list(VMS_PATH):
            try:
                vm = normalize_vm(raw, clusters, subnets, datacenter, categories)
                if v3_categories is not None:
                    # A VM absent from the v3 list stays unknown (None), never "no categories"
                    vm["categories"] = v3_categories.get(raw.get("extId"))
                vms.append(vm)
            except Exception as e:  # one bad VM shouldn't sink the sync
                logger.warning(f"Error processing VM {raw.get('name', 'unknown')}: {e}")
        logger.info(f"Fetched {len(vms)} VMs from {self.server}")
        return vms


def connect_and_fetch(
    server: str,
    username: str,
    password: str,
    verify_ssl: bool = False,
    port: int = 9440,
    timeout: int = 60,
    include_categories: bool = False,
) -> tuple[Optional[list], Optional[str]]:
    """Fetch all VMs from a Prism Central. Returns (vms, None) or (None, error message)."""
    client = PrismClient(server, username, password, verify_ssl=verify_ssl, port=port, timeout=timeout)
    try:
        return client.fetch_all_vms(include_categories=include_categories), None
    except PrismAPIError as e:
        logger.error(f"Prism Central {server} error: {e}")
        if e.status == 401:
            return None, "Authentication failed: Invalid username or password"
        if e.status == 403:
            return None, "Access denied: account lacks permission to list VMs"
        return None, f"Prism Central error: {e}"
    except requests.RequestException as e:
        logger.error(f"Prism Central {server} connection failed: {e}")
        return None, f"Connection failed: {e}"
