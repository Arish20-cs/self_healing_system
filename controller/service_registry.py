"""
Dynamic Service Registry
Discovers running services via Docker API and performs health checks.
Falls back to config.yaml when Docker is unavailable.
"""

import subprocess
import json
import requests
import time
from config_loader import (
    get_services,
    get_service_port,
    get_threshold,
)


class ServiceRegistry:
    """Live service discovery and health monitoring."""

    def __init__(self):
        self.timeout = get_threshold("health_check_timeout") or 3

    # ── Docker Discovery ───────────────────────────────────────

    def get_running_containers(self):
        """Query Docker for running containers matching our services."""
        try:
            result = subprocess.run(
                ["docker", "ps", "--format", "{{json .}}"],
                capture_output=True, text=True, timeout=5
            )

            containers = {}
            for line in result.stdout.strip().split("\n"):
                if not line:
                    continue
                info = json.loads(line)
                name = info.get("Names", "").strip()
                containers[name] = {
                    "id": info.get("ID", ""),
                    "status": info.get("Status", ""),
                    "image": info.get("Image", ""),
                    "ports": info.get("Ports", ""),
                    "state": info.get("State", "running"),
                }

            return containers

        except Exception as e:
            print(f"Docker query failed: {e}")
            return {}

    # ── Health Checks ──────────────────────────────────────────

    def check_health(self, service_name):
        """
        Perform a health check on a service.
        Returns dict with status, latency, and details.
        """
        port = get_service_port(service_name, external=True)
        url = f"http://localhost:{port}/health"

        try:
            start = time.time()
            response = requests.get(url, timeout=self.timeout)
            latency = round(time.time() - start, 3)

            return {
                "service": service_name,
                "healthy": response.status_code == 200,
                "status_code": response.status_code,
                "latency": latency,
                "response": response.json() if response.headers.get(
                    "content-type", ""
                ).startswith("application/json") else response.text,
            }

        except requests.ConnectionError:
            return {
                "service": service_name,
                "healthy": False,
                "status_code": None,
                "latency": None,
                "response": "Connection refused",
            }
        except requests.Timeout:
            return {
                "service": service_name,
                "healthy": False,
                "status_code": None,
                "latency": self.timeout,
                "response": "Health check timed out",
            }
        except Exception as e:
            return {
                "service": service_name,
                "healthy": False,
                "status_code": None,
                "latency": None,
                "response": str(e),
            }

    # ── Full System Status ─────────────────────────────────────

    def get_all_status(self):
        """
        Return health status for all configured services.
        Combines Docker container info with live health checks.
        """
        services = get_services()
        containers = self.get_running_containers()
        status_map = {}

        for svc in services:
            health = self.check_health(svc)
            container_info = containers.get(svc, {})

            status_map[svc] = {
                **health,
                "container_id": container_info.get("id", "N/A"),
                "container_status": container_info.get("status", "not found"),
                "running": svc in containers,
            }

        return status_map

    def get_healthy_services(self):
        """Return list of service names that are currently healthy."""
        status = self.get_all_status()
        return [svc for svc, info in status.items() if info["healthy"]]

    def get_unhealthy_services(self):
        """Return list of service names that are currently unhealthy."""
        status = self.get_all_status()
        return [svc for svc, info in status.items() if not info["healthy"]]


# ── Quick Test ─────────────────────────────────────────────────

if __name__ == "__main__":
    registry = ServiceRegistry()

    print("=== Service Registry ===\n")

    print("--- Running Containers ---")
    containers = registry.get_running_containers()
    for name, info in containers.items():
        print(f"  {name}: {info['status']}")

    print("\n--- Health Checks ---")
    status = registry.get_all_status()
    for svc, info in status.items():
        icon = "✅" if info["healthy"] else "❌"
        latency = f"{info['latency']}s" if info["latency"] else "N/A"
        print(f"  {icon} {svc}: healthy={info['healthy']}, latency={latency}")
