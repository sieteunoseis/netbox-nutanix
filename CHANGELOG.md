# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.1] - 2026-12-11

### Fixed
- Category mapping now works for accounts denied the v4 category list (HTTP 403): the plugin falls
  back to the v3 VM list, which returns category names on each VM. A VM missing from that list is
  left unchanged.

## [0.2.0] - 2026-12-11

### Added
- Nutanix Categories mapping (#1): `category_custom_fields` copies category values into VM custom fields (text, long text, selection, multiple selection) and `category_tags` turns category keys into `Key: Value` tags, on import, update and Sync All Differences. Compare shows a *Categories* row when they differ. Categories are only fetched when one of the settings is used.

### Changed
- `min_version` bumped to 4.7.7.

## [0.1.1] - 2026-12-01

### Security
- Plugin views (dashboard, sync, refresh, import, compare, sync-differences) were reachable without authentication (same issue as netbox-vcenter-server #19). All views now require login plus `virtualization.view_virtualmachine`; import additionally requires `virtualization.add_virtualmachine` and sync-differences `virtualization.change_virtualmachine`.

### Changed
- `min_version` bumped to 4.7.6.

## [0.1.0] - 2026-11-23

### Added
- Initial release, ported from netbox-vcenter-server 0.9.2.
- Prism Central v4 API client (VMs, clusters, subnets) with HTTP Basic auth and pagination.
- Dashboard to sync and view VMs from multiple Prism Centrals (cached until Refresh).
- Import selected VMs into NetBox with vCPUs, memory, disks, interfaces, MACs, IPs and status.
- Compare with NetBox (only in Nutanix / only in NetBox / differences) and Sync All Differences.
  "Only in NetBox" is limited to NetBox VMs in clusters named like a synced Nutanix cluster.
- Interfaces named `eth1..N` and disks `Hard disk 1..N` to match VMs migrated from VMware.
