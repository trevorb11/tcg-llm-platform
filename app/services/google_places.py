"""
Google Places API Integration
Fetches business ratings, reviews, and place details
"""

import os
import json
import requests
from datetime import datetime
from decimal import Decimal
import time

GOOGLE_PLACES_API_KEY = os.environ.get('GOOGLE_PLACES_API_KEY')
PLACES_SEARCH_URL = "https://maps.googleapis.com/maps/api/place/findplacefromtext/json"
PLACES_DETAILS_URL = "https://maps.googleapis.com/maps/api/place/details/json"


def search_place(company_name, city=None, state=None):
    """Search for a place by company name and location"""
    if not GOOGLE_PLACES_API_KEY:
        raise ValueError("GOOGLE_PLACES_API_KEY not configured")

    # Build search query with location context
    query = company_name
    if city and state:
        query = f"{company_name} {city} {state}"
    elif state:
        query = f"{company_name} {state}"

    params = {
        "input": query,
        "inputtype": "textquery",
        "fields": "place_id,name,formatted_address,business_status",
        "key": GOOGLE_PLACES_API_KEY
    }

    response = requests.get(PLACES_SEARCH_URL, params=params, timeout=30)
    response.raise_for_status()

    data = response.json()

    if data.get("status") == "OK" and data.get("candidates"):
        return data["candidates"][0]

    return None


def get_place_details(place_id):
    """Get detailed information about a place including ratings and reviews"""
    if not GOOGLE_PLACES_API_KEY:
        raise ValueError("GOOGLE_PLACES_API_KEY not configured")

    params = {
        "place_id": place_id,
        "fields": "name,formatted_address,formatted_phone_number,website,rating,user_ratings_total,reviews,opening_hours,price_level,types,business_status,url",
        "key": GOOGLE_PLACES_API_KEY
    }

    response = requests.get(PLACES_DETAILS_URL, params=params, timeout=30)
    response.raise_for_status()

    data = response.json()

    if data.get("status") == "OK":
        return data.get("result")

    return None


def parse_place_data(place_details):
    """Parse Google Places data into a structured format"""
    if not place_details:
        return None

    # Extract reviews summary
    reviews = place_details.get("reviews", [])
    review_summary = []
    for review in reviews[:5]:  # Keep top 5 reviews
        review_summary.append({
            "author": review.get("author_name"),
            "rating": review.get("rating"),
            "text": review.get("text", "")[:500],  # Truncate long reviews
            "time": review.get("relative_time_description"),
            "language": review.get("language", "en")
        })

    # Analyze review sentiment
    if reviews:
        avg_review_rating = sum(r.get("rating", 0) for r in reviews) / len(reviews)
    else:
        avg_review_rating = None

    return {
        "place_name": place_details.get("name"),
        "address": place_details.get("formatted_address"),
        "phone": place_details.get("formatted_phone_number"),
        "website": place_details.get("website"),
        "google_rating": place_details.get("rating"),
        "total_ratings": place_details.get("user_ratings_total"),
        "price_level": place_details.get("price_level"),
        "business_status": place_details.get("business_status"),
        "place_types": place_details.get("types", []),
        "google_maps_url": place_details.get("url"),
        "reviews": review_summary,
        "review_count": len(reviews),
        "avg_review_rating": round(avg_review_rating, 2) if avg_review_rating else None,
        "opening_hours": place_details.get("opening_hours", {}).get("weekday_text", [])
    }


def enrich_contact_google_places(contact, db):
    """Enrich a single contact with Google Places data"""
    from app.models import IndustryData

    try:
        company_name = contact.company_name or contact.dba_name
        if not company_name:
            return {
                "success": False,
                "contact_id": str(contact.id),
                "error": "No company name available"
            }

        # Search for the place
        place_result = search_place(company_name, contact.city, contact.state)

        if not place_result:
            return {
                "success": False,
                "contact_id": str(contact.id),
                "error": "Business not found on Google Places"
            }

        # Get detailed place information
        place_details = get_place_details(place_result["place_id"])

        if not place_details:
            return {
                "success": False,
                "contact_id": str(contact.id),
                "error": "Could not retrieve place details"
            }

        # Parse the data
        parsed_data = parse_place_data(place_details)

        # Store in IndustryData model
        industry_data = IndustryData(
            contact_id=contact.id,
            data_source="google_places",
            industry_category="general",
            google_rating=Decimal(str(parsed_data["google_rating"])) if parsed_data["google_rating"] else None,
            google_review_count=parsed_data["total_ratings"],
            raw_industry_data={
                "place_id": place_result["place_id"],
                "place_name": parsed_data["place_name"],
                "address": parsed_data["address"],
                "phone": parsed_data["phone"],
                "website": parsed_data["website"],
                "total_ratings": parsed_data["total_ratings"],
                "price_level": parsed_data["price_level"],
                "business_status": parsed_data["business_status"],
                "place_types": parsed_data["place_types"],
                "google_maps_url": parsed_data["google_maps_url"],
                "reviews": parsed_data["reviews"],
                "review_count": parsed_data["review_count"],
                "avg_review_rating": parsed_data["avg_review_rating"],
                "opening_hours": parsed_data["opening_hours"]
            },
            data_retrieved_at=datetime.utcnow()
        )

        db.session.add(industry_data)

        # Also update contact's website if we found one and contact doesn't have it
        if parsed_data["website"] and not contact.website:
            contact.website = parsed_data["website"]

        db.session.commit()

        return {
            "success": True,
            "contact_id": str(contact.id),
            "company_name": company_name,
            "data": parsed_data
        }

    except Exception as e:
        db.session.rollback()
        return {
            "success": False,
            "contact_id": str(contact.id),
            "error": str(e)
        }


def enrich_batch_google_places(contacts, db, delay_between_calls=0.5):
    """Enrich a batch of contacts with Google Places data"""
    results = []
    successful = 0
    failed = 0

    for i, contact in enumerate(contacts):
        print(f"Google Places enrichment {i+1}/{len(contacts)}: {contact.company_name}")

        result = enrich_contact_google_places(contact, db)
        results.append(result)

        if result["success"]:
            successful += 1
        else:
            failed += 1

        # Rate limiting
        if i < len(contacts) - 1:
            time.sleep(delay_between_calls)

    return {
        "source": "google_places",
        "total_processed": len(contacts),
        "successful": successful,
        "failed": failed,
        "results": results
    }
