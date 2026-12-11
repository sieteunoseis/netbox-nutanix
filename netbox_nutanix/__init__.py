"""
NetBox Nutanix Plugin

Provides a dashboard for viewing and importing VMs from Nutanix Prism Central.
Supports multiple Prism Centrals with per-server caching and VM import to NetBox.
"""

from netbox.plugins import PluginConfig

__version__ = "0.2.1"


class NutanixConfig(PluginConfig):
    """Plugin configuration for NetBox Nutanix integration."""

    name = "netbox_nutanix"
    verbose_name = "Nutanix"
    description = "View and import VMs from Nutanix Prism Central"
    version = __version__
    author = "Jeremy Worden"
    author_email = "jeremy.worden@gmail.com"
    base_url = "nutanix"
    min_version = "4.7.7"

    required_settings = []

    default_settings = {
        "top_level_menu": True,
        # List of Prism Central hostnames to choose from
        "prism_centrals": [],
        # Optional saved credentials per Prism Central, keyed by hostname, to skip the
        # manual login form (e.g. a read-only service account):
        # "prism_credentials": {
        #     "pc-01.example.com": {"username": "svc-netbox@example.com", "password": "..."},
        # }
        "prism_credentials": {},
        # Connection settings
        "port": 9440,
        "timeout": 60,
        "verify_ssl": False,  # False for self-signed Prism certificates
        # Name matching for duplicate detection: "exact", "hostname" (strip domain), or "regex"
        "name_match_mode": "exact",
        "name_match_pattern": r"^([^.]+)",
        # Import/sync settings (same meaning as netbox-vcenter-server)
        "normalize_imported_name": True,
        "default_tag": "",
        "default_role": "",
        "default_platform": "",
        "default_vrf": "",
        "default_tenant": "",
        # Map Nutanix guest OS (from Nutanix Guest Tools, e.g. "linux:64:Ubuntu-22.04")
        # to NetBox platforms: [{"pattern": r"Ubuntu", "platform": "ubuntu"}, ...]
        "platform_mappings": [],
        # Sync the Nutanix VM description into NetBox comments of existing VMs
        "sync_vm_notes": False,
        # Name of a Text custom field on Virtual Machine to fill with the guest OS
        "guest_os_custom_field": "",
        # Move VMs to the NetBox cluster named like their Nutanix cluster
        "sync_cluster": False,
        "auto_create_clusters": False,
        "auto_create_cluster_type": "",
    }


config = NutanixConfig
