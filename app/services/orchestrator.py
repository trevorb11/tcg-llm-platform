"""
Multi-Source Enrichment Orchestrator
Coordinates enrichment from multiple data sources in optimal sequence
"""

import os
import time
from datetime import datetime


def enrich_contact_all_sources(contact, db, sources=None, delay_between_sources=1.0):
    """
    Enrich a single contact from all available sources.

    Sources are run in optimal order:
    1. Perplexity (web research) - firmographics
    2. Google Places - ratings/reviews
    3. NewsAPI - news mentions
    4. USASpending - government contracts
    5. BBB - business ratings

    Args:
        contact: Contact model instance
        db: Database session
        sources: List of sources to use, or None for all configured
        delay_between_sources: Delay in seconds between API calls

    Returns:
        dict with results from each source
    """
    results = {
        'contact_id': str(contact.id),
        'company_name': contact.company_name,
        'sources_attempted': [],
        'sources_successful': [],
        'sources_failed': [],
        'data': {},
        'started_at': datetime.utcnow().isoformat(),
        'completed_at': None
    }

    # Define available sources and their requirements
    available_sources = {
        'perplexity': {
            'name': 'Perplexity Web Research',
            'env_key': 'PERPLEXITY_API_KEY',
            'function': '_enrich_perplexity'
        },
        'google_places': {
            'name': 'Google Places',
            'env_key': 'GOOGLE_PLACES_API_KEY',
            'function': '_enrich_google_places'
        },
        'newsapi': {
            'name': 'NewsAPI',
            'env_key': 'NEWS_API_KEY',
            'function': '_enrich_newsapi'
        },
        'usaspending': {
            'name': 'USASpending.gov',
            'env_key': None,  # No API key required
            'function': '_enrich_usaspending'
        },
        'bbb': {
            'name': 'Better Business Bureau',
            'env_key': None,  # No API key required
            'function': '_enrich_bbb'
        }
    }

    # Determine which sources to use
    if sources is None:
        sources = list(available_sources.keys())

    # Filter to only configured sources
    configured_sources = []
    for source_key in sources:
        if source_key not in available_sources:
            continue
        source = available_sources[source_key]
        if source['env_key'] is None or os.environ.get(source['env_key']):
            configured_sources.append(source_key)

    # Run each source
    for i, source_key in enumerate(configured_sources):
        source = available_sources[source_key]
        results['sources_attempted'].append(source_key)

        try:
            print(f"  [{i+1}/{len(configured_sources)}] Running {source['name']}...")

            # Call the appropriate enrichment function
            if source_key == 'perplexity':
                source_result = _enrich_perplexity(contact, db)
            elif source_key == 'google_places':
                source_result = _enrich_google_places(contact, db)
            elif source_key == 'newsapi':
                source_result = _enrich_newsapi(contact, db)
            elif source_key == 'usaspending':
                source_result = _enrich_usaspending(contact, db)
            elif source_key == 'bbb':
                source_result = _enrich_bbb(contact, db)
            else:
                source_result = {'success': False, 'error': 'Unknown source'}

            results['data'][source_key] = source_result

            if source_result.get('success'):
                results['sources_successful'].append(source_key)
            else:
                results['sources_failed'].append(source_key)

        except Exception as e:
            results['sources_failed'].append(source_key)
            results['data'][source_key] = {'success': False, 'error': str(e)}

        # Delay between sources (except for last one)
        if i < len(configured_sources) - 1:
            time.sleep(delay_between_sources)

    # Update contact enrichment status
    if results['sources_successful']:
        if len(results['sources_failed']) == 0:
            contact.enrichment_status = 'complete'
        else:
            contact.enrichment_status = 'partial'
    elif results['sources_attempted']:
        contact.enrichment_status = 'failed'

    contact.last_enriched_at = datetime.utcnow()

    try:
        db.session.commit()
    except:
        db.session.rollback()

    results['completed_at'] = datetime.utcnow().isoformat()
    results['success'] = len(results['sources_successful']) > 0

    return results


def _enrich_perplexity(contact, db):
    """Run Perplexity enrichment"""
    from app.services.enrichment import enrich_contact
    return enrich_contact(contact, db)


def _enrich_google_places(contact, db):
    """Run Google Places enrichment"""
    from app.services.google_places import enrich_contact_google_places
    return enrich_contact_google_places(contact, db)


def _enrich_newsapi(contact, db):
    """Run NewsAPI enrichment"""
    from app.services.news_api import enrich_contact_news
    return enrich_contact_news(contact, db, days_back=30, max_articles=5)


def _enrich_usaspending(contact, db):
    """Run USASpending enrichment"""
    from app.services.usa_spending import enrich_contact_usa_spending
    return enrich_contact_usa_spending(contact, db)


def _enrich_bbb(contact, db):
    """Run BBB enrichment"""
    from app.services.bbb import enrich_contact_bbb
    return enrich_contact_bbb(contact, db)


def enrich_batch_all_sources(contacts, db, sources=None, delay_between_contacts=2.0):
    """
    Enrich a batch of contacts from all available sources.

    Args:
        contacts: List of Contact model instances
        db: Database session
        sources: List of sources to use, or None for all configured
        delay_between_contacts: Delay in seconds between contacts

    Returns:
        dict with summary and per-contact results
    """
    results = {
        'total_contacts': len(contacts),
        'successful': 0,
        'partial': 0,
        'failed': 0,
        'started_at': datetime.utcnow().isoformat(),
        'completed_at': None,
        'contact_results': []
    }

    for i, contact in enumerate(contacts):
        print(f"Enriching contact {i+1}/{len(contacts)}: {contact.company_name}")

        contact_result = enrich_contact_all_sources(contact, db, sources)
        results['contact_results'].append(contact_result)

        if contact_result.get('success'):
            if len(contact_result.get('sources_failed', [])) == 0:
                results['successful'] += 1
            else:
                results['partial'] += 1
        else:
            results['failed'] += 1

        # Delay between contacts
        if i < len(contacts) - 1:
            time.sleep(delay_between_contacts)

    results['completed_at'] = datetime.utcnow().isoformat()

    return results


def calculate_scores_after_enrichment(contact, db):
    """
    Calculate health scores after enrichment completes.
    Should be called after enrich_contact_all_sources.
    """
    from app.services.scoring import calculate_health_score
    return calculate_health_score(contact, db)


def full_enrichment_pipeline(contact, db, sources=None):
    """
    Run the full enrichment pipeline: enrich from all sources, then score.

    Args:
        contact: Contact model instance
        db: Database session
        sources: List of sources to use, or None for all configured

    Returns:
        dict with enrichment results and final score
    """
    # Step 1: Enrich from all sources
    enrichment_result = enrich_contact_all_sources(contact, db, sources)

    # Step 2: Calculate score based on all enriched data
    scoring_result = calculate_scores_after_enrichment(contact, db)

    return {
        'contact_id': str(contact.id),
        'company_name': contact.company_name,
        'enrichment': enrichment_result,
        'scoring': scoring_result,
        'final_score': scoring_result.get('final_score'),
        'health_grade': scoring_result.get('health_grade')
    }


def get_enrichment_source_status():
    """Get status of all enrichment sources"""
    sources = {
        'perplexity': {
            'name': 'Perplexity Web Research',
            'configured': bool(os.environ.get('PERPLEXITY_API_KEY')),
            'required_env': 'PERPLEXITY_API_KEY',
            'data_types': ['firmographics', 'company_info']
        },
        'google_places': {
            'name': 'Google Places',
            'configured': bool(os.environ.get('GOOGLE_PLACES_API_KEY')),
            'required_env': 'GOOGLE_PLACES_API_KEY',
            'data_types': ['ratings', 'reviews']
        },
        'newsapi': {
            'name': 'NewsAPI',
            'configured': bool(os.environ.get('NEWS_API_KEY')),
            'required_env': 'NEWS_API_KEY',
            'data_types': ['news_mentions', 'trigger_events']
        },
        'usaspending': {
            'name': 'USASpending.gov',
            'configured': True,
            'required_env': None,
            'data_types': ['government_contracts']
        },
        'bbb': {
            'name': 'Better Business Bureau',
            'configured': True,
            'required_env': None,
            'data_types': ['bbb_rating', 'complaints']
        }
    }

    configured_count = sum(1 for s in sources.values() if s['configured'])

    return {
        'sources': sources,
        'total_sources': len(sources),
        'configured_count': configured_count,
        'all_configured': configured_count == len(sources)
    }
