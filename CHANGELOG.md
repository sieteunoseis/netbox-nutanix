# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-11-23

### Added
- Initial release, ported from netbox-vcenter-server 0.9.2.
- Prism Central v4 API client (VMs, clusters, subnets) with HTTP Basic auth and pagination.
- Dashboard to sync and view VMs from multiple Prism Centrals (cached until Refresh).
- Import selected VMs into NetBox with vCPUs, memory, disks, interfaces, MACs, IPs and status.
- Compare with NetBox (only in Nutanix / only in NetBox / differences) and Sync All Differences.
  "Only in NetBox" is limited to NetBox VMs in clusters named like a synced Nutanix cluster.
- Interfaces named `eth1..N` and disks `Hard disk 1..N` to match VMs migrated from VMware.
