"""MCP server for invoices tool using FastMCP."""

from fastmcp import FastMCP
from src.invoices_store import get_all_invoices

# Create MCP server
mcp = FastMCP("MunimAI Invoices")


@mcp.tool()
def get_invoices() -> list[dict]:
    """
    Get all invoices for the authenticated user.
    
    Returns invoices with:
    - Basic details (invoice_id, supplier_name, amount, dates)
    - Masked bank details (account: XXXXXX1234, UPI: me***@paytm)
    - Status in plain language ("Waiting for review", "Paid on 2024-12-12")
    
    Invoices are returned newest first.
    
    **IMPORTANT:** This tool has NO inputs. The authenticated user 
    is automatically retrieved from the session context (_meta).
    """
    # FastMCP provides context via _meta
    # The authenticated user email should be in the context
    ctx = mcp.get_context()
    
    # Extract asker from metadata (passed by the application)
    asker = ctx.get("asker") if ctx else None
    
    # Security check: asker must be present
    if not asker:
        raise ValueError(
            "Authentication required: cannot determine who is asking. "
            "The session must provide the authenticated user."
        )
    
    # Get invoices with masked bank details
    invoices = get_all_invoices(asker=asker)
    
    return invoices


if __name__ == "__main__":
    # Run the MCP server
    mcp.run()
