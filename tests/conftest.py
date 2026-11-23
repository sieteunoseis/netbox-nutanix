"""Stub NetBox modules so the client can be tested without a NetBox install."""

import sys
import types

if "netbox.plugins" not in sys.modules:
    netbox = types.ModuleType("netbox")
    plugins = types.ModuleType("netbox.plugins")

    class PluginConfig:  # minimal stand-in
        pass

    plugins.PluginConfig = PluginConfig
    netbox.plugins = plugins
    sys.modules["netbox"] = netbox
    sys.modules["netbox.plugins"] = plugins
