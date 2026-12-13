"""Read-only MCP server for SAP S/4HANA purchase orders (API_PURCHASEORDER_2, OData V4).

Configuration comes from environment variables, never from the chat:
  SAP_BASE_URL       e.g. https://my-s4-host:44300   (required)
  SAP_USER           your SAP user                   (required)
  SAP_PASSWORD       your SAP password               (required)
  SAP_CLIENT         sap-client, e.g. 100            (optional)
  SAP_SERVICE_PATH   default: /sap/opu/odata4/sap/api_purchaseorder_2/srvd_a2x/sap/purchaseorder/0001
  SAP_CA_BUNDLE      path to a PEM file if SAP uses a company CA (optional)
  SAP_VERIFY_TLS     "false" only for a test system with a self-signed cert (default true)

Only HTTP GET is ever sent, so the server cannot create, change or delete anything.
"""
import os
import re
import xml.etree.ElementTree as ET
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

DEFAULT_SERVICE_PATH = "/sap/opu/odata4/sap/api_purchaseorder_2/srvd_a2x/sap/purchaseorder/0001"
HEADER_SET = "PurchaseOrder"
ITEM_SET = "PurchaseOrderItem"
ITEM_NAV = "_PurchaseOrderItem"
MAX_TOP = 200

mcp = MCPServer("sap-purchase-orders")
_metadata_cache: str | None = None


def _client() -> httpx.Client:
    missing = [v for v in ("SAP_BASE_URL", "SAP_USER", "SAP_PASSWORD") if not os.environ.get(v)]
    if missing:
        raise ToolError(f"Missing environment variables: {', '.join(missing)}")
    base = os.environ["SAP_BASE_URL"].rstrip("/")
    path = os.environ.get("SAP_SERVICE_PATH", DEFAULT_SERVICE_PATH).strip("/")
    verify: Any = True
    if os.environ.get("SAP_CA_BUNDLE"):
        verify = os.environ["SAP_CA_BUNDLE"]
    elif os.environ.get("SAP_VERIFY_TLS", "true").lower() == "false":
        verify = False
    params = {"sap-client": os.environ["SAP_CLIENT"]} if os.environ.get("SAP_CLIENT") else {}
    return httpx.Client(
        base_url=f"{base}/{path}/",
        auth=(os.environ["SAP_USER"], os.environ["SAP_PASSWORD"]),
        headers={"Accept": "application/json"},
        params=params,
        verify=verify,
        timeout=60,
    )


def _get(url: str, params: dict | None = None, accept: str = "application/json") -> httpx.Response:
    with _client() as c:
        r = c.get(url, params={k: v for k, v in (params or {}).items() if v not in (None, "")},
                  headers={"Accept": accept})
    if r.status_code >= 400:
        detail = r.text[:1500]
        try:
            detail = r.json().get("error", {}).get("message", detail)
        except Exception:
            pass
        raise ToolError(f"SAP returned HTTP {r.status_code}: {detail}")
    return r


def _strip(obj: Any) -> Any:
    """Drop OData annotations (@odata.etag etc.) to keep answers compact."""
    if isinstance(obj, dict):
        return {k: _strip(v) for k, v in obj.items() if not k.startswith("@") or k in ("@odata.count", "@odata.nextLink")}
    if isinstance(obj, list):
        return [_strip(v) for v in obj]
    return obj


def _lit(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _top(top: int) -> int:
    return max(1, min(int(top), MAX_TOP))


@mcp.tool()
def get_purchase_order(number: str, include_items: bool = True) -> dict:
    """Get one purchase order by its number (e.g. 4500000123), optionally with its items."""
    if not re.fullmatch(r"[A-Za-z0-9]{1,10}", number):
        raise ToolError("A purchase order number is up to 10 letters or digits.")
    params = {"$expand": ITEM_NAV} if include_items else {}
    return _strip(_get(f"{HEADER_SET}({_lit(number)})", params).json())


@mcp.tool()
def search_purchase_orders(
    supplier: str = "",
    company_code: str = "",
    purchasing_organization: str = "",
    purchasing_group: str = "",
    created_by_user: str = "",
    date_from: str = "",
    date_to: str = "",
    extra_filter: str = "",
    select: str = "",
    include_items: bool = False,
    orderby: str = "PurchaseOrder desc",
    top: int = 50,
) -> dict:
    """Search purchase order headers. All filters are optional and combined with AND.
    date_from / date_to filter PurchaseOrderDate and take YYYY-MM-DD.
    extra_filter takes a raw OData $filter expression for other fields.
    Use describe_entity to see the available field names."""
    parts = []
    for field, value in (("Supplier", supplier), ("CompanyCode", company_code),
                         ("PurchasingOrganization", purchasing_organization),
                         ("PurchasingGroup", purchasing_group), ("CreatedByUser", created_by_user)):
        if value:
            parts.append(f"{field} eq {_lit(value)}")
    for op, value in (("ge", date_from), ("le", date_to)):
        if value:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                raise ToolError("Dates must be YYYY-MM-DD.")
            parts.append(f"PurchaseOrderDate {op} {value}")
    if extra_filter:
        parts.append(f"({extra_filter})")
    params = {"$filter": " and ".join(parts), "$select": select, "$orderby": orderby,
              "$expand": ITEM_NAV if include_items else None, "$top": _top(top), "$count": "true"}
    return _strip(_get(HEADER_SET, params).json())


@mcp.tool()
def search_purchase_order_items(
    material: str = "",
    plant: str = "",
    purchase_order: str = "",
    extra_filter: str = "",
    select: str = "",
    orderby: str = "PurchaseOrder desc",
    top: int = 50,
) -> dict:
    """Search purchase order items by material, plant or order number (combined with AND).
    extra_filter takes a raw OData $filter expression for other fields."""
    parts = []
    for field, value in (("Material", material), ("Plant", plant), ("PurchaseOrder", purchase_order)):
        if value:
            parts.append(f"{field} eq {_lit(value)}")
    if extra_filter:
        parts.append(f"({extra_filter})")
    params = {"$filter": " and ".join(parts), "$select": select, "$orderby": orderby,
              "$top": _top(top), "$count": "true"}
    return _strip(_get(ITEM_SET, params).json())


@mcp.tool()
def query_entity_set(entity_set: str, filter: str = "", select: str = "", expand: str = "",
                     orderby: str = "", top: int = 50, skip: int = 0) -> dict:
    """Run a read-only OData query against any entity set of the service (see list_entity_sets)."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", entity_set):
        raise ToolError("entity_set must be a plain entity set name, e.g. PurchaseOrder.")
    params = {"$filter": filter, "$select": select, "$expand": expand, "$orderby": orderby,
              "$top": _top(top), "$skip": skip or None, "$count": "true"}
    return _strip(_get(entity_set, params).json())


def _metadata() -> ET.Element:
    global _metadata_cache
    if _metadata_cache is None:
        _metadata_cache = _get("$metadata", accept="application/xml").text
    return ET.fromstring(_metadata_cache)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


@mcp.tool()
def list_entity_sets() -> list[dict]:
    """List the entity sets the service exposes and the entity type behind each."""
    root = _metadata()
    return [{"entity_set": el.get("Name"), "entity_type": el.get("EntityType")}
            for el in root.iter() if _local(el.tag) == "EntitySet"]


@mcp.tool()
def describe_entity(entity_set: str) -> dict:
    """Show the fields (name, type, label) and navigation properties of an entity set."""
    root = _metadata()
    type_name = next((el.get("EntityType") for el in root.iter()
                      if _local(el.tag) == "EntitySet" and el.get("Name") == entity_set), None)
    if not type_name:
        raise ToolError(f"Unknown entity set {entity_set}. Call list_entity_sets.")
    short = type_name.rsplit(".", 1)[-1]
    etype = next((el for el in root.iter() if _local(el.tag) == "EntityType" and el.get("Name") == short), None)
    labels = {}
    for ann in root.iter():
        if _local(ann.tag) == "Annotations" and ann.get("Target", "").startswith(f"{type_name.rsplit('.', 1)[0]}.{short}/"):
            for a in ann:
                if a.get("Term", "").endswith("Common.Label") or a.get("Term", "").endswith(".Label"):
                    labels[ann.get("Target").split("/", 1)[1]] = a.get("String")
    fields = [{"name": p.get("Name"), "type": p.get("Type"), "label": labels.get(p.get("Name"))}
              for p in etype if _local(p.tag) == "Property"]
    keys = [k.get("Name") for k in etype.iter() if _local(k.tag) == "PropertyRef"]
    navs = [{"name": n.get("Name"), "type": n.get("Type")} for n in etype if _local(n.tag) == "NavigationProperty"]
    return {"entity_set": entity_set, "keys": keys, "fields": fields, "navigation": navs}


if __name__ == "__main__":
    mcp.run()
