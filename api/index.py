import os
import base64
import httpx
from fastapi import FastAPI, HTTPException
from typing import List, Optional

app = FastAPI()

# Vercel Environment Variables (Set these in your Vercel Dashboard)
USER_TOKEN = os.environ.get("DISCORD_USER_TOKEN")
# Optional: If you use Vercel KV, you can store data there.
# For simplicity, this example uses an in-memory set (resets on cold start).

# In a production setup, replace with Vercel KV or an external DB.
known_sku_ids = set()

# Headers required for selfbot requests to avoid immediate flagging
def get_headers():
    # A minimal X-Super-Properties header (base64 encoded JSON)
    # You should ideally capture a fresh one from your browser's network tab.
    super_props = base64.b64encode(b'{"os":"Windows","browser":"Chrome","device":"","system_locale":"en-US","browser_user_agent":"Mozilla/5.0","browser_version":"120.0.0.0","os_version":"10","referrer":"","referring_domain":"","referrer_current":"","referring_domain_current":"","release_channel":"stable","client_build_number":999999,"client_event_source":null}').decode()
    return {
        "Authorization": USER_TOKEN,
        "X-Super-Properties": super_props,
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }

@app.get("/api/skus")
async def get_all_skus():
    """Returns all SKU IDs collected so far."""
    return {"count": len(known_sku_ids), "skus": list(known_sku_ids)}

@app.get("/api/cron/sync")
async def sync_skus():
    """
    This endpoint is called by Vercel Cron.
    It fetches the latest collectibles and stores new SKU IDs.
    """
    if not USER_TOKEN:
        raise HTTPException(status_code=500, detail="DISCORD_USER_TOKEN not set")

    new_found = []
    async with httpx.AsyncClient() as client:
        # Endpoint to fetch all collectible categories (v2)[reference:1]
        url = "https://discord.com/api/v9/collectibles-categories/v2"
        try:
            resp = await client.get(url, headers=get_headers(), timeout=10.0)
            resp.raise_for_status()
            data = await resp.json()

            # Parse the categories to extract SKU IDs
            categories = data.get("categories", [])
            for category in categories:
                products = category.get("products", [])
                for product in products:
                    sku_id = product.get("sku_id")
                    if sku_id and sku_id not in known_sku_ids:
                        known_sku_ids.add(sku_id)
                        new_found.append(sku_id)
            
            # Also check the "collections" array if present[reference:2]
            collections = data.get("collections", [])
            for collection in collections:
                # Depending on the schema, collections might have products directly
                # or nested objects. Adjust parsing as needed.
                pass # Add logic here if collections contain SKUs

        except httpx.HTTPStatusError as e:
            # Handle rate limits (429) – the selfbot ecosystem handles this carefully[reference:3]
            raise HTTPException(status_code=e.response.status_code, detail=f"Discord API error: {e.response.text}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    return {"status": "success", "new_skus_found": new_found, "total_known": len(known_sku_ids)}

# Root endpoint for health check
@app.get("/")
def read_root():
    return {"message": "Discord SKU Collector API is running."}