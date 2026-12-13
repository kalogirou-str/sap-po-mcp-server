# SAP Purchase Orders MCP Server (read-only)

A small MCP server that lets OpenCode (or any other AI agent) read purchase orders from SAP S/4HANA through the OData API `API_PURCHASEORDER_2`.
It only sends GET requests, so it can never change data in SAP.

## 1. Prerequisites

- Company VPN is on (SAP is only reachable through it).
- Feniks, Docker and OpenCode are installed and running.
- The SAP API `API_PURCHASEORDER_2` is enabled on your system.
- Python 3.10 or newer. Check with `python --version`. To install it:
  ```
  winget install --id Python.Python.3.12 -e
  ```

## 2. Install

1. Download or clone this repo to a folder on your PC.
2. Install the Python packages:
   ```
   pip install "mcp>=2.3" httpx
   ```

## 3. Connect it to OpenCode

1. Open the OpenCode config file:
   ```
   code $HOME\.config\opencode\opencode.json
   ```
2. Inside `"mcp": { ... }`, add this block and fill in your own values:
   ```json
   "sap-po": {
     "type": "local",
     "command": [
       "python",
       "C:\\path\\to\\sap_po_mcp.py"
     ],
     "environment": {
       "SAP_BASE_URL": "https://your-sap-host:44300",
       "SAP_CLIENT": "100",
       "SAP_USER": "YOUR_SAP_USER",
       "SAP_PASSWORD": "YOUR_SAP_PASSWORD",
       "SAP_VERIFY_TLS": "false"
     },
     "enabled": true
   }
   
3. Save the file and check the connection:
   ```
   opencode mcp list
   ```
   `sap-po` should show as **connected**.

> The config file holds your password. Never commit it to Git.

## 4. Settings

| Variable | Example | Required |
|---|---|---|
| `SAP_BASE_URL` | `https://my-s4-host:44300` | yes |
| `SAP_USER` | your SAP user | yes |
| `SAP_PASSWORD` | your SAP password | yes |
| `SAP_CLIENT` | `100` | usually, on-premise |
| `SAP_VERIFY_TLS` | `false` to skip certificate checks (test systems only) | no |
| `SAP_SERVICE_PATH` | defaults to `/sap/opu/odata4/sap/api_purchaseorder_2/srvd_a2x/sap/purchaseorder/0001` | no |
| `SAP_CA_BUNDLE` | path to your company's root CA in PEM format | if SAP uses an internal certificate |

## 5. Use it

1. Make sure the VPN is on.
2. Open a terminal and start OpenCode:
   ```
   opencode
   ```
3. Ask a question in plain language, for example:
   - "Show me the last 5 purchase orders"
   - "Show purchase order 4500001234 with its items"
   - "Which POs for supplier 100023 were created this month?"

OpenCode calls the `sap-po` tools, reads the data from SAP and answers you:

<img width="1936" height="1360" alt="image" src="https://github.com/user-attachments/assets/ade16066-52ff-4db3-ac09-57201e370e76" />
