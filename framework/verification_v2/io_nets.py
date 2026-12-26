"""Optional check: every input/output node named in the task is connected in the design.

Enabled with `--check-io-nets` (PCBSG_CHECK_IO_NETS=1). It runs after all layers have passed.
"""
import os
import re

IO_NETS_REWARD = 0.9


def enabled():
    return os.environ.get("PCBSG_CHECK_IO_NETS") == "1"


def split_nodes(*fields):
    """Node names from the InputNodes / OutputNodes columns, in order, without duplicates."""
    nodes = []
    for text in fields:
        for name in str(text or "").replace('"', "").split(","):
            name = name.strip()
            if name and name.lower() != "nan" and name not in nodes:
                nodes.append(name)
    return nodes


def _norm(name):
    name = re.sub(r"(?<=[A-Z0-9])n(?=$|_)", "", name)  # active-low suffix: CSn -> CS
    return re.sub(r"[^A-Z0-9+\-]+", "_", name.upper().lstrip("/+")).strip("_")


def _matches(node, net):
    """True if `net` is `node`, or contains it as a whole word (ADDR matches ADDR0 and SDRAM_ADDR)."""
    node, net = _norm(node), _norm(net)
    index = "" if node[-1:].isdigit() else r"\d*"
    return re.search(rf"(?:^|_){re.escape(node)}{index}(?:_|$)", net) is not None


def check_io_nets(snapshot, nodes):
    """Return one error per node that matches no connected net and no connected component pin."""
    names = set(snapshot.get("connected_net_names", []))
    names.update(n["name"] for n in snapshot.get("nets", []) if n.get("endpoints"))
    for comp in snapshot.get("components", []):
        for pin in comp.get("pins", []):
            if pin.get("net") and "NOCONNECT" not in pin["net"].upper() and pin.get("pin_name"):
                names.add(pin["pin_name"])
    return [f"Input/output node '{node}' is not connected to any component pin."
            for node in nodes if not any(_matches(node, net) for net in names)]
