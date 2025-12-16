# =============================================================================
# ROUTES PACKAGE
# =============================================================================
"""
Flask Blueprints for the AI-Powered Financing CRM
"""

from app.routes.ghl_proxy import ghl_proxy
from app.routes.ai_leads import ai_leads

__all__ = ['ghl_proxy', 'ai_leads']
