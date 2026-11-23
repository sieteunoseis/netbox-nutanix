# NetBox Nutanix Plugin

A NetBox plugin for viewing and importing VMs from Nutanix Prism Central.

![NetBox Version](https://img.shields.io/badge/NetBox-4.7.5+-blue)
![Python Version](https://img.shields.io/badge/Python-3.10+-green)
![Prism Central](https://img.shields.io/badge/Prism%20Central-v4%20API-purple)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)
[![PyPI](https://img.shields.io/pypi/v/netbox-nutanix)](https://pypi.org/project/netbox-nutanix/)

## Features

- **Multi-Prism Central Support** - Connect to multiple Prism Centrals (cached separately)
- **VM Dashboard** - View all AHV VMs with cluster, power state, vCPUs, memory, disk and IPs
- **VM Import** - Import VMs into NetBox with interfaces, MACs, IPs and virtual disks
- **Comparison View** - Compare Prism Central VMs with NetBox to find differences, then sync them
- **Manual Cache Control** - Data persists until you click Refresh
- **Read-only** - The plugin never changes anything in Nutanix

## Requirements

- NetBox 4.7.5 or higher (tested on 4.7.5)
- Python 3.10+
- Nutanix Prism Central with the v4 REST APIs (`vmm`, `clustermgmt`, `networking` v4.0)

## Installation

```bash
pip install netbox-nutanix
```

For NetBox Docker, add `netbox-nutanix` to your `plugin_requirements.txt` / `requirements-extra.txt`.

## Configuration

```python
PLUGINS = [
    "netbox_nutanix",
]

PLUGINS_CONFIG = {
    "netbox_nutanix": {
        # Required: Prism Centrals to choose from
        "prism_centrals": [
            "pc-01.example.com",
            "pc-02.example.com",
        ],
        # Optional saved credentials per Prism Central (skips the login form)
        "prism_credentials": {
            "pc-01.example.com": {"username": "svc-netbox@example.com", "password": "changeme"},
        },
        "port": 9440,
        "timeout": 60,
        "verify_ssl": False,          # False for self-signed Prism certificates
        "name_match_mode": "hostname",  # "exact", "hostname" or "regex"
        "name_match_pattern": r"^([^.]+)",
        "normalize_imported_name": True,
        "default_tag": "",            # Tag slug applied to imported/synced VMs
        "default_role": "",
        "default_platform": "",
        "default_vrf": "",
        "default_tenant": "",
        "platform_mappings": [],      # [{"pattern": r"Ubuntu", "platform": "ubuntu"}]
        "sync_vm_notes": False,       # Nutanix VM description -> NetBox comments
        "guest_os_custom_field": "",
        "sync_cluster": False,
        "auto_create_clusters": False,
        "auto_create_cluster_type": "",
    }
}
```

| Setting | Default | Description |
|---------|---------|-------------|
| `top_level_menu` | `True` | `False` lists the items under the shared **Plugins** menu instead. |

### Permissions

The account needs read access to VMs in Prism Central. What it can see is limited by its
Prism Central role (for example, roles scoped by category or project), so the dashboard only
shows the VMs that account can see. Cluster and subnet names are looked up when the account
is allowed to; otherwise those columns are left blank and the sync still works.

### What gets synced

- **VM**: name, vCPUs (sockets × cores × threads), memory, total disk, status (ON = active).
- **Interfaces**: one `VMInterface` per NIC, named `eth1..N` in Nutanix order, with MAC,
  connected state and the IPs Prism Central learned for it. Existing IPAM records are reused.
- **Disks**: one `VirtualDisk` per disk, named `Hard disk 1..N` (CD-ROMs are skipped).
- **Guest OS**: only reported for VMs running Nutanix Guest Tools.
- **Cluster** (with `sync_cluster`): the NetBox cluster with the same name as the Nutanix cluster.

The `eth1` and `Hard disk N` names are the same ones netbox-vcenter-server uses, so VMs moved from
VMware to Nutanix keep their existing interfaces and disks when updated.

**Compare** limits "Only in NetBox" to NetBox VMs in clusters named like a Nutanix cluster
seen in the sync, so VMs on other platforms aren't reported as orphans.

## Usage

1. Go to **Nutanix > Import Dashboard**, pick a Prism Central, enter credentials
   (`user@domain`; `DOMAIN\user` is rejected) or rely on saved ones, click **Connect & Sync**.
2. Tick VMs and click **Import Selected to NetBox**, choose the target cluster, import.
3. **Nutanix > Compare with NetBox** shows differences; **Sync All Differences** applies them.

## Troubleshooting

- **Authentication failed** - check the password and use `user@domain` format.
- **Access denied: account lacks permission to list VMs** - the account has no VM viewer role.
- **Connection failed** - check that the NetBox server can reach `https://<pc>:9440`.
- **Missing cluster names** - the account can't read `clustermgmt` clusters; grant view access.

## Development

```bash
git clone https://github.com/sieteunoseis/netbox-nutanix.git
cd netbox-nutanix
pip install -e ".[dev]" pytest
python -m pytest
black netbox_nutanix/ && isort netbox_nutanix/ && flake8 netbox_nutanix/ --max-line-length=120
```

## Support

If you find this plugin helpful, consider supporting development:

[![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-support-yellow?style=flat&logo=buy-me-a-coffee)](https://buymeacoffee.com/automatebldrs)

## License

Apache License 2.0 - See [LICENSE](LICENSE) for details.

## Author

sieteunoseis ([@sieteunoseis](https://github.com/sieteunoseis))
