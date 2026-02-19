"""
Dynamic Configuration Loader
Reads config.yaml and provides typed access to all system settings.
"""

import os
import yaml


_CONFIG_CACHE = None
_CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.yaml")


def load_config(path=None):
    """Load and cache the configuration from config.yaml."""
    global _CONFIG_CACHE
    if _CONFIG_CACHE is None or path is not None:
        config_path = path or _CONFIG_PATH
        with open(config_path, "r") as f:
            _CONFIG_CACHE = yaml.safe_load(f)
    return _CONFIG_CACHE


def reload_config():
    """Force reload the configuration (useful for tests or live reload)."""
    global _CONFIG_CACHE
    _CONFIG_CACHE = None
    return load_config()


# ── Service Discovery ─────────────────────────────────────────

def get_services():
    """Return list of all service names from config."""
    config = load_config()
    return list(config.get("services", {}).keys())


def get_service_config(service_name):
    """Return full config dict for a specific service."""
    config = load_config()
    return config.get("services", {}).get(service_name, {})


def get_dependencies(service_name):
    """Return list of dependencies for a service."""
    svc = get_service_config(service_name)
    return svc.get("dependencies", [])


def get_service_env(service_name):
    """Return environment variables dict for a service."""
    svc = get_service_config(service_name)
    return svc.get("env", {})


def get_service_port(service_name, external=False):
    """Return the port for a service (internal or external)."""
    svc = get_service_config(service_name)
    key = "external_port" if external else "port"
    return svc.get(key, 5000)


# ── Dependency Order (Topological Sort) ────────────────────────

def get_dependency_order():
    """
    Return services in dependency order (deepest dependencies first).
    Uses topological sort — safe for healing restart order.
    """
    config = load_config()
    services = config.get("services", {})

    # Build adjacency: service -> its dependencies
    visited = set()
    order = []

    def dfs(node):
        if node in visited:
            return
        visited.add(node)
        deps = services.get(node, {}).get("dependencies", [])
        for dep in deps:
            dfs(dep)
        order.append(node)

    for svc in services:
        dfs(svc)

    return order


# ── Thresholds ─────────────────────────────────────────────────

def get_thresholds():
    """Return the thresholds config dict."""
    config = load_config()
    return config.get("thresholds", {})


def get_threshold(name):
    """Return a specific threshold value by name."""
    return get_thresholds().get(name)


# ── ML Config ──────────────────────────────────────────────────

def get_ml_config():
    """Return the ML/LSTM configuration dict."""
    config = load_config()
    return config.get("ml", {})


# ── Paths ──────────────────────────────────────────────────────

def get_paths():
    """Return the paths configuration dict."""
    config = load_config()
    return config.get("paths", {})


def get_path(name):
    """Return a specific path value by name."""
    return get_paths().get(name)


# ── Dashboard ──────────────────────────────────────────────────

def get_dashboard_config():
    """Return the dashboard configuration dict."""
    config = load_config()
    return config.get("dashboard", {})


# ── Quick Test ─────────────────────────────────────────────────

if __name__ == "__main__":
    config = load_config()
    print("=== Self-Healing System Config ===")
    print(f"Services: {get_services()}")
    print(f"Dependency Order: {get_dependency_order()}")
    print(f"Thresholds: {get_thresholds()}")
    print(f"ML Config: {get_ml_config()}")
    print(f"Paths: {get_paths()}")
    print(f"\nGateway deps: {get_dependencies('gateway')}")
    print(f"Payment deps: {get_dependencies('payment')}")
