"""
USASpending.gov API Integration
Fetches federal government contract data for businesses
No API key required - public data
"""

import os
import json
import requests
from datetime import datetime, timedelta
from decimal import Decimal
import time

USA_SPENDING_BASE_URL = "https://api.usaspending.gov/api/v2"
RECIPIENT_SEARCH_URL = f"{USA_SPENDING_BASE_URL}/recipient/duns/"
AWARD_SEARCH_URL = f"{USA_SPENDING_BASE_URL}/search/spending_by_award/"
RECIPIENT_PROFILE_URL = f"{USA_SPENDING_BASE_URL}/recipient/"


def search_recipient_by_name(company_name, state=None):
    """Search for a recipient/contractor by name"""
    search_url = f"{USA_SPENDING_BASE_URL}/autocomplete/recipient/"

    payload = {
        "search_text": company_name,
        "limit": 10
    }

    response = requests.post(search_url, json=payload, timeout=30)
    response.raise_for_status()

    data = response.json()
    results = data.get("results", [])

    # Filter by state if provided
    if state and results:
        state_filtered = [r for r in results if state.upper() in (r.get("recipient_name", "") or "").upper()]
        if state_filtered:
            return state_filtered[0]

    return results[0] if results else None


def search_awards_by_recipient(recipient_name, fiscal_years=None, limit=50):
    """Search for contract awards by recipient name"""
    if fiscal_years is None:
        current_year = datetime.now().year
        fiscal_years = [current_year, current_year - 1, current_year - 2]

    payload = {
        "filters": {
            "recipient_search_text": [recipient_name],
            "time_period": [{"start_date": f"{fy-1}-10-01", "end_date": f"{fy}-09-30"} for fy in fiscal_years],
            "award_type_codes": ["A", "B", "C", "D"]  # Contract types
        },
        "fields": [
            "Award ID",
            "Recipient Name",
            "Award Amount",
            "Total Outlays",
            "Description",
            "Start Date",
            "End Date",
            "Awarding Agency",
            "Awarding Sub Agency",
            "Award Type",
            "Contract Award Type",
            "NAICS Code",
            "NAICS Description",
            "Place of Performance City",
            "Place of Performance State"
        ],
        "page": 1,
        "limit": limit,
        "sort": "Award Amount",
        "order": "desc"
    }

    response = requests.post(AWARD_SEARCH_URL, json=payload, timeout=60)
    response.raise_for_status()

    data = response.json()
    return data.get("results", [])


def get_recipient_profile(recipient_id):
    """Get detailed recipient profile including spending history"""
    url = f"{RECIPIENT_PROFILE_URL}{recipient_id}/"

    response = requests.get(url, timeout=30)
    if response.status_code == 404:
        return None
    response.raise_for_status()

    return response.json()


def parse_contract_awards(awards):
    """Parse USA Spending awards into structured format"""
    parsed = []

    for award in awards:
        # Parse dates
        start_date = None
        end_date = None
        if award.get("Start Date"):
            try:
                start_date = datetime.strptime(award["Start Date"], "%Y-%m-%d").date()
            except:
                pass
        if award.get("End Date"):
            try:
                end_date = datetime.strptime(award["End Date"], "%Y-%m-%d").date()
            except:
                pass

        # Parse amount
        amount = None
        if award.get("Award Amount"):
            try:
                amount = Decimal(str(award["Award Amount"]))
            except:
                pass

        parsed.append({
            "award_id": award.get("Award ID"),
            "recipient_name": award.get("Recipient Name"),
            "award_amount": float(amount) if amount else None,
            "total_outlays": award.get("Total Outlays"),
            "description": award.get("Description", "")[:1000] if award.get("Description") else None,
            "start_date": start_date,
            "end_date": end_date,
            "awarding_agency": award.get("Awarding Agency"),
            "awarding_sub_agency": award.get("Awarding Sub Agency"),
            "award_type": award.get("Award Type"),
            "contract_award_type": award.get("Contract Award Type"),
            "naics_code": award.get("NAICS Code"),
            "naics_description": award.get("NAICS Description"),
            "performance_city": award.get("Place of Performance City"),
            "performance_state": award.get("Place of Performance State")
        })

    return parsed


def calculate_contract_summary(contracts):
    """Calculate summary statistics for contracts"""
    if not contracts:
        return None

    total_value = sum(c.get("award_amount") or 0 for c in contracts)
    active_contracts = [c for c in contracts if c.get("end_date") and c["end_date"] >= datetime.now().date()]

    # Group by agency
    agencies = {}
    for c in contracts:
        agency = c.get("awarding_agency", "Unknown")
        if agency not in agencies:
            agencies[agency] = {"count": 0, "value": 0}
        agencies[agency]["count"] += 1
        agencies[agency]["value"] += c.get("award_amount") or 0

    return {
        "total_contracts": len(contracts),
        "total_value": round(total_value, 2),
        "active_contracts": len(active_contracts),
        "avg_contract_value": round(total_value / len(contracts), 2) if contracts else 0,
        "agencies": agencies,
        "largest_contract": max((c.get("award_amount") or 0) for c in contracts) if contracts else 0
    }


def enrich_contact_usa_spending(contact, db, fiscal_years=None):
    """Enrich a single contact with federal contract data"""
    from app.models import TriggerEvent

    try:
        company_name = contact.company_name or contact.dba_name
        if not company_name:
            return {
                "success": False,
                "contact_id": str(contact.id),
                "error": "No company name available"
            }

        # Search for awards
        awards = search_awards_by_recipient(company_name, fiscal_years, limit=20)

        if not awards:
            return {
                "success": True,
                "contact_id": str(contact.id),
                "company_name": company_name,
                "message": "No federal contracts found",
                "contracts_found": 0
            }

        # Parse awards
        parsed_awards = parse_contract_awards(awards)

        # Calculate summary
        summary = calculate_contract_summary(parsed_awards)

        # Store significant contracts as trigger events
        events_created = 0
        for award in parsed_awards[:10]:  # Store top 10 by value
            if not award["award_amount"] or award["award_amount"] < 10000:
                continue  # Skip very small contracts

            trigger_event = TriggerEvent(
                contact_id=contact.id,
                data_source="usaspending",
                event_type="government_contract",
                event_category="contract_award",
                event_date=award["start_date"],
                event_title=f"Federal Contract: {award['awarding_agency']}"[:500],
                event_description=award["description"],
                event_url=f"https://www.usaspending.gov/award/{award['award_id']}" if award["award_id"] else None,
                contract_value=Decimal(str(award["award_amount"])) if award["award_amount"] else None,
                contract_description=award["description"],
                financing_relevance_score=85,  # Government contracts are strong financing signals
                raw_event_data={
                    "award_id": award["award_id"],
                    "awarding_agency": award["awarding_agency"],
                    "awarding_sub_agency": award["awarding_sub_agency"],
                    "award_type": award["award_type"],
                    "naics_code": award["naics_code"],
                    "naics_description": award["naics_description"],
                    "performance_city": award["performance_city"],
                    "performance_state": award["performance_state"],
                    "start_date": award["start_date"].isoformat() if award["start_date"] else None,
                    "end_date": award["end_date"].isoformat() if award["end_date"] else None
                },
                data_retrieved_at=datetime.utcnow()
            )

            db.session.add(trigger_event)
            events_created += 1

        db.session.commit()

        return {
            "success": True,
            "contact_id": str(contact.id),
            "company_name": company_name,
            "contracts_found": len(parsed_awards),
            "events_created": events_created,
            "summary": summary,
            "contracts": parsed_awards[:5]  # Return top 5 for response
        }

    except Exception as e:
        db.session.rollback()
        return {
            "success": False,
            "contact_id": str(contact.id),
            "error": str(e)
        }


def enrich_batch_usa_spending(contacts, db, delay_between_calls=1.0):
    """Enrich a batch of contacts with federal contract data"""
    results = []
    successful = 0
    failed = 0
    total_contracts = 0

    for i, contact in enumerate(contacts):
        print(f"USASpending enrichment {i+1}/{len(contacts)}: {contact.company_name}")

        result = enrich_contact_usa_spending(contact, db)
        results.append(result)

        if result["success"]:
            successful += 1
            total_contracts += result.get("contracts_found", 0)
        else:
            failed += 1

        # Rate limiting to be respectful to the API
        if i < len(contacts) - 1:
            time.sleep(delay_between_calls)

    return {
        "source": "usaspending",
        "total_processed": len(contacts),
        "successful": successful,
        "failed": failed,
        "total_contracts_found": total_contracts,
        "results": results
    }


def get_government_contract_summary(contact_id, db):
    """Get a summary of government contracts for a contact"""
    from app.models import TriggerEvent

    events = TriggerEvent.query.filter(
        TriggerEvent.contact_id == contact_id,
        TriggerEvent.data_source == "usaspending"
    ).order_by(TriggerEvent.event_date.desc()).all()

    if not events:
        return None

    total_value = sum(float(e.contract_value or 0) for e in events)
    agencies = set(e.raw_event_data.get("awarding_agency") for e in events if e.raw_event_data)

    return {
        "total_contracts": len(events),
        "total_contract_value": round(total_value, 2),
        "unique_agencies": len(agencies),
        "agencies": list(agencies),
        "most_recent": events[0].event_date.isoformat() if events[0].event_date else None,
        "largest_contract": max(float(e.contract_value or 0) for e in events)
    }
