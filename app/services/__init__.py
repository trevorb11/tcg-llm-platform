# =============================================================================
# SERVICES PACKAGE
# =============================================================================
"""
AI-Powered Financing CRM Services

Available Services:
- enrichment: Contact data enrichment via Perplexity AI
- ghl_api: GoHighLevel API client with full endpoint coverage
- ghl_sync: Bi-directional sync and webhook handling
- ai_lead_scoring: AI-powered lead scoring and analysis
"""

from app.services.enrichment import enrich_contact, enrich_batch, get_enrichment_criteria

# Lazy imports for GHL and AI services to avoid circular imports
def get_ghl_client(*args, **kwargs):
    from app.services.ghl_api import get_ghl_client as _get_ghl_client
    return _get_ghl_client(*args, **kwargs)

def get_scoring_engine(*args, **kwargs):
    from app.services.ai_lead_scoring import get_scoring_engine as _get_scoring_engine
    return _get_scoring_engine(*args, **kwargs)

def get_lead_analyzer(*args, **kwargs):
    from app.services.ai_lead_scoring import get_lead_analyzer as _get_lead_analyzer
    return _get_lead_analyzer(*args, **kwargs)

def get_recommendation_engine(*args, **kwargs):
    from app.services.ai_lead_scoring import get_recommendation_engine as _get_recommendation_engine
    return _get_recommendation_engine(*args, **kwargs)

def get_webhook_handler(*args, **kwargs):
    from app.services.ghl_sync import get_webhook_handler as _get_webhook_handler
    return _get_webhook_handler(*args, **kwargs)

def get_sync_orchestrator(*args, **kwargs):
    from app.services.ghl_sync import get_sync_orchestrator as _get_sync_orchestrator
    return _get_sync_orchestrator(*args, **kwargs)

__all__ = [
    # Enrichment
    'enrich_contact',
    'enrich_batch',
    'get_enrichment_criteria',
    # GHL API
    'get_ghl_client',
    # AI Scoring
    'get_scoring_engine',
    'get_lead_analyzer',
    'get_recommendation_engine',
    # Sync
    'get_webhook_handler',
    'get_sync_orchestrator'
]
