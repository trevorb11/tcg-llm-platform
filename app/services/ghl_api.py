# =============================================================================
# GOHIGHLEVEL API SERVICE - COMPREHENSIVE PROXY INTERFACE
# =============================================================================
"""
Full-featured GoHighLevel API wrapper supporting all major API endpoints.
Includes OAuth2 authentication, rate limiting, and error handling.
"""

import os
import time
import json
import requests
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Union
from functools import wraps
import logging

logger = logging.getLogger(__name__)

# =============================================================================
# CONFIGURATION
# =============================================================================

GHL_API_BASE_URL = "https://services.leadconnectorhq.com"
GHL_API_V2_BASE = f"{GHL_API_BASE_URL}"
GHL_OAUTH_URL = "https://marketplace.gohighlevel.com/oauth/chooselocation"
GHL_TOKEN_URL = "https://services.leadconnectorhq.com/oauth/token"

# Rate limiting configuration
RATE_LIMIT_REQUESTS_PER_SECOND = 10
RATE_LIMIT_DAILY_LIMIT = 100000

# =============================================================================
# EXCEPTIONS
# =============================================================================

class GHLAPIError(Exception):
    """Base exception for GHL API errors"""
    def __init__(self, message: str, status_code: int = None, response: dict = None):
        super().__init__(message)
        self.status_code = status_code
        self.response = response

class GHLAuthError(GHLAPIError):
    """Authentication/authorization error"""
    pass

class GHLRateLimitError(GHLAPIError):
    """Rate limit exceeded"""
    pass

class GHLNotFoundError(GHLAPIError):
    """Resource not found"""
    pass

class GHLValidationError(GHLAPIError):
    """Request validation error"""
    pass


# =============================================================================
# RATE LIMITER
# =============================================================================

class RateLimiter:
    """Simple rate limiter for API calls"""

    def __init__(self, requests_per_second: int = RATE_LIMIT_REQUESTS_PER_SECOND):
        self.requests_per_second = requests_per_second
        self.last_request_time = 0
        self.daily_requests = 0
        self.daily_reset_time = datetime.utcnow()

    def wait_if_needed(self):
        """Wait if we're exceeding rate limits"""
        # Check daily reset
        if datetime.utcnow() - self.daily_reset_time > timedelta(days=1):
            self.daily_requests = 0
            self.daily_reset_time = datetime.utcnow()

        # Check daily limit
        if self.daily_requests >= RATE_LIMIT_DAILY_LIMIT:
            raise GHLRateLimitError("Daily API limit exceeded")

        # Rate limit per second
        elapsed = time.time() - self.last_request_time
        min_interval = 1.0 / self.requests_per_second

        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)

        self.last_request_time = time.time()
        self.daily_requests += 1


# =============================================================================
# TOKEN MANAGER
# =============================================================================

class TokenManager:
    """Manages OAuth tokens with refresh capability"""

    def __init__(self):
        self.access_token = None
        self.refresh_token = None
        self.token_expires_at = None
        self.location_id = None
        self.client_id = os.environ.get('GHL_CLIENT_ID')
        self.client_secret = os.environ.get('GHL_CLIENT_SECRET')

    def set_tokens(self, access_token: str, refresh_token: str,
                   expires_in: int, location_id: str = None):
        """Set tokens from OAuth response"""
        self.access_token = access_token
        self.refresh_token = refresh_token
        self.token_expires_at = datetime.utcnow() + timedelta(seconds=expires_in - 300)
        if location_id:
            self.location_id = location_id

    def set_api_key(self, api_key: str, location_id: str):
        """Set API key for simple authentication"""
        self.access_token = api_key
        self.location_id = location_id
        self.token_expires_at = datetime.utcnow() + timedelta(days=365)

    def is_token_valid(self) -> bool:
        """Check if current token is valid"""
        if not self.access_token or not self.token_expires_at:
            return False
        return datetime.utcnow() < self.token_expires_at

    def refresh_access_token(self) -> bool:
        """Refresh the access token using refresh token"""
        if not self.refresh_token or not self.client_id or not self.client_secret:
            return False

        try:
            response = requests.post(GHL_TOKEN_URL, data={
                'grant_type': 'refresh_token',
                'refresh_token': self.refresh_token,
                'client_id': self.client_id,
                'client_secret': self.client_secret
            })

            if response.status_code == 200:
                data = response.json()
                self.set_tokens(
                    data['access_token'],
                    data.get('refresh_token', self.refresh_token),
                    data['expires_in'],
                    data.get('locationId', self.location_id)
                )
                return True
        except Exception as e:
            logger.error(f"Token refresh failed: {str(e)}")

        return False

    def get_authorization_url(self, redirect_uri: str, scopes: List[str] = None) -> str:
        """Generate OAuth authorization URL"""
        if scopes is None:
            scopes = [
                'contacts.readonly', 'contacts.write',
                'conversations.readonly', 'conversations.write', 'conversations/message.readonly', 'conversations/message.write',
                'opportunities.readonly', 'opportunities.write',
                'calendars.readonly', 'calendars.write', 'calendars/events.readonly', 'calendars/events.write',
                'campaigns.readonly',
                'locations.readonly',
                'users.readonly',
                'workflows.readonly',
                'forms.readonly',
                'surveys.readonly',
                'businesses.readonly', 'businesses.write'
            ]

        scope_string = ' '.join(scopes)
        return (
            f"{GHL_OAUTH_URL}?"
            f"response_type=code&"
            f"client_id={self.client_id}&"
            f"redirect_uri={redirect_uri}&"
            f"scope={scope_string}"
        )

    def exchange_code_for_tokens(self, code: str, redirect_uri: str) -> dict:
        """Exchange authorization code for tokens"""
        response = requests.post(GHL_TOKEN_URL, data={
            'grant_type': 'authorization_code',
            'code': code,
            'client_id': self.client_id,
            'client_secret': self.client_secret,
            'redirect_uri': redirect_uri
        })

        if response.status_code != 200:
            raise GHLAuthError(f"Token exchange failed: {response.text}")

        data = response.json()
        self.set_tokens(
            data['access_token'],
            data['refresh_token'],
            data['expires_in'],
            data.get('locationId')
        )

        return data


# =============================================================================
# MAIN GHL API CLIENT
# =============================================================================

class GHLAPIClient:
    """
    Comprehensive GoHighLevel API client supporting all major endpoints.
    """

    def __init__(self, api_key: str = None, location_id: str = None):
        self.token_manager = TokenManager()
        self.rate_limiter = RateLimiter()

        # Initialize with API key if provided
        if api_key:
            self.token_manager.set_api_key(
                api_key or os.environ.get('GHL_API_KEY'),
                location_id or os.environ.get('GHL_LOCATION_ID')
            )

    def _get_headers(self) -> Dict[str, str]:
        """Get request headers with authorization"""
        if not self.token_manager.is_token_valid():
            if not self.token_manager.refresh_access_token():
                raise GHLAuthError("No valid authentication token")

        headers = {
            'Authorization': f'Bearer {self.token_manager.access_token}',
            'Content-Type': 'application/json',
            'Version': '2021-07-28'
        }

        if self.token_manager.location_id:
            headers['Location'] = self.token_manager.location_id

        return headers

    def _make_request(self, method: str, endpoint: str,
                      params: dict = None, data: dict = None,
                      retry_count: int = 3) -> dict:
        """Make an API request with error handling and retries"""
        self.rate_limiter.wait_if_needed()

        url = f"{GHL_API_V2_BASE}{endpoint}"
        headers = self._get_headers()

        for attempt in range(retry_count):
            try:
                response = requests.request(
                    method=method,
                    url=url,
                    headers=headers,
                    params=params,
                    json=data,
                    timeout=30
                )

                # Handle response
                if response.status_code == 200:
                    return response.json() if response.text else {}
                elif response.status_code == 201:
                    return response.json() if response.text else {'success': True}
                elif response.status_code == 204:
                    return {'success': True}
                elif response.status_code == 401:
                    if self.token_manager.refresh_access_token():
                        headers = self._get_headers()
                        continue
                    raise GHLAuthError("Authentication failed", response.status_code)
                elif response.status_code == 404:
                    raise GHLNotFoundError("Resource not found", response.status_code)
                elif response.status_code == 422:
                    raise GHLValidationError(
                        f"Validation error: {response.text}",
                        response.status_code,
                        response.json() if response.text else {}
                    )
                elif response.status_code == 429:
                    # Rate limited - wait and retry
                    wait_time = int(response.headers.get('Retry-After', 60))
                    logger.warning(f"Rate limited, waiting {wait_time}s")
                    time.sleep(wait_time)
                    continue
                else:
                    raise GHLAPIError(
                        f"API error: {response.text}",
                        response.status_code,
                        response.json() if response.text else {}
                    )

            except requests.exceptions.Timeout:
                logger.warning(f"Request timeout, attempt {attempt + 1}/{retry_count}")
                if attempt == retry_count - 1:
                    raise GHLAPIError("Request timeout after retries")
            except requests.exceptions.RequestException as e:
                logger.error(f"Request error: {str(e)}")
                if attempt == retry_count - 1:
                    raise GHLAPIError(f"Request failed: {str(e)}")

        raise GHLAPIError("Max retries exceeded")

    # =========================================================================
    # CONTACTS API
    # =========================================================================

    def get_contacts(self, limit: int = 100, skip: int = 0,
                     query: str = None, location_id: str = None) -> dict:
        """Get contacts with pagination and optional search"""
        params = {'limit': limit, 'skip': skip}
        if query:
            params['query'] = query
        if location_id:
            params['locationId'] = location_id
        return self._make_request('GET', '/contacts/', params=params)

    def get_contact(self, contact_id: str) -> dict:
        """Get a single contact by ID"""
        return self._make_request('GET', f'/contacts/{contact_id}')

    def create_contact(self, contact_data: dict, location_id: str = None) -> dict:
        """Create a new contact"""
        if location_id:
            contact_data['locationId'] = location_id
        return self._make_request('POST', '/contacts/', data=contact_data)

    def update_contact(self, contact_id: str, contact_data: dict) -> dict:
        """Update an existing contact"""
        return self._make_request('PUT', f'/contacts/{contact_id}', data=contact_data)

    def delete_contact(self, contact_id: str) -> dict:
        """Delete a contact"""
        return self._make_request('DELETE', f'/contacts/{contact_id}')

    def upsert_contact(self, contact_data: dict, location_id: str = None) -> dict:
        """Create or update contact based on email/phone"""
        if location_id:
            contact_data['locationId'] = location_id
        return self._make_request('POST', '/contacts/upsert', data=contact_data)

    def search_contacts(self, filters: dict, location_id: str = None) -> dict:
        """Advanced contact search with filters"""
        if location_id:
            filters['locationId'] = location_id
        return self._make_request('POST', '/contacts/search', data=filters)

    def get_contact_by_email(self, email: str, location_id: str = None) -> dict:
        """Get contact by email address"""
        params = {'email': email}
        if location_id:
            params['locationId'] = location_id
        return self._make_request('GET', '/contacts/lookup', params=params)

    def get_contact_by_phone(self, phone: str, location_id: str = None) -> dict:
        """Get contact by phone number"""
        params = {'phone': phone}
        if location_id:
            params['locationId'] = location_id
        return self._make_request('GET', '/contacts/lookup', params=params)

    # Contact Tags
    def add_contact_tags(self, contact_id: str, tags: List[str]) -> dict:
        """Add tags to a contact"""
        return self._make_request('POST', f'/contacts/{contact_id}/tags', data={'tags': tags})

    def remove_contact_tag(self, contact_id: str, tag: str) -> dict:
        """Remove a tag from contact"""
        return self._make_request('DELETE', f'/contacts/{contact_id}/tags/{tag}')

    # Contact Notes
    def get_contact_notes(self, contact_id: str) -> dict:
        """Get notes for a contact"""
        return self._make_request('GET', f'/contacts/{contact_id}/notes')

    def add_contact_note(self, contact_id: str, body: str, user_id: str = None) -> dict:
        """Add a note to a contact"""
        data = {'body': body}
        if user_id:
            data['userId'] = user_id
        return self._make_request('POST', f'/contacts/{contact_id}/notes', data=data)

    def update_contact_note(self, contact_id: str, note_id: str, body: str) -> dict:
        """Update a contact note"""
        return self._make_request('PUT', f'/contacts/{contact_id}/notes/{note_id}', data={'body': body})

    def delete_contact_note(self, contact_id: str, note_id: str) -> dict:
        """Delete a contact note"""
        return self._make_request('DELETE', f'/contacts/{contact_id}/notes/{note_id}')

    # Contact Tasks
    def get_contact_tasks(self, contact_id: str) -> dict:
        """Get tasks for a contact"""
        return self._make_request('GET', f'/contacts/{contact_id}/tasks')

    def add_contact_task(self, contact_id: str, title: str,
                         due_date: str = None, description: str = None,
                         assigned_to: str = None) -> dict:
        """Add a task to a contact"""
        data = {'title': title}
        if due_date:
            data['dueDate'] = due_date
        if description:
            data['description'] = description
        if assigned_to:
            data['assignedTo'] = assigned_to
        return self._make_request('POST', f'/contacts/{contact_id}/tasks', data=data)

    def update_contact_task(self, contact_id: str, task_id: str,
                            task_data: dict) -> dict:
        """Update a contact task"""
        return self._make_request('PUT', f'/contacts/{contact_id}/tasks/{task_id}', data=task_data)

    def complete_contact_task(self, contact_id: str, task_id: str) -> dict:
        """Mark a task as complete"""
        return self._make_request('PUT', f'/contacts/{contact_id}/tasks/{task_id}/completed',
                                  data={'completed': True})

    def delete_contact_task(self, contact_id: str, task_id: str) -> dict:
        """Delete a contact task"""
        return self._make_request('DELETE', f'/contacts/{contact_id}/tasks/{task_id}')

    # Contact Appointments
    def get_contact_appointments(self, contact_id: str) -> dict:
        """Get appointments for a contact"""
        return self._make_request('GET', f'/contacts/{contact_id}/appointments')

    # Contact Campaigns
    def add_contact_to_campaign(self, contact_id: str, campaign_id: str) -> dict:
        """Add contact to a campaign"""
        return self._make_request('POST', f'/contacts/{contact_id}/campaigns/{campaign_id}')

    def remove_contact_from_campaign(self, contact_id: str, campaign_id: str) -> dict:
        """Remove contact from a campaign"""
        return self._make_request('DELETE', f'/contacts/{contact_id}/campaigns/{campaign_id}')

    def remove_contact_from_all_campaigns(self, contact_id: str) -> dict:
        """Remove contact from all campaigns"""
        return self._make_request('DELETE', f'/contacts/{contact_id}/campaigns')

    # Contact Workflows
    def add_contact_to_workflow(self, contact_id: str, workflow_id: str) -> dict:
        """Add contact to a workflow"""
        return self._make_request('POST', f'/contacts/{contact_id}/workflow/{workflow_id}')

    def remove_contact_from_workflow(self, contact_id: str, workflow_id: str) -> dict:
        """Remove contact from a workflow"""
        return self._make_request('DELETE', f'/contacts/{contact_id}/workflow/{workflow_id}')

    # =========================================================================
    # CONVERSATIONS API
    # =========================================================================

    def get_conversations(self, location_id: str = None, contact_id: str = None,
                          limit: int = 20, sort_order: str = 'desc') -> dict:
        """Get conversations with filters"""
        params = {'limit': limit, 'sortOrder': sort_order}
        if location_id:
            params['locationId'] = location_id
        if contact_id:
            params['contactId'] = contact_id
        return self._make_request('GET', '/conversations/', params=params)

    def get_conversation(self, conversation_id: str) -> dict:
        """Get a single conversation"""
        return self._make_request('GET', f'/conversations/{conversation_id}')

    def create_conversation(self, location_id: str, contact_id: str) -> dict:
        """Create a new conversation"""
        return self._make_request('POST', '/conversations/', data={
            'locationId': location_id,
            'contactId': contact_id
        })

    def update_conversation(self, conversation_id: str, data: dict) -> dict:
        """Update a conversation (mark read, starred, etc.)"""
        return self._make_request('PUT', f'/conversations/{conversation_id}', data=data)

    def delete_conversation(self, conversation_id: str) -> dict:
        """Delete a conversation"""
        return self._make_request('DELETE', f'/conversations/{conversation_id}')

    # Messages
    def get_messages(self, conversation_id: str, limit: int = 20) -> dict:
        """Get messages in a conversation"""
        return self._make_request('GET', f'/conversations/{conversation_id}/messages',
                                  params={'limit': limit})

    def send_message(self, conversation_id: str, message_type: str,
                     content: str, attachments: List[str] = None) -> dict:
        """Send a message in a conversation"""
        data = {
            'type': message_type,  # 'SMS', 'Email', 'WhatsApp', 'GMB', 'FB', 'IG', 'Live_Chat'
            'message': content
        }
        if attachments:
            data['attachments'] = attachments
        return self._make_request('POST', f'/conversations/{conversation_id}/messages', data=data)

    def send_sms(self, contact_id: str, message: str, from_number: str = None) -> dict:
        """Send SMS to a contact"""
        data = {
            'type': 'SMS',
            'contactId': contact_id,
            'message': message
        }
        if from_number:
            data['fromNumber'] = from_number
        return self._make_request('POST', '/conversations/messages', data=data)

    def send_email(self, contact_id: str, subject: str, body: str,
                   html: str = None, from_email: str = None,
                   from_name: str = None, attachments: List[dict] = None) -> dict:
        """Send email to a contact"""
        data = {
            'type': 'Email',
            'contactId': contact_id,
            'subject': subject,
            'message': body
        }
        if html:
            data['html'] = html
        if from_email:
            data['emailFrom'] = from_email
        if from_name:
            data['emailFromName'] = from_name
        if attachments:
            data['attachments'] = attachments
        return self._make_request('POST', '/conversations/messages', data=data)

    def get_message_status(self, message_id: str) -> dict:
        """Get delivery status of a message"""
        return self._make_request('GET', f'/conversations/messages/{message_id}/status')

    # =========================================================================
    # OPPORTUNITIES API
    # =========================================================================

    def get_opportunities(self, location_id: str = None, pipeline_id: str = None,
                          contact_id: str = None, status: str = None,
                          limit: int = 20) -> dict:
        """Get opportunities with filters"""
        params = {'limit': limit}
        if location_id:
            params['locationId'] = location_id
        if pipeline_id:
            params['pipelineId'] = pipeline_id
        if contact_id:
            params['contactId'] = contact_id
        if status:
            params['status'] = status
        return self._make_request('GET', '/opportunities/', params=params)

    def get_opportunity(self, opportunity_id: str) -> dict:
        """Get a single opportunity"""
        return self._make_request('GET', f'/opportunities/{opportunity_id}')

    def create_opportunity(self, pipeline_id: str, stage_id: str,
                           contact_id: str, name: str,
                           monetary_value: float = None,
                           status: str = 'open') -> dict:
        """Create a new opportunity"""
        data = {
            'pipelineId': pipeline_id,
            'pipelineStageId': stage_id,
            'contactId': contact_id,
            'name': name,
            'status': status
        }
        if monetary_value:
            data['monetaryValue'] = monetary_value
        return self._make_request('POST', '/opportunities/', data=data)

    def update_opportunity(self, opportunity_id: str, data: dict) -> dict:
        """Update an opportunity"""
        return self._make_request('PUT', f'/opportunities/{opportunity_id}', data=data)

    def update_opportunity_status(self, opportunity_id: str, status: str) -> dict:
        """Update opportunity status (open, won, lost, abandoned)"""
        return self._make_request('PUT', f'/opportunities/{opportunity_id}/status',
                                  data={'status': status})

    def delete_opportunity(self, opportunity_id: str) -> dict:
        """Delete an opportunity"""
        return self._make_request('DELETE', f'/opportunities/{opportunity_id}')

    # Pipelines
    def get_pipelines(self, location_id: str = None) -> dict:
        """Get all pipelines"""
        params = {}
        if location_id:
            params['locationId'] = location_id
        return self._make_request('GET', '/opportunities/pipelines', params=params)

    def get_pipeline_stages(self, pipeline_id: str) -> dict:
        """Get stages for a pipeline"""
        return self._make_request('GET', f'/opportunities/pipelines/{pipeline_id}')

    # =========================================================================
    # CALENDARS API
    # =========================================================================

    def get_calendars(self, location_id: str = None) -> dict:
        """Get all calendars"""
        params = {}
        if location_id:
            params['locationId'] = location_id
        return self._make_request('GET', '/calendars/', params=params)

    def get_calendar(self, calendar_id: str) -> dict:
        """Get a specific calendar"""
        return self._make_request('GET', f'/calendars/{calendar_id}')

    def get_calendar_free_slots(self, calendar_id: str, start_date: str,
                                 end_date: str, timezone: str = 'America/New_York') -> dict:
        """Get available time slots"""
        return self._make_request('GET', f'/calendars/{calendar_id}/free-slots', params={
            'startDate': start_date,
            'endDate': end_date,
            'timezone': timezone
        })

    # Appointments
    def get_appointments(self, location_id: str = None, calendar_id: str = None,
                         contact_id: str = None, start_date: str = None,
                         end_date: str = None) -> dict:
        """Get appointments with filters"""
        params = {}
        if location_id:
            params['locationId'] = location_id
        if calendar_id:
            params['calendarId'] = calendar_id
        if contact_id:
            params['contactId'] = contact_id
        if start_date:
            params['startDate'] = start_date
        if end_date:
            params['endDate'] = end_date
        return self._make_request('GET', '/calendars/events', params=params)

    def get_appointment(self, event_id: str) -> dict:
        """Get a specific appointment"""
        return self._make_request('GET', f'/calendars/events/{event_id}')

    def create_appointment(self, calendar_id: str, contact_id: str,
                           start_time: str, end_time: str,
                           title: str = None, location_id: str = None,
                           appointment_status: str = 'confirmed') -> dict:
        """Create a new appointment"""
        data = {
            'calendarId': calendar_id,
            'contactId': contact_id,
            'startTime': start_time,
            'endTime': end_time,
            'appointmentStatus': appointment_status
        }
        if title:
            data['title'] = title
        if location_id:
            data['locationId'] = location_id
        return self._make_request('POST', '/calendars/events', data=data)

    def update_appointment(self, event_id: str, data: dict) -> dict:
        """Update an appointment"""
        return self._make_request('PUT', f'/calendars/events/{event_id}', data=data)

    def delete_appointment(self, event_id: str) -> dict:
        """Delete an appointment"""
        return self._make_request('DELETE', f'/calendars/events/{event_id}')

    # =========================================================================
    # CAMPAIGNS API
    # =========================================================================

    def get_campaigns(self, location_id: str = None, status: str = None) -> dict:
        """Get campaigns"""
        params = {}
        if location_id:
            params['locationId'] = location_id
        if status:
            params['status'] = status
        return self._make_request('GET', '/campaigns/', params=params)

    def get_campaign(self, campaign_id: str) -> dict:
        """Get a specific campaign"""
        return self._make_request('GET', f'/campaigns/{campaign_id}')

    # =========================================================================
    # WORKFLOWS API
    # =========================================================================

    def get_workflows(self, location_id: str = None) -> dict:
        """Get all workflows"""
        params = {}
        if location_id:
            params['locationId'] = location_id
        return self._make_request('GET', '/workflows/', params=params)

    def get_workflow(self, workflow_id: str) -> dict:
        """Get a specific workflow"""
        return self._make_request('GET', f'/workflows/{workflow_id}')

    # =========================================================================
    # FORMS API
    # =========================================================================

    def get_forms(self, location_id: str = None, limit: int = 20) -> dict:
        """Get forms"""
        params = {'limit': limit}
        if location_id:
            params['locationId'] = location_id
        return self._make_request('GET', '/forms/', params=params)

    def get_form_submissions(self, form_id: str, limit: int = 20) -> dict:
        """Get form submissions"""
        return self._make_request('GET', f'/forms/{form_id}/submissions',
                                  params={'limit': limit})

    # =========================================================================
    # SURVEYS API
    # =========================================================================

    def get_surveys(self, location_id: str = None, limit: int = 20) -> dict:
        """Get surveys"""
        params = {'limit': limit}
        if location_id:
            params['locationId'] = location_id
        return self._make_request('GET', '/surveys/', params=params)

    def get_survey_submissions(self, survey_id: str, limit: int = 20) -> dict:
        """Get survey submissions"""
        return self._make_request('GET', f'/surveys/{survey_id}/submissions',
                                  params={'limit': limit})

    # =========================================================================
    # LOCATIONS API
    # =========================================================================

    def get_locations(self) -> dict:
        """Get all locations (sub-accounts)"""
        return self._make_request('GET', '/locations/')

    def get_location(self, location_id: str) -> dict:
        """Get a specific location"""
        return self._make_request('GET', f'/locations/{location_id}')

    def get_location_tags(self, location_id: str) -> dict:
        """Get tags for a location"""
        return self._make_request('GET', f'/locations/{location_id}/tags')

    def create_location_tag(self, location_id: str, tag_name: str) -> dict:
        """Create a tag for a location"""
        return self._make_request('POST', f'/locations/{location_id}/tags',
                                  data={'name': tag_name})

    def get_location_custom_fields(self, location_id: str) -> dict:
        """Get custom fields for a location"""
        return self._make_request('GET', f'/locations/{location_id}/customFields')

    def get_location_custom_values(self, location_id: str) -> dict:
        """Get custom values for a location"""
        return self._make_request('GET', f'/locations/{location_id}/customValues')

    # =========================================================================
    # USERS API
    # =========================================================================

    def get_users(self, location_id: str = None) -> dict:
        """Get users"""
        params = {}
        if location_id:
            params['locationId'] = location_id
        return self._make_request('GET', '/users/', params=params)

    def get_user(self, user_id: str) -> dict:
        """Get a specific user"""
        return self._make_request('GET', f'/users/{user_id}')

    # =========================================================================
    # CUSTOM FIELDS API
    # =========================================================================

    def get_custom_fields(self, location_id: str) -> dict:
        """Get all custom fields for a location"""
        return self._make_request('GET', f'/locations/{location_id}/customFields')

    def create_custom_field(self, location_id: str, name: str,
                            data_type: str, model: str = 'contact') -> dict:
        """Create a custom field"""
        return self._make_request('POST', f'/locations/{location_id}/customFields', data={
            'name': name,
            'dataType': data_type,
            'model': model
        })

    # =========================================================================
    # BUSINESS API
    # =========================================================================

    def get_businesses(self, location_id: str = None) -> dict:
        """Get businesses"""
        params = {}
        if location_id:
            params['locationId'] = location_id
        return self._make_request('GET', '/businesses/', params=params)

    def get_business(self, business_id: str) -> dict:
        """Get a specific business"""
        return self._make_request('GET', f'/businesses/{business_id}')

    def create_business(self, location_id: str, name: str,
                        data: dict = None) -> dict:
        """Create a new business"""
        business_data = {'locationId': location_id, 'name': name}
        if data:
            business_data.update(data)
        return self._make_request('POST', '/businesses/', data=business_data)

    def update_business(self, business_id: str, data: dict) -> dict:
        """Update a business"""
        return self._make_request('PUT', f'/businesses/{business_id}', data=data)

    # =========================================================================
    # BULK OPERATIONS
    # =========================================================================

    def bulk_upsert_contacts(self, contacts: List[dict],
                             location_id: str = None) -> dict:
        """Bulk create or update contacts"""
        for contact in contacts:
            if location_id:
                contact['locationId'] = location_id
        return self._make_request('POST', '/contacts/bulk/upsert',
                                  data={'contacts': contacts})

    def bulk_add_tags(self, contact_ids: List[str], tags: List[str]) -> dict:
        """Add tags to multiple contacts"""
        return self._make_request('POST', '/contacts/bulk/tags', data={
            'contactIds': contact_ids,
            'tags': tags
        })

    def bulk_remove_tags(self, contact_ids: List[str], tags: List[str]) -> dict:
        """Remove tags from multiple contacts"""
        return self._make_request('DELETE', '/contacts/bulk/tags', data={
            'contactIds': contact_ids,
            'tags': tags
        })

    def bulk_add_to_campaign(self, contact_ids: List[str],
                             campaign_id: str) -> dict:
        """Add multiple contacts to a campaign"""
        return self._make_request('POST', f'/campaigns/{campaign_id}/contacts/bulk',
                                  data={'contactIds': contact_ids})


# =============================================================================
# SINGLETON INSTANCE
# =============================================================================

_ghl_client = None

def get_ghl_client(api_key: str = None, location_id: str = None) -> GHLAPIClient:
    """Get or create GHL API client singleton"""
    global _ghl_client
    if _ghl_client is None or api_key:
        _ghl_client = GHLAPIClient(api_key, location_id)
    return _ghl_client
