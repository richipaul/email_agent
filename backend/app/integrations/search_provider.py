import csv
import io
import re
from typing import List, Dict, Any, Optional
import httpx
from bs4 import BeautifulSoup
import logging

logger = logging.getLogger(__name__)

class SearchProvider:
    """Modular search provider supporting Web Search and CSV lead parsing."""

    @staticmethod
    def parse_csv_leads(content_bytes: bytes) -> List[Dict[str, Any]]:
        """Parses CSV uploaded bytes into a list of standardized lead dicts."""
        decoded = content_bytes.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(decoded))
        leads = []

        # Standard header mappings
        header_map = {
            "company": "company_name",
            "company name": "company_name",
            "organization": "company_name",
            "website": "website",
            "url": "website",
            "domain": "website",
            "email": "business_email",
            "business email": "business_email",
            "contact email": "business_email",
            "contact": "contact_name",
            "contact name": "contact_name",
            "name": "contact_name",
            "title": "contact_role",
            "role": "contact_role",
            "position": "contact_role",
            "industry": "industry",
            "sector": "industry",
            "location": "location",
            "city": "location",
            "country": "location",
            "description": "company_description",
            "about": "company_description"
        }

        for row in reader:
            normalized_row = {}
            for col_name, val in row.items():
                if not col_name:
                    continue
                clean_col = col_name.strip().lower()
                mapped_field = header_map.get(clean_col)
                if mapped_field and val:
                    normalized_row[mapped_field] = val.strip()

            company = normalized_row.get("company_name")
            if company:
                leads.append({
                    "company_name": company,
                    "website": normalized_row.get("website", ""),
                    "industry": normalized_row.get("industry", "General"),
                    "location": normalized_row.get("location", "Not specified"),
                    "company_description": normalized_row.get("company_description", ""),
                    "business_email": normalized_row.get("business_email", ""),
                    "contact_name": normalized_row.get("contact_name", ""),
                    "contact_role": normalized_row.get("contact_role", ""),
                    "source_url": "CSV Import"
                })

        return leads

    @staticmethod
    def export_leads_csv(leads: List[Any]) -> str:
        """Converts database lead objects into a standard CSV string."""
        output = io.StringIO()
        fieldnames = [
            "id", "company_name", "website", "industry", "location",
            "business_email", "contact_name", "contact_role",
            "qualification_score", "qualification_category", "lead_status", "source_url"
        ]
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()

        for lead in leads:
            writer.writerow({
                "id": lead.id,
                "company_name": lead.company_name,
                "website": lead.website or "",
                "industry": lead.industry or "",
                "location": lead.location or "",
                "business_email": lead.business_email or "",
                "contact_name": lead.contact_name or "",
                "contact_role": lead.contact_role or "",
                "qualification_score": lead.qualification_score,
                "qualification_category": lead.qualification_category,
                "lead_status": lead.lead_status,
                "source_url": lead.source_url or ""
            })

        return output.getvalue()

    async def _extract_real_email_and_seo(self, client: httpx.AsyncClient, base_url: str) -> tuple[str, str]:
        """Fetches homepage and /contact pages to find the best ranked public email and run a quick SEO/UX audit."""
        email_re = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
        ignored_parts = (
            "example.com", "sentry.io", "wixpress.com", ".png", ".jpg", ".jpeg", ".webp", ".svg",
            "noreply", "no-reply", "donotreply", "careers@", "jobs@", "hr@", "billing@",
            "accounts@", "privacy@", "legal@", "webmaster@", "abuse@", "postmaster@"
        )
        base = base_url.rstrip("/")
        candidates = []
        seo_notes = []
        for idx, path in enumerate(("", "/contact", "/contact-us", "/about")):
            try:
                resp = await client.get(f"{base}{path}", timeout=6.0)
                if resp.status_code != 200:
                    continue
                if idx == 0:
                    html_lower = resp.text.lower()
                    if "<meta name=\"description\"" not in html_lower and "name='description'" not in html_lower:
                        seo_notes.append("missing Google meta description")
                    if "viewport" not in html_lower:
                        seo_notes.append("missing mobile viewport tag")
                    if "wa.me/" not in html_lower and "whatsapp" not in html_lower:
                        seo_notes.append("no instant WhatsApp/chat widget for after-hours leads")
                    if base.startswith("http://"):
                        seo_notes.append("not using HTTPS")
                for match in email_re.findall(resp.text):
                    c = match.strip().lower()
                    if any(bad in c for bad in ignored_parts) or len(c) > 80:
                        continue
                    if c not in candidates:
                        candidates.append(c)
            except Exception:
                continue

        def _rank(addr: str) -> int:
            local = addr.split("@", 1)[0]
            if local in ("info", "support", "admin", "help"):
                return 4
            if local in ("sales", "marketing", "pr", "media", "enquiries", "enquiry"):
                return 3
            if local in ("hello", "contact", "office", "hi", "team", "founder"):
                return 2
            return 1  # Personal/named email (highest reply rate)

        found_email = min(candidates, key=_rank) if candidates else ""
        seo_summary = "; ".join(seo_notes[:2]) if seo_notes else "could capture more after-hours leads with a WhatsApp/AI booking assistant"
        return found_email, seo_summary

    async def discover_companies(
        self,
        query: str,
        industry: Optional[str] = None,
        location: Optional[str] = None,
        max_results: int = 10
    ) -> List[Dict[str, Any]]:
        """Searches public business websites, skips directories/aggregators, extracts real emails & SEO issues."""
        from urllib.parse import quote_plus, parse_qs, urlparse, unquote
        search_terms = [query]
        if industry:
            search_terms.append(industry)
        if location:
            search_terms.append(location)
        full_query = " ".join(search_terms)

        blocked_domains = (
            "indiamart.com", "justdial.com", "sulekha.com", "getdistributors.com",
            "tradeindia.com", "magicbricks.com", "99acres.com", "housing.com",
            "yellowpages", "urbanpro.com", "facebook.com", "instagram.com",
            "linkedin.com", "youtube.com", "wikipedia.org", "quora.com", "reddit.com",
        )

        discovered = []
        seen_emails = set()
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            }
            url = f"https://html.duckduckgo.com/html/?q={quote_plus(full_query)}"
            async with httpx.AsyncClient(timeout=10.0, follow_redirects=True, headers=headers) as client:
                resp = await client.get(url)
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, "html.parser")
                    results = soup.find_all("div", class_="result")

                    for r in results[: max_results * 3]:
                        if len(discovered) >= max_results:
                            break
                        title_tag = r.find("a", class_="result__a")
                        snippet_tag = r.find("a", class_="result__snippet")
                        if not title_tag:
                            continue

                        title = title_tag.get_text(strip=True)
                        snippet = snippet_tag.get_text(strip=True) if snippet_tag else ""
                        raw_href = title_tag.get("href", "")
                        if "uddg=" in raw_href:
                            qs = parse_qs(urlparse(raw_href).query)
                            raw_href = unquote(qs.get("uddg", [raw_href])[0])
                        if not raw_href.startswith("http"):
                            continue

                        parsed = urlparse(raw_href)
                        netloc = parsed.netloc.lower()
                        if any(b in netloc for b in blocked_domains):
                            continue

                        root_url = f"{parsed.scheme}://{parsed.netloc}"
                        real_email, seo_note = await self._extract_real_email_and_seo(client, root_url)
                        if not real_email or real_email in seen_emails:
                            continue
                        seen_emails.add(real_email)

                        clean_company = re.sub(r"(\s*[-|–:].*|\s*Inc\.?|\s*LLC|\s*Pvt\.? Ltd\.?)$", "", title).strip()
                        # If scraped title looks like a generic SEO list or "Home", derive clean brand name from domain
                        if not clean_company or clean_company.lower() in ("home", "welcome", "index", "contact", "contact us") or clean_company.count(",") >= 2 or len(clean_company) > 55:
                            brand_part = netloc.replace("www.", "").split(".")[0]
                            clean_company = brand_part.replace("-", " ").replace("_", " ").title()

                        discovered.append({
                            "company_name": clean_company,
                            "website": root_url,
                            "industry": industry or "Business Services",
                            "location": location or "India",
                            "company_description": f"SEO/UX check: {seo_note}. {snippet[:140]}",
                            "business_email": real_email,
                            "contact_name": "Team",
                            "contact_role": "Owner / Management",
                            "source_url": raw_href
                        })
        except Exception as e:
            logger.warning(f"Web discovery encountered error: {e}")

        return discovered

search_provider = SearchProvider()
