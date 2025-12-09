import os
import json
import requests
from datetime import datetime
from decimal import Decimal
import time

PERPLEXITY_API_KEY = os.environ.get('PERPLEXITY_API_KEY')
PERPLEXITY_API_URL = "https://api.perplexity.ai/chat/completions"

def call_perplexity(prompt, system_prompt="Be precise and concise. Return only factual information with specific numbers when available."):
    """Call Perplexity API for web research"""
    if not PERPLEXITY_API_KEY:
        raise ValueError("PERPLEXITY_API_KEY not configured")
    
    headers = {
        "Authorization": f"Bearer {PERPLEXITY_API_KEY}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": "sonar",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.2,
        "top_p": 0.9,
        "return_images": False,
        "return_related_questions": False
    }
    
    response = requests.post(PERPLEXITY_API_URL, headers=headers, json=payload, timeout=60)
    response.raise_for_status()
    
    data = response.json()
    return {
        "content": data["choices"][0]["message"]["content"],
        "citations": data.get("citations", []),
        "usage": data.get("usage", {})
    }

def build_company_research_prompt(contact):
    """Build a research prompt for a specific contact"""
    company_name = contact.company_name or contact.dba_name or "Unknown Company"
    location = f"{contact.city}, {contact.state}" if contact.city and contact.state else (contact.state or "USA")
    industry = contact.industry or "business"
    
    prompt = f"""Research this business and provide factual information in JSON format:

Company: {company_name}
Location: {location}
Industry: {industry}
Website: {contact.website or 'Unknown'}

Return a JSON object with these fields (use null if unknown):
{{
    "legal_name": "official registered business name",
    "year_founded": year as integer,
    "employee_count": estimated number of employees as integer,
    "revenue_range": "estimated annual revenue range (e.g., '$1M-$5M')",
    "business_type": "LLC, Corporation, Sole Proprietorship, etc.",
    "primary_industry": "main industry category",
    "company_description": "brief 1-2 sentence description of what they do",
    "headquarters_city": "city name",
    "headquarters_state": "state abbreviation",
    "linkedin_url": "company LinkedIn URL if found",
    "is_active": true or false if business appears active,
    "recent_news": "any recent news or developments (null if none)",
    "financing_indicators": "any signs they may need financing (expansion, hiring, equipment purchases, etc.)"
}}

Only include factual information you can verify. Return ONLY the JSON object, no other text."""
    
    return prompt

def parse_enrichment_response(response_text):
    """Parse the JSON response from Perplexity"""
    try:
        start = response_text.find('{')
        end = response_text.rfind('}') + 1
        if start >= 0 and end > start:
            json_str = response_text[start:end]
            return json.loads(json_str)
    except json.JSONDecodeError:
        pass
    return None

def truncate_field(value, max_length):
    """Truncate a string value to fit database column constraints"""
    if value is None:
        return None
    if isinstance(value, str) and len(value) > max_length:
        return value[:max_length-3] + "..."
    return value

def enrich_contact(contact, db):
    """Enrich a single contact using Perplexity web research"""
    from app.models import Firmographic, EnrichmentJob
    
    try:
        prompt = build_company_research_prompt(contact)
        result = call_perplexity(prompt)
        
        parsed_data = parse_enrichment_response(result["content"])
        
        if parsed_data:
            firmographic = Firmographic(
                contact_id=contact.id,
                data_source="perplexity_web_research",
                legal_name=truncate_field(parsed_data.get("legal_name"), 200),
                year_founded=parsed_data.get("year_founded"),
                employee_count=parsed_data.get("employee_count"),
                revenue_range=truncate_field(parsed_data.get("revenue_range"), 50),
                primary_industry=truncate_field(parsed_data.get("primary_industry"), 100),
                ownership_type=truncate_field(parsed_data.get("business_type"), 50),
                linkedin_url=truncate_field(parsed_data.get("linkedin_url"), 255),
                headquarters_address={
                    "city": parsed_data.get("headquarters_city"),
                    "state": parsed_data.get("headquarters_state")
                } if parsed_data.get("headquarters_city") else None,
                data_retrieved_at=datetime.utcnow(),
                match_confidence=Decimal("0.75")
            )
            db.session.add(firmographic)
            
            contact.last_enriched_at = datetime.utcnow()
            contact.enrichment_status = 'complete'
            
            if parsed_data.get("primary_industry") and not contact.industry:
                contact.industry = parsed_data.get("primary_industry")
            
            db.session.commit()
            
            return {
                "success": True,
                "contact_id": str(contact.id),
                "company_name": contact.company_name,
                "data": parsed_data,
                "citations": result.get("citations", []),
                "tokens_used": result.get("usage", {}).get("total_tokens", 0)
            }
        else:
            contact.enrichment_status = 'failed'
            db.session.commit()
            return {
                "success": False,
                "contact_id": str(contact.id),
                "error": "Could not parse response"
            }
            
    except Exception as e:
        db.session.rollback()
        try:
            contact.enrichment_status = 'failed'
            db.session.commit()
        except:
            db.session.rollback()
        return {
            "success": False,
            "contact_id": str(contact.id),
            "error": str(e)
        }

def enrich_batch(contacts, db, delay_between_calls=1.0):
    """Enrich a batch of contacts with rate limiting"""
    results = []
    total_tokens = 0
    successful = 0
    failed = 0
    
    for i, contact in enumerate(contacts):
        print(f"Enriching {i+1}/{len(contacts)}: {contact.company_name}")
        
        result = enrich_contact(contact, db)
        results.append(result)
        
        if result["success"]:
            successful += 1
            total_tokens += result.get("tokens_used", 0)
        else:
            failed += 1
        
        if i < len(contacts) - 1:
            time.sleep(delay_between_calls)
    
    return {
        "total_processed": len(contacts),
        "successful": successful,
        "failed": failed,
        "total_tokens": total_tokens,
        "estimated_cost": round(total_tokens * 0.0002 / 1000, 4),
        "results": results
    }

def get_enrichment_criteria():
    """Return the default enrichment criteria"""
    return {
        "data_points": [
            "Legal business name and DBA",
            "Year founded / company age",
            "Employee count or range",
            "Estimated annual revenue",
            "Business type (LLC, Corp, etc.)",
            "Primary industry classification",
            "Company description",
            "LinkedIn and social media profiles",
            "Recent news and developments",
            "Financing need indicators"
        ],
        "sources_searched": [
            "LinkedIn company profiles",
            "State business registrations",
            "Business directories (BBB, Yelp, etc.)",
            "News articles and press releases",
            "Industry databases"
        ]
    }
