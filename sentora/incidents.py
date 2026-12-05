"""Alert correlation: group related anomalies into one incident."""

from __future__ import annotations

from sentora.detection import Anomaly
from sentora.store import Store
from sentora.topology import SERVICES, dependencies_of, dependents_of


def related(a: str, b: str) -> bool:
    return a == b or b in dependencies_of(a) or b in dependents_of(a)


def likely_root(services: list[str], anomalous: set[str]) -> str:
    """The anomalous service whose own dependencies are all healthy."""
    candidates = [s for s in services if not (set(dependencies_of(s)) & anomalous)]
    return candidates[0] if candidates else services[0]


class IncidentManager:
    def __init__(self, store: Store) -> None:
        self.store = store

    def ingest(self, anomalies: list[Anomaly]) -> list[str]:
        """Attach anomalies to open incidents or open new ones. Returns new ids."""
        new_ids: list[str] = []
        open_incidents = [i for i in self.store.list_incidents(only_open=True)]
        unattached: list[Anomaly] = []
        for an in anomalies:
            target = next((i for i in open_incidents
                           if any(related(an.service, s) for s in i["affected"])), None)
            if target is None:
                unattached.append(an)
                continue
            if an.service not in target["affected"]:
                target["affected"].append(an.service)
                self.store.update_incident(target["id"], affected=target["affected"])
                self.store.add_event(target["id"], f"{an.service} also affected", an.evidence)
        if unattached:
            names = [a.service for a in unattached]
            root = likely_root(names, set(names))
            group = sorted(names, key=lambda n: (n != root, n))
            worst = "Critical" if any(a.severity == "critical" for a in unattached) else "Warning"
            iid = self.store.create_incident(f"{root} degraded", root, worst, group, "")
            for an in sorted(unattached, key=lambda a: a.service != root):
                self.store.add_event(iid, f"Anomaly detected on {an.service}", an.evidence)
            new_ids.append(iid)
        return new_ids
