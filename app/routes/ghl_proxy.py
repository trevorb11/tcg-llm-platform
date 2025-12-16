# =============================================================================
# GOHIGHLEVEL AI-POWERED PROXY ROUTES
# =============================================================================
"""
Comprehensive API endpoints for the AI-enabled GHL proxy interface.
Provides all GHL capabilities with AI enhancement for intelligent lead management.
"""

import os
from datetime import datetime, timedelta
from flask import Blueprint, jsonify, request, current_app
from functools import wraps

from app.models import db, Contact, Segment, Campaign, Firmographic

# Create Blueprint
ghl_proxy = Blueprint('ghl_proxy', __name__, url_prefix='/api/ghl')


# =============================================================================
# ERROR HANDLERS & DECORATORS
# =============================================================================

def handle_errors(f):
    """Decorator for consistent error handling"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except Exception as e:
            current_app.logger.error(f"API Error in {f.__name__}: {str(e)}")
            return jsonify({
                'error': str(e),
                'endpoint': f.__name__
            }), 500
    return decorated_function


def require_ghl_config(f):
    """Decorator to check GHL configuration"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not os.environ.get('GHL_API_KEY') and not os.environ.get('GHL_CLIENT_ID'):
            return jsonify({
                'error': 'GHL not configured. Set GHL_API_KEY or GHL_CLIENT_ID/GHL_CLIENT_SECRET'
            }), 400
        return f(*args, **kwargs)
    return decorated_function


def get_ghl_client():
    """Get configured GHL client"""
    from app.services.ghl_api import get_ghl_client
    return get_ghl_client(
        api_key=os.environ.get('GHL_API_KEY'),
        location_id=os.environ.get('GHL_LOCATION_ID')
    )


# =============================================================================
# CONFIGURATION & HEALTH ENDPOINTS
# =============================================================================

@ghl_proxy.route('/status', methods=['GET'])
@handle_errors
def ghl_status():
    """Check GHL integration status and configuration"""
    return jsonify({
        'status': 'operational',
        'configuration': {
            'api_key_configured': bool(os.environ.get('GHL_API_KEY')),
            'oauth_configured': bool(os.environ.get('GHL_CLIENT_ID')),
            'location_id_configured': bool(os.environ.get('GHL_LOCATION_ID')),
            'webhook_secret_configured': bool(os.environ.get('GHL_WEBHOOK_SECRET'))
        },
        'ai_services': {
            'perplexity': bool(os.environ.get('PERPLEXITY_API_KEY')),
            'anthropic': bool(os.environ.get('ANTHROPIC_API_KEY')),
            'openai': bool(os.environ.get('OPENAI_API_KEY'))
        },
        'endpoints_available': True
    })


@ghl_proxy.route('/oauth/authorize', methods=['GET'])
@handle_errors
def oauth_authorize():
    """Get OAuth authorization URL for GHL app installation"""
    from app.services.ghl_api import TokenManager

    redirect_uri = request.args.get('redirect_uri', request.host_url + 'api/ghl/oauth/callback')

    token_manager = TokenManager()
    auth_url = token_manager.get_authorization_url(redirect_uri)

    return jsonify({
        'authorization_url': auth_url,
        'redirect_uri': redirect_uri
    })


@ghl_proxy.route('/oauth/callback', methods=['GET'])
@handle_errors
def oauth_callback():
    """Handle OAuth callback from GHL"""
    from app.services.ghl_api import TokenManager

    code = request.args.get('code')
    if not code:
        return jsonify({'error': 'No authorization code provided'}), 400

    redirect_uri = request.host_url + 'api/ghl/oauth/callback'

    token_manager = TokenManager()
    tokens = token_manager.exchange_code_for_tokens(code, redirect_uri)

    return jsonify({
        'success': True,
        'location_id': tokens.get('locationId'),
        'message': 'OAuth authorization successful'
    })


# =============================================================================
# CONTACTS API - AI ENHANCED
# =============================================================================

@ghl_proxy.route('/contacts', methods=['GET'])
@handle_errors
@require_ghl_config
def get_ghl_contacts():
    """
    Get contacts from GHL with optional AI scoring
    Query params: limit, skip, query, include_scores
    """
    ghl = get_ghl_client()

    limit = request.args.get('limit', 100, type=int)
    skip = request.args.get('skip', 0, type=int)
    query = request.args.get('query', None)
    include_scores = request.args.get('include_scores', 'false').lower() == 'true'

    result = ghl.get_contacts(limit=limit, skip=skip, query=query)

    contacts = result.get('contacts', [])

    if include_scores and contacts:
        from app.services.ai_lead_scoring import get_scoring_engine
        scoring_engine = get_scoring_engine()

        for contact in contacts:
            try:
                score_result = scoring_engine.calculate_composite_score(contact)
                contact['ai_score'] = score_result
            except Exception as e:
                contact['ai_score'] = {'error': str(e)}

    return jsonify({
        'contacts': contacts,
        'total': result.get('total', len(contacts)),
        'meta': result.get('meta', {})
    })


@ghl_proxy.route('/contacts/<contact_id>', methods=['GET'])
@handle_errors
@require_ghl_config
def get_ghl_contact(contact_id):
    """Get single contact with full AI analysis"""
    ghl = get_ghl_client()

    contact = ghl.get_contact(contact_id)

    # Add AI analysis
    from app.services.ai_lead_scoring import get_lead_analyzer, get_scoring_engine

    analyzer = get_lead_analyzer()
    scoring_engine = get_scoring_engine()

    contact_data = contact.get('contact', contact)
    analysis = analyzer.analyze_lead(contact_data)
    score = scoring_engine.calculate_composite_score(contact_data)

    return jsonify({
        'contact': contact_data,
        'ai_analysis': analysis,
        'ai_score': score
    })


@ghl_proxy.route('/contacts', methods=['POST'])
@handle_errors
@require_ghl_config
def create_ghl_contact():
    """Create a new contact in GHL"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.create_contact(data)

    return jsonify({
        'success': True,
        'contact': result.get('contact')
    }), 201


@ghl_proxy.route('/contacts/<contact_id>', methods=['PUT'])
@handle_errors
@require_ghl_config
def update_ghl_contact(contact_id):
    """Update an existing contact in GHL"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.update_contact(contact_id, data)

    return jsonify({
        'success': True,
        'contact': result.get('contact')
    })


@ghl_proxy.route('/contacts/<contact_id>', methods=['DELETE'])
@handle_errors
@require_ghl_config
def delete_ghl_contact(contact_id):
    """Delete a contact from GHL"""
    ghl = get_ghl_client()

    ghl.delete_contact(contact_id)

    return jsonify({'success': True, 'message': 'Contact deleted'})


@ghl_proxy.route('/contacts/upsert', methods=['POST'])
@handle_errors
@require_ghl_config
def upsert_ghl_contact():
    """Create or update contact based on email/phone"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.upsert_contact(data)

    return jsonify({
        'success': True,
        'contact': result.get('contact'),
        'action': 'created' if result.get('new') else 'updated'
    })


@ghl_proxy.route('/contacts/search', methods=['POST'])
@handle_errors
@require_ghl_config
def search_ghl_contacts():
    """Advanced contact search with filters"""
    ghl = get_ghl_client()
    filters = request.get_json()

    result = ghl.search_contacts(filters)

    return jsonify(result)


@ghl_proxy.route('/contacts/<contact_id>/tags', methods=['POST'])
@handle_errors
@require_ghl_config
def add_contact_tags(contact_id):
    """Add tags to a contact"""
    ghl = get_ghl_client()
    data = request.get_json()
    tags = data.get('tags', [])

    result = ghl.add_contact_tags(contact_id, tags)

    return jsonify({'success': True, 'result': result})


@ghl_proxy.route('/contacts/<contact_id>/tags/<tag>', methods=['DELETE'])
@handle_errors
@require_ghl_config
def remove_contact_tag(contact_id, tag):
    """Remove a tag from contact"""
    ghl = get_ghl_client()

    result = ghl.remove_contact_tag(contact_id, tag)

    return jsonify({'success': True, 'result': result})


@ghl_proxy.route('/contacts/<contact_id>/notes', methods=['GET'])
@handle_errors
@require_ghl_config
def get_contact_notes(contact_id):
    """Get notes for a contact"""
    ghl = get_ghl_client()

    result = ghl.get_contact_notes(contact_id)

    return jsonify(result)


@ghl_proxy.route('/contacts/<contact_id>/notes', methods=['POST'])
@handle_errors
@require_ghl_config
def add_contact_note(contact_id):
    """Add a note to a contact"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.add_contact_note(
        contact_id,
        data.get('body'),
        data.get('userId')
    )

    return jsonify({'success': True, 'note': result})


@ghl_proxy.route('/contacts/<contact_id>/tasks', methods=['GET'])
@handle_errors
@require_ghl_config
def get_contact_tasks(contact_id):
    """Get tasks for a contact"""
    ghl = get_ghl_client()

    result = ghl.get_contact_tasks(contact_id)

    return jsonify(result)


@ghl_proxy.route('/contacts/<contact_id>/tasks', methods=['POST'])
@handle_errors
@require_ghl_config
def add_contact_task(contact_id):
    """Add a task to a contact"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.add_contact_task(
        contact_id,
        data.get('title'),
        data.get('dueDate'),
        data.get('description'),
        data.get('assignedTo')
    )

    return jsonify({'success': True, 'task': result})


@ghl_proxy.route('/contacts/<contact_id>/workflow/<workflow_id>', methods=['POST'])
@handle_errors
@require_ghl_config
def add_contact_to_workflow(contact_id, workflow_id):
    """Add contact to a workflow"""
    ghl = get_ghl_client()

    result = ghl.add_contact_to_workflow(contact_id, workflow_id)

    return jsonify({'success': True, 'result': result})


@ghl_proxy.route('/contacts/<contact_id>/campaign/<campaign_id>', methods=['POST'])
@handle_errors
@require_ghl_config
def add_contact_to_campaign(contact_id, campaign_id):
    """Add contact to a campaign"""
    ghl = get_ghl_client()

    result = ghl.add_contact_to_campaign(contact_id, campaign_id)

    return jsonify({'success': True, 'result': result})


# =============================================================================
# CONVERSATIONS API - AI ENHANCED
# =============================================================================

@ghl_proxy.route('/conversations', methods=['GET'])
@handle_errors
@require_ghl_config
def get_conversations():
    """Get conversations with optional filtering"""
    ghl = get_ghl_client()

    contact_id = request.args.get('contactId')
    limit = request.args.get('limit', 20, type=int)

    result = ghl.get_conversations(contact_id=contact_id, limit=limit)

    return jsonify(result)


@ghl_proxy.route('/conversations/<conversation_id>', methods=['GET'])
@handle_errors
@require_ghl_config
def get_conversation(conversation_id):
    """Get single conversation with messages and AI analysis"""
    ghl = get_ghl_client()

    conversation = ghl.get_conversation(conversation_id)
    messages = ghl.get_messages(conversation_id)

    # Add AI conversation analysis
    from app.services.ai_lead_scoring import ConversationAnalyzer

    analyzer = ConversationAnalyzer()
    analysis = analyzer.analyze_conversation(messages.get('messages', []))

    return jsonify({
        'conversation': conversation,
        'messages': messages.get('messages', []),
        'ai_analysis': analysis
    })


@ghl_proxy.route('/conversations/<conversation_id>/messages', methods=['GET'])
@handle_errors
@require_ghl_config
def get_conversation_messages(conversation_id):
    """Get messages in a conversation"""
    ghl = get_ghl_client()

    limit = request.args.get('limit', 50, type=int)

    result = ghl.get_messages(conversation_id, limit=limit)

    return jsonify(result)


@ghl_proxy.route('/conversations/<conversation_id>/messages', methods=['POST'])
@handle_errors
@require_ghl_config
def send_message(conversation_id):
    """Send a message in a conversation"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.send_message(
        conversation_id,
        data.get('type', 'SMS'),
        data.get('message'),
        data.get('attachments')
    )

    return jsonify({'success': True, 'result': result})


@ghl_proxy.route('/messages/sms', methods=['POST'])
@handle_errors
@require_ghl_config
def send_sms():
    """Send SMS to a contact"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.send_sms(
        data.get('contactId'),
        data.get('message'),
        data.get('fromNumber')
    )

    return jsonify({'success': True, 'result': result})


@ghl_proxy.route('/messages/email', methods=['POST'])
@handle_errors
@require_ghl_config
def send_email():
    """Send email to a contact"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.send_email(
        data.get('contactId'),
        data.get('subject'),
        data.get('body'),
        data.get('html'),
        data.get('fromEmail'),
        data.get('fromName'),
        data.get('attachments')
    )

    return jsonify({'success': True, 'result': result})


# =============================================================================
# OPPORTUNITIES API
# =============================================================================

@ghl_proxy.route('/opportunities', methods=['GET'])
@handle_errors
@require_ghl_config
def get_opportunities():
    """Get opportunities with filters"""
    ghl = get_ghl_client()

    pipeline_id = request.args.get('pipelineId')
    contact_id = request.args.get('contactId')
    status = request.args.get('status')
    limit = request.args.get('limit', 20, type=int)

    result = ghl.get_opportunities(
        pipeline_id=pipeline_id,
        contact_id=contact_id,
        status=status,
        limit=limit
    )

    return jsonify(result)


@ghl_proxy.route('/opportunities/<opportunity_id>', methods=['GET'])
@handle_errors
@require_ghl_config
def get_opportunity(opportunity_id):
    """Get single opportunity"""
    ghl = get_ghl_client()

    result = ghl.get_opportunity(opportunity_id)

    return jsonify(result)


@ghl_proxy.route('/opportunities', methods=['POST'])
@handle_errors
@require_ghl_config
def create_opportunity():
    """Create a new opportunity"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.create_opportunity(
        data.get('pipelineId'),
        data.get('stageId'),
        data.get('contactId'),
        data.get('name'),
        data.get('monetaryValue'),
        data.get('status', 'open')
    )

    return jsonify({'success': True, 'opportunity': result}), 201


@ghl_proxy.route('/opportunities/<opportunity_id>', methods=['PUT'])
@handle_errors
@require_ghl_config
def update_opportunity(opportunity_id):
    """Update an opportunity"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.update_opportunity(opportunity_id, data)

    return jsonify({'success': True, 'opportunity': result})


@ghl_proxy.route('/opportunities/<opportunity_id>/status', methods=['PUT'])
@handle_errors
@require_ghl_config
def update_opportunity_status(opportunity_id):
    """Update opportunity status"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.update_opportunity_status(opportunity_id, data.get('status'))

    return jsonify({'success': True, 'result': result})


@ghl_proxy.route('/pipelines', methods=['GET'])
@handle_errors
@require_ghl_config
def get_pipelines():
    """Get all pipelines"""
    ghl = get_ghl_client()

    result = ghl.get_pipelines()

    return jsonify(result)


# =============================================================================
# CALENDARS & APPOINTMENTS API
# =============================================================================

@ghl_proxy.route('/calendars', methods=['GET'])
@handle_errors
@require_ghl_config
def get_calendars():
    """Get all calendars"""
    ghl = get_ghl_client()

    result = ghl.get_calendars()

    return jsonify(result)


@ghl_proxy.route('/calendars/<calendar_id>/free-slots', methods=['GET'])
@handle_errors
@require_ghl_config
def get_calendar_free_slots(calendar_id):
    """Get available time slots"""
    ghl = get_ghl_client()

    start_date = request.args.get('startDate')
    end_date = request.args.get('endDate')
    timezone = request.args.get('timezone', 'America/New_York')

    result = ghl.get_calendar_free_slots(calendar_id, start_date, end_date, timezone)

    return jsonify(result)


@ghl_proxy.route('/appointments', methods=['GET'])
@handle_errors
@require_ghl_config
def get_appointments():
    """Get appointments"""
    ghl = get_ghl_client()

    calendar_id = request.args.get('calendarId')
    contact_id = request.args.get('contactId')
    start_date = request.args.get('startDate')
    end_date = request.args.get('endDate')

    result = ghl.get_appointments(
        calendar_id=calendar_id,
        contact_id=contact_id,
        start_date=start_date,
        end_date=end_date
    )

    return jsonify(result)


@ghl_proxy.route('/appointments', methods=['POST'])
@handle_errors
@require_ghl_config
def create_appointment():
    """Create a new appointment"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.create_appointment(
        data.get('calendarId'),
        data.get('contactId'),
        data.get('startTime'),
        data.get('endTime'),
        data.get('title')
    )

    return jsonify({'success': True, 'appointment': result}), 201


@ghl_proxy.route('/appointments/<event_id>', methods=['PUT'])
@handle_errors
@require_ghl_config
def update_appointment(event_id):
    """Update an appointment"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.update_appointment(event_id, data)

    return jsonify({'success': True, 'appointment': result})


@ghl_proxy.route('/appointments/<event_id>', methods=['DELETE'])
@handle_errors
@require_ghl_config
def delete_appointment(event_id):
    """Delete an appointment"""
    ghl = get_ghl_client()

    ghl.delete_appointment(event_id)

    return jsonify({'success': True, 'message': 'Appointment deleted'})


# =============================================================================
# CAMPAIGNS & WORKFLOWS API
# =============================================================================

@ghl_proxy.route('/campaigns', methods=['GET'])
@handle_errors
@require_ghl_config
def get_ghl_campaigns():
    """Get campaigns"""
    ghl = get_ghl_client()

    result = ghl.get_campaigns()

    return jsonify(result)


@ghl_proxy.route('/workflows', methods=['GET'])
@handle_errors
@require_ghl_config
def get_workflows():
    """Get all workflows"""
    ghl = get_ghl_client()

    result = ghl.get_workflows()

    return jsonify(result)


# =============================================================================
# FORMS & SURVEYS API
# =============================================================================

@ghl_proxy.route('/forms', methods=['GET'])
@handle_errors
@require_ghl_config
def get_forms():
    """Get forms"""
    ghl = get_ghl_client()

    result = ghl.get_forms()

    return jsonify(result)


@ghl_proxy.route('/forms/<form_id>/submissions', methods=['GET'])
@handle_errors
@require_ghl_config
def get_form_submissions(form_id):
    """Get form submissions"""
    ghl = get_ghl_client()

    result = ghl.get_form_submissions(form_id)

    return jsonify(result)


@ghl_proxy.route('/surveys', methods=['GET'])
@handle_errors
@require_ghl_config
def get_surveys():
    """Get surveys"""
    ghl = get_ghl_client()

    result = ghl.get_surveys()

    return jsonify(result)


# =============================================================================
# LOCATIONS & USERS API
# =============================================================================

@ghl_proxy.route('/locations', methods=['GET'])
@handle_errors
@require_ghl_config
def get_locations():
    """Get all locations"""
    ghl = get_ghl_client()

    result = ghl.get_locations()

    return jsonify(result)


@ghl_proxy.route('/locations/<location_id>', methods=['GET'])
@handle_errors
@require_ghl_config
def get_location(location_id):
    """Get a specific location"""
    ghl = get_ghl_client()

    result = ghl.get_location(location_id)

    return jsonify(result)


@ghl_proxy.route('/locations/<location_id>/tags', methods=['GET'])
@handle_errors
@require_ghl_config
def get_location_tags(location_id):
    """Get tags for a location"""
    ghl = get_ghl_client()

    result = ghl.get_location_tags(location_id)

    return jsonify(result)


@ghl_proxy.route('/locations/<location_id>/tags', methods=['POST'])
@handle_errors
@require_ghl_config
def create_location_tag(location_id):
    """Create a tag for a location"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.create_location_tag(location_id, data.get('name'))

    return jsonify({'success': True, 'tag': result})


@ghl_proxy.route('/locations/<location_id>/custom-fields', methods=['GET'])
@handle_errors
@require_ghl_config
def get_custom_fields(location_id):
    """Get custom fields for a location"""
    ghl = get_ghl_client()

    result = ghl.get_custom_fields(location_id)

    return jsonify(result)


@ghl_proxy.route('/users', methods=['GET'])
@handle_errors
@require_ghl_config
def get_ghl_users():
    """Get users"""
    ghl = get_ghl_client()

    result = ghl.get_users()

    return jsonify(result)


# =============================================================================
# WEBHOOK ENDPOINT
# =============================================================================

@ghl_proxy.route('/webhooks', methods=['POST'])
@handle_errors
def handle_webhook():
    """Process incoming GHL webhooks"""
    from app.services.ghl_sync import get_webhook_handler

    # Get webhook data
    payload = request.get_json()
    event_type = payload.get('type', payload.get('event'))

    # Verify signature if configured
    webhook_handler = get_webhook_handler()
    signature = request.headers.get('X-GHL-Signature', '')

    if signature:
        if not webhook_handler.verify_signature(request.data, signature):
            return jsonify({'error': 'Invalid webhook signature'}), 401

    # Process the webhook
    result = webhook_handler.process_webhook(event_type, payload)

    return jsonify(result)


# =============================================================================
# SYNC ENDPOINTS
# =============================================================================

@ghl_proxy.route('/sync/contacts/to-ghl', methods=['POST'])
@handle_errors
@require_ghl_config
def sync_contacts_to_ghl():
    """Sync local contacts to GHL"""
    from app.services.ghl_sync import ContactSyncService

    ghl = get_ghl_client()
    sync_service = ContactSyncService(db.session, ghl)

    data = request.get_json() or {}
    limit = data.get('limit', 100)

    contacts = Contact.query.filter(
        Contact.is_deleted == False,
        Contact.ghl_contact_id.is_(None)
    ).limit(limit).all()

    result = sync_service.bulk_sync_to_ghl(contacts)

    return jsonify(result)


@ghl_proxy.route('/sync/contacts/from-ghl', methods=['POST'])
@handle_errors
@require_ghl_config
def sync_contacts_from_ghl():
    """Pull contacts from GHL to local database"""
    from app.services.ghl_sync import ContactSyncService

    ghl = get_ghl_client()
    sync_service = ContactSyncService(db.session, ghl)

    data = request.get_json() or {}
    location_id = data.get('locationId', os.environ.get('GHL_LOCATION_ID'))

    result = sync_service.bulk_sync_from_ghl(location_id)

    return jsonify(result)


@ghl_proxy.route('/sync/full', methods=['POST'])
@handle_errors
@require_ghl_config
def full_sync():
    """Perform full bi-directional sync"""
    from app.services.ghl_sync import get_sync_orchestrator

    ghl = get_ghl_client()
    orchestrator = get_sync_orchestrator(db.session, ghl)

    data = request.get_json() or {}
    direction = data.get('direction', 'both')
    location_id = data.get('locationId', os.environ.get('GHL_LOCATION_ID'))

    result = orchestrator.full_sync(location_id, direction)

    return jsonify(result)


@ghl_proxy.route('/sync/tags/<segment_id>', methods=['POST'])
@handle_errors
@require_ghl_config
def sync_segment_tags(segment_id):
    """Sync segment to GHL tags"""
    from app.services.ghl_sync import TagSyncService

    ghl = get_ghl_client()
    tag_sync = TagSyncService(db.session, ghl)

    segment = Segment.query.get(segment_id)
    if not segment:
        return jsonify({'error': 'Segment not found'}), 404

    location_id = request.args.get('locationId', os.environ.get('GHL_LOCATION_ID'))

    result = tag_sync.sync_segment_to_ghl_tag(segment, location_id)

    return jsonify(result)


# =============================================================================
# BULK OPERATIONS
# =============================================================================

@ghl_proxy.route('/bulk/contacts', methods=['POST'])
@handle_errors
@require_ghl_config
def bulk_upsert_contacts():
    """Bulk create or update contacts"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.bulk_upsert_contacts(data.get('contacts', []))

    return jsonify(result)


@ghl_proxy.route('/bulk/tags', methods=['POST'])
@handle_errors
@require_ghl_config
def bulk_add_tags():
    """Add tags to multiple contacts"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.bulk_add_tags(
        data.get('contactIds', []),
        data.get('tags', [])
    )

    return jsonify({'success': True, 'result': result})


@ghl_proxy.route('/bulk/tags', methods=['DELETE'])
@handle_errors
@require_ghl_config
def bulk_remove_tags():
    """Remove tags from multiple contacts"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.bulk_remove_tags(
        data.get('contactIds', []),
        data.get('tags', [])
    )

    return jsonify({'success': True, 'result': result})


@ghl_proxy.route('/bulk/campaign/<campaign_id>', methods=['POST'])
@handle_errors
@require_ghl_config
def bulk_add_to_campaign(campaign_id):
    """Add multiple contacts to a campaign"""
    ghl = get_ghl_client()
    data = request.get_json()

    result = ghl.bulk_add_to_campaign(
        data.get('contactIds', []),
        campaign_id
    )

    return jsonify({'success': True, 'result': result})
