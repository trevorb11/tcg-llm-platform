"""
NewsAPI Integration
Fetches news mentions for companies to identify trigger events
"""

import os
import json
import requests
from datetime import datetime, timedelta
from decimal import Decimal
import time

NEWS_API_KEY = os.environ.get('NEWS_API_KEY')
NEWS_API_URL = "https://newsapi.org/v2/everything"


def search_company_news(company_name, days_back=30, max_results=10):
    """Search for news articles mentioning a company"""
    if not NEWS_API_KEY:
        raise ValueError("NEWS_API_KEY not configured")

    # Calculate date range
    to_date = datetime.utcnow()
    from_date = to_date - timedelta(days=days_back)

    params = {
        "q": f'"{company_name}"',  # Exact phrase match
        "from": from_date.strftime("%Y-%m-%d"),
        "to": to_date.strftime("%Y-%m-%d"),
        "sortBy": "relevancy",
        "language": "en",
        "pageSize": max_results,
        "apiKey": NEWS_API_KEY
    }

    response = requests.get(NEWS_API_URL, params=params, timeout=30)
    response.raise_for_status()

    data = response.json()

    if data.get("status") == "ok":
        return data.get("articles", [])

    return []


def categorize_news_article(article):
    """Categorize news article based on content for financing relevance"""
    title = (article.get("title") or "").lower()
    description = (article.get("description") or "").lower()
    content = f"{title} {description}"

    # Define category keywords
    financing_keywords = ["funding", "investment", "loan", "financing", "capital", "raised", "series", "venture"]
    expansion_keywords = ["expansion", "expand", "growth", "new location", "opening", "hiring", "new facility"]
    acquisition_keywords = ["acquisition", "acquire", "merger", "buyout", "purchase"]
    leadership_keywords = ["ceo", "cfo", "appoints", "hires", "executive", "leadership", "president"]
    contract_keywords = ["contract", "deal", "partnership", "agreement", "awarded"]

    category = "general_news"
    financing_relevance = 0

    # Check for financing-related news
    if any(kw in content for kw in financing_keywords):
        category = "funding_news"
        financing_relevance = 90

    # Check for expansion signals
    elif any(kw in content for kw in expansion_keywords):
        category = "expansion_news"
        financing_relevance = 80

    # Check for M&A activity
    elif any(kw in content for kw in acquisition_keywords):
        category = "acquisition_news"
        financing_relevance = 70

    # Check for leadership changes
    elif any(kw in content for kw in leadership_keywords):
        category = "leadership_news"
        financing_relevance = 50

    # Check for contract wins
    elif any(kw in content for kw in contract_keywords):
        category = "contract_news"
        financing_relevance = 75

    return category, financing_relevance


def parse_news_articles(articles):
    """Parse NewsAPI articles into structured format"""
    parsed = []

    for article in articles:
        category, financing_relevance = categorize_news_article(article)

        # Parse published date
        published_at = None
        if article.get("publishedAt"):
            try:
                published_at = datetime.fromisoformat(article["publishedAt"].replace("Z", "+00:00"))
            except:
                pass

        parsed.append({
            "title": article.get("title", "")[:500],
            "description": article.get("description", "")[:1000] if article.get("description") else None,
            "source": article.get("source", {}).get("name"),
            "author": article.get("author"),
            "url": article.get("url"),
            "image_url": article.get("urlToImage"),
            "published_at": published_at,
            "category": category,
            "financing_relevance_score": financing_relevance
        })

    return parsed


def enrich_contact_news(contact, db, days_back=30, max_articles=5):
    """Enrich a single contact with news mentions"""
    from app.models import TriggerEvent

    try:
        company_name = contact.company_name or contact.dba_name
        if not company_name:
            return {
                "success": False,
                "contact_id": str(contact.id),
                "error": "No company name available"
            }

        # Search for news
        articles = search_company_news(company_name, days_back, max_articles)

        if not articles:
            return {
                "success": True,
                "contact_id": str(contact.id),
                "company_name": company_name,
                "message": "No news articles found",
                "articles_found": 0
            }

        # Parse articles
        parsed_articles = parse_news_articles(articles)

        # Store each article as a trigger event
        events_created = 0
        for article in parsed_articles:
            # Determine event type based on category
            event_type_map = {
                "funding_news": "funding_announcement",
                "expansion_news": "expansion_announced",
                "acquisition_news": "acquisition_activity",
                "leadership_news": "leadership_change",
                "contract_news": "contract_award",
                "general_news": "news_mention"
            }

            trigger_event = TriggerEvent(
                contact_id=contact.id,
                data_source="newsapi",
                event_type=event_type_map.get(article["category"], "news_mention"),
                event_category="news",
                event_date=article["published_at"].date() if article["published_at"] else None,
                event_title=article["title"],
                event_description=article["description"],
                event_url=article["url"],
                financing_relevance_score=article["financing_relevance_score"],
                raw_event_data={
                    "source": article["source"],
                    "author": article["author"],
                    "image_url": article["image_url"],
                    "category": article["category"],
                    "published_at": article["published_at"].isoformat() if article["published_at"] else None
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
            "articles_found": len(parsed_articles),
            "events_created": events_created,
            "articles": parsed_articles
        }

    except Exception as e:
        db.session.rollback()
        return {
            "success": False,
            "contact_id": str(contact.id),
            "error": str(e)
        }


def enrich_batch_news(contacts, db, days_back=30, delay_between_calls=1.0):
    """Enrich a batch of contacts with news mentions"""
    results = []
    successful = 0
    failed = 0
    total_articles = 0

    for i, contact in enumerate(contacts):
        print(f"News enrichment {i+1}/{len(contacts)}: {contact.company_name}")

        result = enrich_contact_news(contact, db, days_back)
        results.append(result)

        if result["success"]:
            successful += 1
            total_articles += result.get("articles_found", 0)
        else:
            failed += 1

        # Rate limiting - NewsAPI has limits on free tier
        if i < len(contacts) - 1:
            time.sleep(delay_between_calls)

    return {
        "source": "newsapi",
        "total_processed": len(contacts),
        "successful": successful,
        "failed": failed,
        "total_articles_found": total_articles,
        "results": results
    }


def get_news_summary(contact_id, db):
    """Get a summary of news mentions for a contact"""
    from app.models import TriggerEvent

    events = TriggerEvent.query.filter(
        TriggerEvent.contact_id == contact_id,
        TriggerEvent.data_source == "newsapi"
    ).order_by(TriggerEvent.event_date.desc()).all()

    if not events:
        return None

    categories = {}
    for event in events:
        cat = event.raw_event_data.get("category", "general") if event.raw_event_data else "general"
        categories[cat] = categories.get(cat, 0) + 1

    avg_relevance = sum(e.financing_relevance_score or 0 for e in events) / len(events)

    return {
        "total_mentions": len(events),
        "categories": categories,
        "avg_financing_relevance": round(avg_relevance, 1),
        "most_recent": events[0].event_date.isoformat() if events[0].event_date else None,
        "high_relevance_count": sum(1 for e in events if (e.financing_relevance_score or 0) >= 70)
    }
