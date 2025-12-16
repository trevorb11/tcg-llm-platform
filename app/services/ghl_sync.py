# =============================================================================
# GOHIGHLEVEL SYNC SERVICE - BI-DIRECTIONAL DATA SYNCHRONIZATION
# =============================================================================
"""
Handles bi-directional synchronization between local database and GoHighLevel,
including webhook processing for real-time updates.
"""

import os
import json
import hmac
import hashlib
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Callable
from functools import wraps
import logging
import threading
import queue

logger = logging.getLogger(__name__)

# =============================================================================
# WEBHOOK CONFIGURATION
# =============================================================================

GHL_WEBHOOK_SECRET = os.environ.get('GHL_WEBHOOK_SECRET', '')

# Event types we handle
SUPPORTED_EVENTS = {
    'contact': [
        'ContactCreate',
        'ContactUpdate',
        'ContactDelete',
        'ContactDndUpdate',
        'ContactTagUpdate'
    ],
    'conversation': [
        'ConversationUnreadUpdate',
        'InboundMessage',
        'OutboundMessage',
        'ConversationProviderOutboundMessage'
    ],
    'opportunity': [
        'OpportunityCreate',
        'OpportunityUpdate',
        'OpportunityDelete',
        'OpportunityStageUpdate',
        'OpportunityStatusUpdate',
        'OpportunityMonetaryValueUpdate',
        'OpportunityAssignedToUpdate'
    ],
    'appointment': [
        'AppointmentCreate',
        'AppointmentUpdate',
        'AppointmentDelete',
        'AppointmentStatusUpdate'
    ],
    'task': [
        'TaskCreate',
        'TaskComplete',
        'TaskDelete'
    ],
    'note': [
        'NoteCreate',
        'NoteUpdate',
        'NoteDelete'
    ],
    'form': [
        'FormSubmission'
    ],
    'survey': [
        'SurveySubmission'
    ]
}


# =============================================================================
# WEBHOOK HANDLER
# =============================================================================

class WebhookHandler:
    """
    Processes incoming GHL webhooks and triggers appropriate actions
    """

    def __init__(self):
        self.handlers: Dict[str, List[Callable]] = {}
        self.event_queue = queue.Queue()
        self._processing_thread = None

    def verify_signature(self, payload: bytes, signature: str) -> bool:
        """Verify webhook signature for security"""
        if not GHL_WEBHOOK_SECRET:
            logger.warning("GHL_WEBHOOK_SECRET not configured - skipping signature verification")
            return True

        expected_signature = hmac.new(
            GHL_WEBHOOK_SECRET.encode(),
            payload,
            hashlib.sha256
        ).hexdigest()

        return hmac.compare_digest(signature, expected_signature)

    def register_handler(self, event_type: str, handler: Callable):
        """Register a handler for a specific event type"""
        if event_type not in self.handlers:
            self.handlers[event_type] = []
        self.handlers[event_type].append(handler)

    def process_webhook(self, event_type: str, payload: Dict) -> Dict:
        """Process incoming webhook event"""
        logger.info(f"Processing webhook event: {event_type}")

        # Add to queue for async processing
        self.event_queue.put({
            'event_type': event_type,
            'payload': payload,
            'received_at': datetime.utcnow().isoformat()
        })

        # Get handlers for this event
        handlers = self.handlers.get(event_type, [])

        results = []
        for handler in handlers:
            try:
                result = handler(payload)
                results.append({
                    'handler': handler.__name__,
                    'success': True,
                    'result': result
                })
            except Exception as e:
                logger.error(f"Handler {handler.__name__} failed: {str(e)}")
                results.append({
                    'handler': handler.__name__,
                    'success': False,
                    'error': str(e)
                })

        return {
            'event_type': event_type,
            'handlers_executed': len(handlers),
            'results': results
        }

    def start_background_processing(self):
        """Start background thread for async event processing"""
        if self._processing_thread and self._processing_thread.is_alive():
            return

        self._processing_thread = threading.Thread(
            target=self._process_queue,
            daemon=True
        )
        self._processing_thread.start()

    def _process_queue(self):
        """Background worker to process queued events"""
        while True:
            try:
                event = self.event_queue.get(timeout=1)
                # Additional async processing can happen here
                logger.debug(f"Processed queued event: {event['event_type']}")
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"Queue processing error: {str(e)}")


# =============================================================================
# CONTACT SYNC SERVICE
# =============================================================================

class ContactSyncService:
    """
    Handles bi-directional synchronization of contacts between
    local database and GoHighLevel
    """

    def __init__(self, db_session, ghl_client):
        self.db = db_session
        self.ghl = ghl_client
        self.sync_batch_size = 50
        self.sync_delay = 0.5  # seconds between API calls

    def sync_contact_to_ghl(self, contact) -> Dict:
        """
        Push a local contact to GHL
        Returns the GHL contact data including ID
        """
        from app.models import Contact

        # Build GHL contact data
        ghl_data = {
            'firstName': contact.first_name or '',
            'lastName': contact.last_name or '',
            'email': contact.email or '',
            'phone': contact.phone or contact.mobile or '',
            'companyName': contact.company_name or '',
            'website': contact.website or '',
            'address1': contact.address_line1 or '',
            'city': contact.city or '',
            'state': contact.state or '',
            'postalCode': contact.zip_code or '',
            'country': contact.country or 'US',
            'source': contact.lead_source or 'CRM Import',
            'customFields': []
        }

        # Add custom fields for financing data
        custom_fields = [
            {'key': 'industry', 'value': contact.industry or ''},
            {'key': 'funding_purpose', 'value': contact.funding_purpose or ''},
            {'key': 'funding_amount', 'value': str(contact.funding_amount_needed or '')},
            {'key': 'revenue', 'value': contact.revenue_reported or ''},
            {'key': 'employees', 'value': contact.employees_reported or ''},
            {'key': 'ai_score', 'value': str(contact.ai_financing_readiness_score or '')}
        ]
        ghl_data['customFields'] = [f for f in custom_fields if f['value']]

        # Add tags based on AI segments
        if contact.ai_segment_tags:
            ghl_data['tags'] = contact.ai_segment_tags

        try:
            if contact.ghl_contact_id:
                # Update existing contact
                result = self.ghl.update_contact(contact.ghl_contact_id, ghl_data)
            else:
                # Create new contact (upsert based on email/phone)
                result = self.ghl.upsert_contact(ghl_data)

            # Update local record with GHL ID
            if result.get('contact', {}).get('id'):
                contact.ghl_contact_id = result['contact']['id']
                contact.ghl_last_sync = datetime.utcnow()
                self.db.commit()

            return {
                'success': True,
                'ghl_contact_id': contact.ghl_contact_id,
                'action': 'updated' if contact.ghl_contact_id else 'created'
            }

        except Exception as e:
            logger.error(f"Failed to sync contact {contact.id} to GHL: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }

    def sync_contact_from_ghl(self, ghl_contact: Dict) -> Dict:
        """
        Pull a contact from GHL and update/create local record
        """
        from app.models import Contact

        ghl_id = ghl_contact.get('id')
        if not ghl_id:
            return {'success': False, 'error': 'No GHL contact ID provided'}

        # Find existing contact by GHL ID or email
        contact = Contact.query.filter_by(ghl_contact_id=ghl_id).first()
        if not contact and ghl_contact.get('email'):
            contact = Contact.query.filter_by(email=ghl_contact['email']).first()

        # Create new contact if not found
        if not contact:
            contact = Contact()
            self.db.add(contact)

        # Update contact fields
        contact.ghl_contact_id = ghl_id
        contact.first_name = ghl_contact.get('firstName') or contact.first_name
        contact.last_name = ghl_contact.get('lastName') or contact.last_name
        contact.email = ghl_contact.get('email') or contact.email
        contact.phone = ghl_contact.get('phone') or contact.phone
        contact.company_name = ghl_contact.get('companyName') or contact.company_name
        contact.website = ghl_contact.get('website') or contact.website
        contact.address_line1 = ghl_contact.get('address1') or contact.address_line1
        contact.city = ghl_contact.get('city') or contact.city
        contact.state = ghl_contact.get('state') or contact.state
        contact.zip_code = ghl_contact.get('postalCode') or contact.zip_code
        contact.country = ghl_contact.get('country') or contact.country
        contact.lead_source = ghl_contact.get('source') or contact.lead_source

        # Sync tags
        if ghl_contact.get('tags'):
            contact.ghl_tags = ghl_contact['tags']

        # Parse custom fields
        custom_fields = {cf['id']: cf['value'] for cf in ghl_contact.get('customFields', [])}
        # Map custom field IDs to contact fields as needed

        contact.ghl_last_sync = datetime.utcnow()

        try:
            self.db.commit()
            return {
                'success': True,
                'contact_id': str(contact.id),
                'action': 'updated' if contact.ghl_contact_id == ghl_id else 'created'
            }
        except Exception as e:
            self.db.rollback()
            logger.error(f"Failed to sync contact from GHL: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }

    def bulk_sync_to_ghl(self, contacts: List, progress_callback: Callable = None) -> Dict:
        """
        Sync multiple contacts to GHL with progress tracking
        """
        import time

        total = len(contacts)
        synced = 0
        failed = 0
        errors = []

        for i, contact in enumerate(contacts):
            result = self.sync_contact_to_ghl(contact)

            if result['success']:
                synced += 1
            else:
                failed += 1
                errors.append({
                    'contact_id': str(contact.id),
                    'error': result.get('error')
                })

            # Progress callback
            if progress_callback:
                progress_callback({
                    'processed': i + 1,
                    'total': total,
                    'synced': synced,
                    'failed': failed
                })

            # Rate limiting
            if i > 0 and i % self.sync_batch_size == 0:
                time.sleep(self.sync_delay)

        return {
            'total': total,
            'synced': synced,
            'failed': failed,
            'errors': errors[:100]  # Limit error list
        }

    def bulk_sync_from_ghl(self, location_id: str = None,
                          since: datetime = None,
                          progress_callback: Callable = None) -> Dict:
        """
        Pull contacts from GHL and sync to local database
        """
        import time

        synced = 0
        failed = 0
        errors = []
        skip = 0
        limit = 100

        while True:
            try:
                result = self.ghl.get_contacts(
                    limit=limit,
                    skip=skip,
                    location_id=location_id
                )

                contacts = result.get('contacts', [])
                if not contacts:
                    break

                for ghl_contact in contacts:
                    # Filter by date if specified
                    if since:
                        updated_at = ghl_contact.get('dateUpdated')
                        if updated_at:
                            contact_date = datetime.fromisoformat(
                                updated_at.replace('Z', '+00:00')
                            )
                            if contact_date.replace(tzinfo=None) < since:
                                continue

                    sync_result = self.sync_contact_from_ghl(ghl_contact)

                    if sync_result['success']:
                        synced += 1
                    else:
                        failed += 1
                        errors.append({
                            'ghl_id': ghl_contact.get('id'),
                            'error': sync_result.get('error')
                        })

                skip += limit

                # Progress callback
                if progress_callback:
                    progress_callback({
                        'processed': skip,
                        'synced': synced,
                        'failed': failed
                    })

                # Rate limiting
                time.sleep(self.sync_delay)

            except Exception as e:
                logger.error(f"Bulk sync from GHL failed: {str(e)}")
                break

        return {
            'synced': synced,
            'failed': failed,
            'errors': errors[:100]
        }


# =============================================================================
# TAG SYNC SERVICE
# =============================================================================

class TagSyncService:
    """
    Synchronizes segment tags between local segments and GHL tags
    """

    def __init__(self, db_session, ghl_client):
        self.db = db_session
        self.ghl = ghl_client

    def sync_segment_to_ghl_tag(self, segment, location_id: str) -> Dict:
        """
        Ensure a GHL tag exists for a segment and sync contacts
        """
        from app.models import Segment, SegmentContact, Contact

        tag_name = segment.ghl_tag_name or f"Segment: {segment.name}"

        try:
            # Get existing tags
            existing_tags = self.ghl.get_location_tags(location_id)
            tag_exists = any(
                t['name'] == tag_name
                for t in existing_tags.get('tags', [])
            )

            # Create tag if needed
            if not tag_exists:
                self.ghl.create_location_tag(location_id, tag_name)

            # Update segment
            segment.ghl_tag_name = tag_name
            segment.ghl_tag_synced = True

            # Sync tags to contacts in segment
            segment_contacts = SegmentContact.query.filter_by(
                segment_id=segment.id
            ).all()

            synced = 0
            for sc in segment_contacts:
                contact = Contact.query.get(sc.contact_id)
                if contact and contact.ghl_contact_id:
                    try:
                        self.ghl.add_contact_tags(
                            contact.ghl_contact_id,
                            [tag_name]
                        )
                        sc.ghl_tag_applied = True
                        sc.ghl_tag_applied_at = datetime.utcnow()
                        synced += 1
                    except Exception as e:
                        logger.error(f"Failed to add tag to contact: {str(e)}")

            self.db.commit()

            return {
                'success': True,
                'tag_name': tag_name,
                'contacts_tagged': synced
            }

        except Exception as e:
            self.db.rollback()
            logger.error(f"Failed to sync segment tag: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }

    def apply_ai_tags(self, contact, location_id: str) -> Dict:
        """
        Apply AI-generated segment tags to a contact in GHL
        """
        if not contact.ghl_contact_id:
            return {'success': False, 'error': 'Contact not synced to GHL'}

        tags_to_apply = []

        # Add AI segment tags
        if contact.ai_segment_tags:
            tags_to_apply.extend([f"AI: {tag}" for tag in contact.ai_segment_tags])

        # Add priority tag based on score
        if contact.ai_priority_rank:
            priority_tags = {
                1: 'Priority: Hot',
                2: 'Priority: Warm',
                3: 'Priority: Medium',
                4: 'Priority: Low',
                5: 'Priority: Cold'
            }
            tags_to_apply.append(priority_tags.get(contact.ai_priority_rank, ''))

        # Add industry tag
        if contact.industry:
            tags_to_apply.append(f"Industry: {contact.industry}")

        tags_to_apply = [t for t in tags_to_apply if t]

        if not tags_to_apply:
            return {'success': True, 'tags_applied': 0}

        try:
            self.ghl.add_contact_tags(contact.ghl_contact_id, tags_to_apply)
            contact.ghl_tags = (contact.ghl_tags or []) + tags_to_apply
            contact.ghl_last_sync = datetime.utcnow()
            self.db.commit()

            return {
                'success': True,
                'tags_applied': len(tags_to_apply),
                'tags': tags_to_apply
            }

        except Exception as e:
            self.db.rollback()
            logger.error(f"Failed to apply AI tags: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }


# =============================================================================
# OPPORTUNITY SYNC SERVICE
# =============================================================================

class OpportunitySyncService:
    """
    Manages opportunities/deals in GHL based on lead activity
    """

    def __init__(self, db_session, ghl_client):
        self.db = db_session
        self.ghl = ghl_client

    def create_opportunity_for_lead(self, contact, pipeline_id: str,
                                    stage_id: str, location_id: str = None) -> Dict:
        """
        Create a GHL opportunity for a qualified lead
        """
        if not contact.ghl_contact_id:
            return {'success': False, 'error': 'Contact not synced to GHL'}

        # Build opportunity name
        name = f"{contact.company_name or contact.first_name} - Financing"
        if contact.funding_purpose:
            name = f"{contact.company_name or contact.first_name} - {contact.funding_purpose}"

        # Set monetary value
        monetary_value = None
        if contact.funding_amount_needed:
            monetary_value = float(contact.funding_amount_needed)

        try:
            result = self.ghl.create_opportunity(
                pipeline_id=pipeline_id,
                stage_id=stage_id,
                contact_id=contact.ghl_contact_id,
                name=name,
                monetary_value=monetary_value,
                status='open'
            )

            return {
                'success': True,
                'opportunity_id': result.get('opportunity', {}).get('id'),
                'opportunity': result.get('opportunity')
            }

        except Exception as e:
            logger.error(f"Failed to create opportunity: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }

    def update_opportunity_stage(self, opportunity_id: str,
                                 stage_id: str) -> Dict:
        """
        Move an opportunity to a new stage
        """
        try:
            result = self.ghl.update_opportunity(
                opportunity_id,
                {'pipelineStageId': stage_id}
            )
            return {
                'success': True,
                'opportunity': result.get('opportunity')
            }
        except Exception as e:
            logger.error(f"Failed to update opportunity stage: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }


# =============================================================================
# CONVERSATION SYNC SERVICE
# =============================================================================

class ConversationSyncService:
    """
    Handles conversation and message synchronization with GHL
    """

    def __init__(self, db_session, ghl_client):
        self.db = db_session
        self.ghl = ghl_client

    def get_contact_conversations(self, contact) -> Dict:
        """
        Get all conversations for a contact from GHL
        """
        if not contact.ghl_contact_id:
            return {'success': False, 'error': 'Contact not synced to GHL'}

        try:
            result = self.ghl.get_conversations(
                contact_id=contact.ghl_contact_id
            )
            return {
                'success': True,
                'conversations': result.get('conversations', [])
            }
        except Exception as e:
            logger.error(f"Failed to get conversations: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }

    def send_ai_generated_message(self, contact, message_type: str,
                                   message: str) -> Dict:
        """
        Send an AI-generated message to a contact via GHL
        """
        if not contact.ghl_contact_id:
            return {'success': False, 'error': 'Contact not synced to GHL'}

        try:
            if message_type.upper() == 'SMS':
                result = self.ghl.send_sms(
                    contact_id=contact.ghl_contact_id,
                    message=message
                )
            elif message_type.upper() == 'EMAIL':
                # Parse subject from message if provided
                lines = message.split('\n')
                if lines[0].startswith('Subject:'):
                    subject = lines[0].replace('Subject:', '').strip()
                    body = '\n'.join(lines[1:]).strip()
                else:
                    subject = f"Financing Opportunity for {contact.company_name or 'Your Business'}"
                    body = message

                result = self.ghl.send_email(
                    contact_id=contact.ghl_contact_id,
                    subject=subject,
                    body=body
                )
            else:
                return {'success': False, 'error': f'Unknown message type: {message_type}'}

            return {
                'success': True,
                'message_id': result.get('messageId'),
                'result': result
            }

        except Exception as e:
            logger.error(f"Failed to send message: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }


# =============================================================================
# FULL SYNC ORCHESTRATOR
# =============================================================================

class SyncOrchestrator:
    """
    Orchestrates full bi-directional sync operations
    """

    def __init__(self, db_session, ghl_client):
        self.db = db_session
        self.ghl = ghl_client
        self.contact_sync = ContactSyncService(db_session, ghl_client)
        self.tag_sync = TagSyncService(db_session, ghl_client)
        self.opportunity_sync = OpportunitySyncService(db_session, ghl_client)
        self.conversation_sync = ConversationSyncService(db_session, ghl_client)

    def full_sync(self, location_id: str,
                  direction: str = 'both',
                  progress_callback: Callable = None) -> Dict:
        """
        Perform full sync operation

        Args:
            location_id: GHL location ID
            direction: 'to_ghl', 'from_ghl', or 'both'
            progress_callback: Function to report progress
        """
        results = {
            'started_at': datetime.utcnow().isoformat(),
            'direction': direction,
            'location_id': location_id,
            'to_ghl': None,
            'from_ghl': None
        }

        if direction in ['to_ghl', 'both']:
            from app.models import Contact
            contacts = Contact.query.filter(
                Contact.is_deleted == False
            ).all()

            results['to_ghl'] = self.contact_sync.bulk_sync_to_ghl(
                contacts,
                progress_callback
            )

        if direction in ['from_ghl', 'both']:
            results['from_ghl'] = self.contact_sync.bulk_sync_from_ghl(
                location_id,
                progress_callback=progress_callback
            )

        results['completed_at'] = datetime.utcnow().isoformat()
        return results

    def incremental_sync(self, location_id: str,
                         since: datetime = None) -> Dict:
        """
        Sync only changes since last sync
        """
        if since is None:
            since = datetime.utcnow() - timedelta(hours=24)

        from app.models import Contact

        # Sync local changes to GHL
        local_changes = Contact.query.filter(
            Contact.updated_at >= since,
            Contact.is_deleted == False
        ).all()

        to_ghl_results = self.contact_sync.bulk_sync_to_ghl(local_changes)

        # Sync GHL changes to local
        from_ghl_results = self.contact_sync.bulk_sync_from_ghl(
            location_id,
            since=since
        )

        return {
            'sync_since': since.isoformat(),
            'to_ghl': to_ghl_results,
            'from_ghl': from_ghl_results
        }


# =============================================================================
# WEBHOOK EVENT PROCESSORS
# =============================================================================

def handle_contact_create(payload: Dict) -> Dict:
    """Process ContactCreate webhook"""
    from app.models import db, Contact
    from flask import current_app

    with current_app.app_context():
        ghl_contact = payload.get('contact', payload)
        sync_service = ContactSyncService(db.session, None)
        return sync_service.sync_contact_from_ghl(ghl_contact)


def handle_contact_update(payload: Dict) -> Dict:
    """Process ContactUpdate webhook"""
    from app.models import db, Contact
    from flask import current_app

    with current_app.app_context():
        ghl_contact = payload.get('contact', payload)
        sync_service = ContactSyncService(db.session, None)
        return sync_service.sync_contact_from_ghl(ghl_contact)


def handle_inbound_message(payload: Dict) -> Dict:
    """Process InboundMessage webhook - triggers AI analysis"""
    from app.services.ai_lead_scoring import ConversationAnalyzer

    contact_id = payload.get('contactId')
    message = payload.get('body', payload.get('message', ''))

    # Quick sentiment check
    analyzer = ConversationAnalyzer()
    sentiment = analyzer.detect_sentiment(message)

    return {
        'contact_id': contact_id,
        'sentiment': sentiment,
        'processed': True
    }


def handle_opportunity_update(payload: Dict) -> Dict:
    """Process OpportunityUpdate webhook"""
    logger.info(f"Opportunity updated: {payload.get('id')}")
    return {'processed': True}


# =============================================================================
# SINGLETON INSTANCES
# =============================================================================

_webhook_handler = None
_sync_orchestrator = None

def get_webhook_handler() -> WebhookHandler:
    global _webhook_handler
    if _webhook_handler is None:
        _webhook_handler = WebhookHandler()
        # Register default handlers
        _webhook_handler.register_handler('ContactCreate', handle_contact_create)
        _webhook_handler.register_handler('ContactUpdate', handle_contact_update)
        _webhook_handler.register_handler('InboundMessage', handle_inbound_message)
        _webhook_handler.register_handler('OpportunityUpdate', handle_opportunity_update)
        _webhook_handler.start_background_processing()
    return _webhook_handler

def get_sync_orchestrator(db_session, ghl_client) -> SyncOrchestrator:
    global _sync_orchestrator
    if _sync_orchestrator is None:
        _sync_orchestrator = SyncOrchestrator(db_session, ghl_client)
    return _sync_orchestrator
