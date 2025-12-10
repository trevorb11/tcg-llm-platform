"""
Better Business Bureau (BBB) Integration
Fetches BBB ratings, accreditation status, and complaint history
Uses web scraping approach as BBB doesn't have a public API
"""

import os
import json
import requests
from datetime import datetime
from decimal import Decimal
import time
import re
from urllib.parse import quote_plus

# BBB search URL
BBB_SEARCH_URL = "https://www.bbb.org/search"
BBB_API_SEARCH_URL = "https://www.bbb.org/api/search"

# User agent for requests
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Accept-Language": "en-US,en;q=0.9"
}


def search_bbb_business(company_name, city=None, state=None, zip_code=None):
    """Search for a business on BBB"""
    # Build location string
    location = ""
    if city and state:
        location = f"{city}, {state}"
    elif state:
        location = state
    elif zip_code:
        location = zip_code

    # Use BBB's internal API endpoint
    params = {
        "find_country": "USA",
        "find_text": company_name,
        "find_loc": location,
        "find_type": "Category",
        "page": 1,
        "touched": 1
    }

    try:
        response = requests.get(
            BBB_API_SEARCH_URL,
            params=params,
            headers=HEADERS,
            timeout=30
        )

        if response.status_code == 200:
            data = response.json()
            results = data.get("results", [])
            if results:
                return results[0]
    except Exception as e:
        print(f"BBB API search failed: {e}")

    return None


def get_bbb_profile(business_url):
    """Get detailed BBB profile for a business"""
    if not business_url:
        return None

    # Ensure URL is complete
    if not business_url.startswith("http"):
        business_url = f"https://www.bbb.org{business_url}"

    try:
        response = requests.get(
            business_url,
            headers=HEADERS,
            timeout=30
        )

        if response.status_code != 200:
            return None

        # Parse HTML response to extract BBB data
        html = response.text

        # Extract rating (A+, A, A-, B+, etc.)
        rating_match = re.search(r'data-rating="([A-F][+-]?)"', html)
        rating = rating_match.group(1) if rating_match else None

        # Try alternate pattern
        if not rating:
            rating_match = re.search(r'"rating":\s*"([A-F][+-]?)"', html)
            rating = rating_match.group(1) if rating_match else None

        # Extract accreditation status
        accredited = "bbb-accredited" in html.lower() or "accredited business" in html.lower()

        # Extract years in business
        years_match = re.search(r'(\d+)\s*(?:Years?|yrs?)\s*(?:in\s*)?Business', html, re.IGNORECASE)
        years_in_business = int(years_match.group(1)) if years_match else None

        # Extract complaint info
        complaint_match = re.search(r'(\d+)\s*(?:complaints?|complaint\(s\))', html, re.IGNORECASE)
        complaints = int(complaint_match.group(1)) if complaint_match else 0

        # Extract customer reviews
        review_match = re.search(r'(\d+)\s*(?:Customer\s*)?Reviews?', html, re.IGNORECASE)
        review_count = int(review_match.group(1)) if review_match else 0

        # Extract customer review rating (out of 5)
        customer_rating_match = re.search(r'(\d+(?:\.\d+)?)\s*/\s*5\s*(?:stars?)?', html, re.IGNORECASE)
        customer_rating = float(customer_rating_match.group(1)) if customer_rating_match else None

        return {
            "bbb_rating": rating,
            "is_accredited": accredited,
            "years_in_business": years_in_business,
            "total_complaints": complaints,
            "customer_review_count": review_count,
            "customer_rating": customer_rating,
            "bbb_url": business_url
        }

    except Exception as e:
        print(f"BBB profile fetch failed: {e}")
        return None


def parse_bbb_search_result(result):
    """Parse BBB search result into structured format"""
    if not result:
        return None

    return {
        "business_name": result.get("businessName"),
        "bbb_rating": result.get("rating"),
        "is_accredited": result.get("isAccredited", False),
        "primary_category": result.get("primaryCategory"),
        "phone": result.get("phone"),
        "address": {
            "street": result.get("address"),
            "city": result.get("city"),
            "state": result.get("state"),
            "zip": result.get("postalCode")
        },
        "bbb_url": result.get("reportUrl") or result.get("businessUrl"),
        "years_in_business": result.get("yearsInBusiness"),
        "complaint_count": result.get("complaintCount", 0)
    }


def convert_bbb_rating_to_score(rating):
    """Convert BBB letter rating to numeric score (0-100)"""
    rating_map = {
        "A+": 100,
        "A": 95,
        "A-": 90,
        "B+": 85,
        "B": 80,
        "B-": 75,
        "C+": 70,
        "C": 65,
        "C-": 60,
        "D+": 55,
        "D": 50,
        "D-": 45,
        "F": 30,
        "NR": None  # Not Rated
    }
    return rating_map.get(rating)


def enrich_contact_bbb(contact, db):
    """Enrich a single contact with BBB data"""
    from app.models import Firmographic

    try:
        company_name = contact.company_name or contact.dba_name
        if not company_name:
            return {
                "success": False,
                "contact_id": str(contact.id),
                "error": "No company name available"
            }

        # Search for business on BBB
        search_result = search_bbb_business(
            company_name,
            contact.city,
            contact.state,
            contact.zip_code
        )

        if not search_result:
            return {
                "success": False,
                "contact_id": str(contact.id),
                "company_name": company_name,
                "message": "Business not found on BBB"
            }

        # Parse search result
        parsed_data = parse_bbb_search_result(search_result)

        # Get detailed profile if URL available
        profile_data = None
        if parsed_data and parsed_data.get("bbb_url"):
            profile_data = get_bbb_profile(parsed_data["bbb_url"])
            if profile_data:
                # Merge profile data
                parsed_data.update(profile_data)

        # Calculate quality score
        bbb_score = convert_bbb_rating_to_score(parsed_data.get("bbb_rating"))

        # Store as Firmographic with BBB-specific data
        # Check if firmographic already exists for this contact
        existing_firmo = Firmographic.query.filter_by(
            contact_id=contact.id,
            data_source="bbb"
        ).first()

        if existing_firmo:
            # Update existing record
            existing_firmo.data_quality_score = bbb_score
            existing_firmo.updated_at = datetime.utcnow()
            firmographic = existing_firmo
        else:
            # Create new firmographic record for BBB data
            firmographic = Firmographic(
                contact_id=contact.id,
                data_source="bbb",
                legal_name=parsed_data.get("business_name"),
                headquarters_address=parsed_data.get("address"),
                company_age_years=parsed_data.get("years_in_business"),
                data_quality_score=bbb_score,
                match_confidence=Decimal("0.80"),
                data_retrieved_at=datetime.utcnow()
            )
            db.session.add(firmographic)

        # Store full BBB data in raw field using the existing firmographic
        # We'll update the contact's notes or create a separate storage

        db.session.commit()

        return {
            "success": True,
            "contact_id": str(contact.id),
            "company_name": company_name,
            "data": {
                "bbb_rating": parsed_data.get("bbb_rating"),
                "bbb_score": bbb_score,
                "is_accredited": parsed_data.get("is_accredited"),
                "years_in_business": parsed_data.get("years_in_business"),
                "total_complaints": parsed_data.get("total_complaints", parsed_data.get("complaint_count", 0)),
                "customer_review_count": parsed_data.get("customer_review_count"),
                "customer_rating": parsed_data.get("customer_rating"),
                "bbb_url": parsed_data.get("bbb_url")
            }
        }

    except Exception as e:
        db.session.rollback()
        return {
            "success": False,
            "contact_id": str(contact.id),
            "error": str(e)
        }


def enrich_batch_bbb(contacts, db, delay_between_calls=2.0):
    """Enrich a batch of contacts with BBB data"""
    results = []
    successful = 0
    failed = 0

    for i, contact in enumerate(contacts):
        print(f"BBB enrichment {i+1}/{len(contacts)}: {contact.company_name}")

        result = enrich_contact_bbb(contact, db)
        results.append(result)

        if result["success"]:
            successful += 1
        else:
            failed += 1

        # Longer delay for BBB to avoid rate limiting
        if i < len(contacts) - 1:
            time.sleep(delay_between_calls)

    return {
        "source": "bbb",
        "total_processed": len(contacts),
        "successful": successful,
        "failed": failed,
        "results": results
    }


def get_bbb_summary(contact_id, db):
    """Get BBB summary for a contact"""
    from app.models import Firmographic

    firmo = Firmographic.query.filter_by(
        contact_id=contact_id,
        data_source="bbb"
    ).first()

    if not firmo:
        return None

    return {
        "bbb_rating_score": firmo.data_quality_score,
        "years_in_business": firmo.company_age_years,
        "data_retrieved_at": firmo.data_retrieved_at.isoformat() if firmo.data_retrieved_at else None
    }


def use_perplexity_for_bbb(contact, db):
    """
    Fallback: Use Perplexity to research BBB information if web scraping fails
    This uses the existing Perplexity integration with a BBB-specific prompt
    """
    from app.services.enrichment import call_perplexity, parse_enrichment_response
    from app.models import Firmographic

    company_name = contact.company_name or contact.dba_name
    if not company_name:
        return None

    location = f"{contact.city}, {contact.state}" if contact.city and contact.state else contact.state or "USA"

    prompt = f"""Research the Better Business Bureau (BBB) rating and information for this business:

Company: {company_name}
Location: {location}

Return a JSON object with these fields (use null if unknown):
{{
    "bbb_rating": "letter grade (A+, A, A-, B+, B, B-, C+, C, C-, D+, D, D-, F)",
    "is_accredited": true or false,
    "years_in_business": number,
    "complaint_count": number of complaints filed,
    "customer_reviews": number of customer reviews,
    "customer_rating": average customer rating out of 5,
    "bbb_url": "URL to BBB profile if found"
}}

Only include factual information from BBB. Return ONLY the JSON object."""

    try:
        result = call_perplexity(prompt)
        parsed = parse_enrichment_response(result["content"])

        if parsed:
            bbb_score = convert_bbb_rating_to_score(parsed.get("bbb_rating"))

            return {
                "success": True,
                "source": "perplexity_bbb_research",
                "data": {
                    "bbb_rating": parsed.get("bbb_rating"),
                    "bbb_score": bbb_score,
                    "is_accredited": parsed.get("is_accredited"),
                    "years_in_business": parsed.get("years_in_business"),
                    "total_complaints": parsed.get("complaint_count"),
                    "customer_review_count": parsed.get("customer_reviews"),
                    "customer_rating": parsed.get("customer_rating"),
                    "bbb_url": parsed.get("bbb_url")
                }
            }
    except Exception as e:
        print(f"Perplexity BBB fallback failed: {e}")

    return None
