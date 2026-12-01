import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from app.main import app, seed_initial_demo_data
from app.database import init_db

@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    await init_db()
    await seed_initial_demo_data()

@pytest.mark.asyncio
async def test_health_check():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] in ("ok", "warning")
        assert data["app_version"] == "1.0.0"
        assert data["database"]["status"] == "ok"

@pytest.mark.asyncio
async def test_products_api():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Create product
        prod_payload = {
            "product_name": "Test Energy Solution",
            "description": "Industrial power monitoring device",
            "value_proposition": "Cut 15% off electric bill",
            "target_industries": "Manufacturing"
        }
        create_resp = await client.post("/api/products", json=prod_payload)
        assert create_resp.status_code == 201
        product = create_resp.json()
        assert product["product_name"] == "Test Energy Solution"

        # List products
        list_resp = await client.get("/api/products")
        assert list_resp.status_code == 200
        assert len(list_resp.json()) >= 1

@pytest.mark.asyncio
async def test_leads_api_and_discovery():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Trigger lead discovery
        disc_payload = {
            "query": "Find manufacturing plants in West Bengal",
            "industry": "Manufacturing",
            "location": "West Bengal",
            "max_results": 3
        }
        disc_resp = await client.post("/api/leads/discover", json=disc_payload)
        assert disc_resp.status_code == 200
        disc_data = disc_resp.json()
        assert disc_data["status"] == "success"
        assert len(disc_data["leads"]) >= 1

        lead_id = disc_data["leads"][0]["id"]

        # Qualify lead
        qual_resp = await client.post(f"/api/leads/{lead_id}/qualify")
        assert qual_resp.status_code == 200
        qualified_lead = qual_resp.json()
        assert qualified_lead["qualification_score"] >= 0.0

@pytest.mark.asyncio
async def test_campaign_workflow_and_outreach(monkeypatch):
    monkeypatch.setattr("app.config.settings.SAFE_TEST_MODE", True)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Create product for campaign
        prod_resp = await client.post("/api/products", json={
            "product_name": "Outreach Test Product",
            "description": "Testing outreach description",
            "value_proposition": "Testing value prop",
            "target_industries": "Manufacturing"
        })
        product_id = prod_resp.json()["id"]

        # Create campaign
        camp_resp = await client.post("/api/campaigns", json={
            "campaign_name": "Automated Test Campaign",
            "product_id": product_id,
            "target_description": "Targeting test plants",
            "daily_limit": 10,
            "min_qualification_score": 0.0
        })
        assert camp_resp.status_code == 201
        campaign_id = camp_resp.json()["id"]

        # Generate emails for eligible leads in this campaign
        gen_resp = await client.post(f"/api/campaigns/{campaign_id}/generate-emails?max_drafts=2")
        assert gen_resp.status_code == 200

        # View emails
        emails_resp = await client.get(f"/api/emails?campaign_id={campaign_id}")
        assert emails_resp.status_code == 200
        emails = emails_resp.json()
        if emails:
            email_id = emails[0]["id"]
            # Approve email
            app_resp = await client.post(f"/api/emails/{email_id}/approve")
            assert app_resp.status_code == 200
            assert app_resp.json()["sending_status"] == "approved"

            # Send email (Test Mode)
            send_resp = await client.post(f"/api/emails/{email_id}/send")
            assert send_resp.status_code == 200
            assert send_resp.json()["sending_status"] == "sent"

@pytest.mark.asyncio
async def test_analytics_api():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/api/analytics/overview")
        assert resp.status_code == 200
        data = resp.json()
        assert "metrics" in data
        assert "funnel" in data
        assert "chart_data" in data

@pytest.mark.asyncio
async def test_agents_status_api():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/api/agents/status")
        assert resp.status_code == 200
        agents = resp.json()
        assert len(agents) == 7

@pytest.mark.asyncio
async def test_suppression_and_settings():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Add email to suppression
        add_resp = await client.post("/api/settings/suppression?email=optout@test.com&reason=user_request")
        assert add_resp.status_code == 201

        # List suppression
        list_resp = await client.get("/api/settings/suppression")
        assert list_resp.status_code == 200
        suppressed = [s["email_address"] for s in list_resp.json()]
        assert "optout@test.com" in suppressed
