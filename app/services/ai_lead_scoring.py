# =============================================================================
# AI-POWERED LEAD SCORING & ANALYSIS SERVICE
# =============================================================================
"""
Intelligent lead scoring and analysis using AI to identify the best financing
prospects, prioritize leads, and provide actionable insights.
"""

import os
import json
import requests
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from decimal import Decimal
import logging

logger = logging.getLogger(__name__)

# =============================================================================
# AI CONFIGURATION
# =============================================================================

PERPLEXITY_API_URL = "https://api.perplexity.ai/chat/completions"
PERPLEXITY_API_KEY = os.environ.get('PERPLEXITY_API_KEY')

# Anthropic Claude for advanced analysis
ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_API_KEY = os.environ.get('ANTHROPIC_API_KEY')

# OpenAI for additional capabilities
OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"
OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY')


# =============================================================================
# AI PROVIDER WRAPPER
# =============================================================================

class AIProvider:
    """Unified AI provider for multiple backends"""

    @staticmethod
    def call_perplexity(prompt: str, system_prompt: str = None,
                        temperature: float = 0.2) -> Dict:
        """Call Perplexity AI for web-research enhanced responses"""
        if not PERPLEXITY_API_KEY:
            raise ValueError("PERPLEXITY_API_KEY not configured")

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        response = requests.post(
            PERPLEXITY_API_URL,
            headers={
                "Authorization": f"Bearer {PERPLEXITY_API_KEY}",
                "Content-Type": "application/json"
            },
            json={
                "model": "sonar",
                "messages": messages,
                "temperature": temperature,
                "top_p": 0.9
            },
            timeout=60
        )

        if response.status_code != 200:
            raise Exception(f"Perplexity API error: {response.text}")

        data = response.json()
        return {
            "content": data["choices"][0]["message"]["content"],
            "citations": data.get("citations", []),
            "usage": data.get("usage", {})
        }

    @staticmethod
    def call_claude(prompt: str, system_prompt: str = None,
                    temperature: float = 0.3, max_tokens: int = 4096) -> Dict:
        """Call Anthropic Claude for advanced reasoning"""
        if not ANTHROPIC_API_KEY:
            raise ValueError("ANTHROPIC_API_KEY not configured")

        messages = [{"role": "user", "content": prompt}]

        payload = {
            "model": "claude-3-5-sonnet-20241022",
            "max_tokens": max_tokens,
            "messages": messages,
            "temperature": temperature
        }
        if system_prompt:
            payload["system"] = system_prompt

        response = requests.post(
            ANTHROPIC_API_URL,
            headers={
                "x-api-key": ANTHROPIC_API_KEY,
                "Content-Type": "application/json",
                "anthropic-version": "2023-06-01"
            },
            json=payload,
            timeout=60
        )

        if response.status_code != 200:
            raise Exception(f"Anthropic API error: {response.text}")

        data = response.json()
        return {
            "content": data["content"][0]["text"],
            "usage": data.get("usage", {})
        }

    @staticmethod
    def call_openai(prompt: str, system_prompt: str = None,
                    temperature: float = 0.3, model: str = "gpt-4o") -> Dict:
        """Call OpenAI for fast inference"""
        if not OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY not configured")

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        response = requests.post(
            OPENAI_API_URL,
            headers={
                "Authorization": f"Bearer {OPENAI_API_KEY}",
                "Content-Type": "application/json"
            },
            json={
                "model": model,
                "messages": messages,
                "temperature": temperature
            },
            timeout=60
        )

        if response.status_code != 200:
            raise Exception(f"OpenAI API error: {response.text}")

        data = response.json()
        return {
            "content": data["choices"][0]["message"]["content"],
            "usage": data.get("usage", {})
        }


# =============================================================================
# LEAD SCORING ENGINE
# =============================================================================

class LeadScoringEngine:
    """
    AI-powered lead scoring engine that analyzes multiple data points
    to identify the best financing prospects.
    """

    # Scoring weights
    WEIGHTS = {
        'financing_readiness': 0.25,
        'intent_signals': 0.20,
        'business_health': 0.20,
        'timing': 0.15,
        'engagement': 0.10,
        'fit': 0.10
    }

    # Industry-specific financing propensity
    HIGH_PROPENSITY_INDUSTRIES = [
        'construction', 'trucking', 'transportation', 'logistics',
        'manufacturing', 'healthcare', 'medical', 'restaurant',
        'hospitality', 'retail', 'real estate', 'wholesale'
    ]

    def __init__(self, db_session=None):
        self.db = db_session
        self.ai = AIProvider()

    def calculate_composite_score(self, contact: Dict) -> Dict:
        """
        Calculate comprehensive lead score with component breakdown
        """
        scores = {
            'financing_readiness': self._score_financing_readiness(contact),
            'intent_signals': self._score_intent_signals(contact),
            'business_health': self._score_business_health(contact),
            'timing': self._score_timing(contact),
            'engagement': self._score_engagement(contact),
            'fit': self._score_product_fit(contact)
        }

        # Calculate weighted composite
        composite = sum(
            scores[key] * self.WEIGHTS[key]
            for key in scores
        )

        # Add AI adjustment based on qualitative factors
        ai_adjustment = self._get_ai_score_adjustment(contact, scores)
        final_score = min(100, max(0, composite + ai_adjustment))

        return {
            'composite_score': round(final_score, 2),
            'component_scores': {k: round(v, 2) for k, v in scores.items()},
            'ai_adjustment': round(ai_adjustment, 2),
            'grade': self._score_to_grade(final_score),
            'priority_rank': self._calculate_priority_rank(final_score, contact),
            'scoring_factors': self._get_scoring_factors(contact, scores)
        }

    def _score_financing_readiness(self, contact: Dict) -> float:
        """Score based on explicit financing indicators"""
        score = 0

        # Funding amount specified (strong signal)
        if contact.get('funding_amount_needed'):
            amount = float(contact['funding_amount_needed'])
            if amount > 0:
                score += 30
                if 25000 <= amount <= 500000:
                    score += 20  # Sweet spot for SMB financing

        # Funding purpose specified
        if contact.get('funding_purpose'):
            purpose = contact['funding_purpose'].lower()
            high_intent_purposes = ['equipment', 'expansion', 'inventory', 'working capital']
            if any(p in purpose for p in high_intent_purposes):
                score += 25

        # Has prior financing (UCC filings)
        if contact.get('ucc_summary'):
            ucc = contact['ucc_summary']
            if ucc.get('total_filings', 0) > 0:
                score += 15
                if ucc.get('has_equipment_financing'):
                    score += 10

        # AI-calculated readiness score if available
        if contact.get('ai_financing_readiness_score'):
            score = (score + float(contact['ai_financing_readiness_score'])) / 2

        return min(100, score)

    def _score_intent_signals(self, contact: Dict) -> float:
        """Score based on buying intent signals"""
        score = 0

        # Intent signals from enrichment
        intent_signals = contact.get('intent_signals', [])
        if intent_signals:
            financing_signals = [s for s in intent_signals if s.get('is_financing_related')]
            score += min(40, len(financing_signals) * 15)

            # Surge scores
            max_surge = max([s.get('surge_score', 0) for s in financing_signals], default=0)
            if max_surge >= 80:
                score += 30
            elif max_surge >= 60:
                score += 20
            elif max_surge >= 40:
                score += 10

        # Trigger events (funding news, expansion, hiring)
        trigger_events = contact.get('trigger_events', [])
        for event in trigger_events[:5]:  # Recent events
            if event.get('event_type') in ['funding_raised', 'expansion', 'hiring']:
                score += 10

        # AI intent score if available
        if contact.get('ai_intent_score'):
            score = (score + float(contact['ai_intent_score'])) / 2

        return min(100, score)

    def _score_business_health(self, contact: Dict) -> float:
        """Score based on business fundamentals"""
        score = 50  # Start at neutral

        # Revenue
        revenue = contact.get('revenue_reported', '')
        if revenue:
            revenue_lower = revenue.lower()
            if any(r in revenue_lower for r in ['million', 'm', '1m', '2m', '5m']):
                score += 20
            elif any(r in revenue_lower for r in ['500k', '750k', '800k', '900k']):
                score += 15
            elif any(r in revenue_lower for r in ['250k', '300k', '400k']):
                score += 10

        # Employee count
        employees = contact.get('employees_reported', '')
        if employees:
            try:
                emp_count = int(''.join(filter(str.isdigit, str(employees))))
                if 5 <= emp_count <= 500:
                    score += 15
            except:
                pass

        # Years in business
        years = contact.get('years_in_business_reported', 0)
        if years:
            if years >= 2:
                score += 15
            if years >= 5:
                score += 10

        # Firmographics data
        firmographics = contact.get('firmographics', {})
        if firmographics:
            if firmographics.get('growth_score', 0) > 50:
                score += 10
            if firmographics.get('hiring_velocity', 0) > 0:
                score += 10

        # Business credit
        business_credit = contact.get('business_credit', {})
        if business_credit:
            paydex = business_credit.get('paydex_score', 0)
            if paydex >= 80:
                score += 15
            elif paydex >= 70:
                score += 10

        return min(100, score)

    def _score_timing(self, contact: Dict) -> float:
        """Score based on timing factors"""
        score = 50

        # Recency of activity
        last_enriched = contact.get('last_enriched_at')
        if last_enriched:
            if isinstance(last_enriched, str):
                last_enriched = datetime.fromisoformat(last_enriched.replace('Z', '+00:00'))
            days_since = (datetime.utcnow() - last_enriched.replace(tzinfo=None)).days
            if days_since <= 7:
                score += 20
            elif days_since <= 30:
                score += 10

        # UCC filing recency
        ucc_summary = contact.get('ucc_summary', {})
        days_since_filing = ucc_summary.get('days_since_last_filing')
        if days_since_filing is not None:
            if 30 <= days_since_filing <= 180:  # Recent but not too recent
                score += 25
            elif days_since_filing <= 365:
                score += 15

        # Trigger event timing
        trigger_events = contact.get('trigger_events', [])
        recent_events = [e for e in trigger_events if self._is_recent_event(e)]
        score += min(20, len(recent_events) * 10)

        return min(100, score)

    def _score_engagement(self, contact: Dict) -> float:
        """Score based on engagement history"""
        score = 30  # Base score for having contact info

        # Has email
        if contact.get('email'):
            score += 20

        # Has phone
        if contact.get('phone') or contact.get('mobile'):
            score += 20

        # Has website (indicates established business)
        if contact.get('website'):
            score += 15

        # Complete company info
        if contact.get('company_name') and contact.get('industry'):
            score += 15

        return min(100, score)

    def _score_product_fit(self, contact: Dict) -> float:
        """Score based on product/service fit"""
        score = 50

        # Industry fit
        industry = (contact.get('industry') or '').lower()
        if any(ind in industry for ind in self.HIGH_PROPENSITY_INDUSTRIES):
            score += 25

        # Funding amount fit
        amount = contact.get('funding_amount_needed')
        if amount:
            amount = float(amount)
            if 10000 <= amount <= 250000:  # Small business sweet spot
                score += 25
            elif 250000 < amount <= 1000000:
                score += 15

        # Purpose fit
        purpose = (contact.get('funding_purpose') or '').lower()
        good_purposes = ['equipment', 'expansion', 'inventory', 'vehicle', 'real estate']
        if any(p in purpose for p in good_purposes):
            score += 20

        return min(100, score)

    def _get_ai_score_adjustment(self, contact: Dict, component_scores: Dict) -> float:
        """Get AI-based adjustment for qualitative factors"""
        # For now, return 0 adjustment
        # In production, would call AI to analyze edge cases
        return 0

    def _calculate_priority_rank(self, score: float, contact: Dict) -> int:
        """Calculate priority rank (1-5, 1 being highest)"""
        if score >= 80:
            return 1
        elif score >= 65:
            return 2
        elif score >= 50:
            return 3
        elif score >= 35:
            return 4
        else:
            return 5

    def _score_to_grade(self, score: float) -> str:
        """Convert numeric score to letter grade"""
        if score >= 90:
            return 'A+'
        elif score >= 80:
            return 'A'
        elif score >= 70:
            return 'B+'
        elif score >= 60:
            return 'B'
        elif score >= 50:
            return 'C'
        elif score >= 40:
            return 'D'
        else:
            return 'F'

    def _get_scoring_factors(self, contact: Dict, scores: Dict) -> List[Dict]:
        """Get top factors influencing the score"""
        factors = []

        # Check for positive factors
        if scores['financing_readiness'] >= 70:
            factors.append({
                'type': 'positive',
                'category': 'financing_readiness',
                'description': 'High financing readiness indicated'
            })

        if contact.get('funding_amount_needed'):
            factors.append({
                'type': 'positive',
                'category': 'intent',
                'description': f"Funding amount specified: ${contact['funding_amount_needed']:,.0f}"
            })

        if contact.get('funding_purpose'):
            factors.append({
                'type': 'positive',
                'category': 'intent',
                'description': f"Clear funding purpose: {contact['funding_purpose']}"
            })

        # Check for negative factors
        if scores['business_health'] < 40:
            factors.append({
                'type': 'negative',
                'category': 'business_health',
                'description': 'Limited business information available'
            })

        if not contact.get('email') and not contact.get('phone'):
            factors.append({
                'type': 'negative',
                'category': 'engagement',
                'description': 'No contact information available'
            })

        return factors[:10]  # Return top 10 factors

    def _is_recent_event(self, event: Dict) -> bool:
        """Check if event is recent (within 90 days)"""
        event_date = event.get('event_date')
        if not event_date:
            return False

        if isinstance(event_date, str):
            event_date = datetime.fromisoformat(event_date.replace('Z', '+00:00'))

        return (datetime.utcnow() - event_date.replace(tzinfo=None)).days <= 90


# =============================================================================
# AI LEAD ANALYZER
# =============================================================================

class AILeadAnalyzer:
    """
    Advanced AI analysis for lead qualification and insights
    """

    def __init__(self):
        self.ai = AIProvider()

    def analyze_lead(self, contact: Dict, include_recommendations: bool = True) -> Dict:
        """
        Comprehensive AI analysis of a lead
        """
        analysis_prompt = self._build_analysis_prompt(contact)

        system_prompt = """You are an expert business financing analyst. Analyze the provided lead data and return a JSON response with:
1. qualification_assessment: Brief assessment of lead quality (qualified, needs_nurturing, not_qualified)
2. financing_likelihood: Percentage likelihood they'll pursue financing (0-100)
3. recommended_products: List of financing products that would fit their needs
4. key_insights: 3-5 key observations about this lead
5. conversation_starters: 2-3 personalized conversation openers
6. risk_factors: Any concerns or red flags
7. next_best_action: Single recommended next action

Return ONLY valid JSON, no additional text."""

        try:
            # Use Perplexity for web-research enhanced analysis
            if PERPLEXITY_API_KEY:
                result = self.ai.call_perplexity(analysis_prompt, system_prompt)
            elif ANTHROPIC_API_KEY:
                result = self.ai.call_claude(analysis_prompt, system_prompt)
            elif OPENAI_API_KEY:
                result = self.ai.call_openai(analysis_prompt, system_prompt)
            else:
                return self._fallback_analysis(contact)

            # Parse JSON response
            content = result['content']
            # Extract JSON from response
            if '```json' in content:
                content = content.split('```json')[1].split('```')[0]
            elif '```' in content:
                content = content.split('```')[1].split('```')[0]

            analysis = json.loads(content.strip())
            analysis['ai_provider'] = 'perplexity' if PERPLEXITY_API_KEY else (
                'anthropic' if ANTHROPIC_API_KEY else 'openai'
            )
            analysis['analyzed_at'] = datetime.utcnow().isoformat()

            return analysis

        except Exception as e:
            logger.error(f"AI lead analysis failed: {str(e)}")
            return self._fallback_analysis(contact)

    def _build_analysis_prompt(self, contact: Dict) -> str:
        """Build prompt for lead analysis"""
        parts = [f"Analyze this business lead for financing potential:\n"]

        # Company info
        if contact.get('company_name'):
            parts.append(f"Company: {contact['company_name']}")
        if contact.get('industry'):
            parts.append(f"Industry: {contact['industry']}")
        if contact.get('state'):
            parts.append(f"Location: {contact.get('city', '')}, {contact['state']}")

        # Financial indicators
        if contact.get('revenue_reported'):
            parts.append(f"Revenue: {contact['revenue_reported']}")
        if contact.get('employees_reported'):
            parts.append(f"Employees: {contact['employees_reported']}")
        if contact.get('years_in_business_reported'):
            parts.append(f"Years in Business: {contact['years_in_business_reported']}")

        # Financing needs
        if contact.get('funding_purpose'):
            parts.append(f"Funding Purpose: {contact['funding_purpose']}")
        if contact.get('funding_amount_needed'):
            parts.append(f"Funding Amount Needed: ${contact['funding_amount_needed']:,.0f}")

        # Enriched data
        if contact.get('firmographics'):
            firm = contact['firmographics']
            if firm.get('growth_score'):
                parts.append(f"Growth Score: {firm['growth_score']}")
            if firm.get('funding_stage'):
                parts.append(f"Funding Stage: {firm['funding_stage']}")

        if contact.get('ucc_summary'):
            ucc = contact['ucc_summary']
            parts.append(f"UCC Filings: {ucc.get('total_filings', 0)} total, {ucc.get('active_filings', 0)} active")
            if ucc.get('has_equipment_financing'):
                parts.append("Has prior equipment financing")

        return "\n".join(parts)

    def _fallback_analysis(self, contact: Dict) -> Dict:
        """Provide basic analysis when AI is unavailable"""
        has_intent = bool(contact.get('funding_amount_needed') or contact.get('funding_purpose'))
        has_info = bool(contact.get('company_name') and contact.get('email'))

        if has_intent and has_info:
            qualification = 'qualified'
            likelihood = 65
        elif has_intent:
            qualification = 'needs_nurturing'
            likelihood = 45
        else:
            qualification = 'needs_nurturing'
            likelihood = 25

        return {
            'qualification_assessment': qualification,
            'financing_likelihood': likelihood,
            'recommended_products': ['Working Capital', 'Equipment Financing'],
            'key_insights': ['AI analysis unavailable - using rule-based assessment'],
            'conversation_starters': [
                f"I noticed your business in {contact.get('industry', 'your industry')}...",
                "Many businesses like yours have found financing helpful for..."
            ],
            'risk_factors': ['Limited data available for comprehensive analysis'],
            'next_best_action': 'Reach out to gather more information',
            'ai_provider': 'fallback',
            'analyzed_at': datetime.utcnow().isoformat()
        }

    def batch_analyze_leads(self, contacts: List[Dict],
                            max_concurrent: int = 5) -> List[Dict]:
        """Analyze multiple leads with rate limiting"""
        results = []
        for i, contact in enumerate(contacts):
            try:
                analysis = self.analyze_lead(contact)
                results.append({
                    'contact_id': contact.get('id'),
                    'company_name': contact.get('company_name'),
                    'analysis': analysis
                })

                # Rate limiting
                if i > 0 and i % max_concurrent == 0:
                    time.sleep(1)

            except Exception as e:
                logger.error(f"Failed to analyze contact {contact.get('id')}: {str(e)}")
                results.append({
                    'contact_id': contact.get('id'),
                    'error': str(e)
                })

        return results


# =============================================================================
# CONVERSATION ANALYZER
# =============================================================================

class ConversationAnalyzer:
    """
    Analyzes conversations to extract sentiment, intent, and insights
    """

    def __init__(self):
        self.ai = AIProvider()

    def analyze_conversation(self, messages: List[Dict]) -> Dict:
        """Analyze a conversation thread"""
        if not messages:
            return {'error': 'No messages to analyze'}

        conversation_text = self._format_conversation(messages)

        system_prompt = """You are an expert at analyzing business conversations. Analyze the conversation and return JSON with:
1. sentiment: overall sentiment (positive, neutral, negative)
2. sentiment_score: -100 to 100
3. intent: detected intent (interested, not_interested, needs_info, ready_to_buy, complaint)
4. topics: list of main topics discussed
5. objections: any objections or concerns raised
6. buying_signals: any positive buying signals
7. recommended_response: suggested next response
8. urgency_level: low, medium, high
9. summary: 1-2 sentence summary

Return ONLY valid JSON."""

        prompt = f"Analyze this business conversation:\n\n{conversation_text}"

        try:
            if ANTHROPIC_API_KEY:
                result = self.ai.call_claude(prompt, system_prompt)
            elif OPENAI_API_KEY:
                result = self.ai.call_openai(prompt, system_prompt)
            else:
                return self._fallback_conversation_analysis(messages)

            content = result['content']
            if '```json' in content:
                content = content.split('```json')[1].split('```')[0]
            elif '```' in content:
                content = content.split('```')[1].split('```')[0]

            return json.loads(content.strip())

        except Exception as e:
            logger.error(f"Conversation analysis failed: {str(e)}")
            return self._fallback_conversation_analysis(messages)

    def _format_conversation(self, messages: List[Dict]) -> str:
        """Format messages for analysis"""
        formatted = []
        for msg in messages[-20:]:  # Last 20 messages
            direction = msg.get('direction', 'unknown')
            content = msg.get('body', msg.get('message', ''))
            timestamp = msg.get('dateAdded', msg.get('timestamp', ''))
            formatted.append(f"[{direction}] {content}")
        return "\n".join(formatted)

    def _fallback_conversation_analysis(self, messages: List[Dict]) -> Dict:
        """Basic analysis when AI is unavailable"""
        return {
            'sentiment': 'neutral',
            'sentiment_score': 0,
            'intent': 'needs_info',
            'topics': [],
            'objections': [],
            'buying_signals': [],
            'recommended_response': 'Continue the conversation and gather more information',
            'urgency_level': 'medium',
            'summary': 'AI analysis unavailable',
            'ai_provider': 'fallback'
        }

    def detect_sentiment(self, text: str) -> Dict:
        """Quick sentiment detection for a single message"""
        # Simple keyword-based sentiment for fast processing
        positive_words = ['great', 'thanks', 'interested', 'yes', 'perfect', 'love', 'excited', 'helpful']
        negative_words = ['no', 'not', "don't", 'cancel', 'stop', 'unsubscribe', 'annoyed', 'problem']

        text_lower = text.lower()
        positive_count = sum(1 for w in positive_words if w in text_lower)
        negative_count = sum(1 for w in negative_words if w in text_lower)

        if positive_count > negative_count:
            return {'sentiment': 'positive', 'score': min(100, positive_count * 20)}
        elif negative_count > positive_count:
            return {'sentiment': 'negative', 'score': max(-100, negative_count * -20)}
        else:
            return {'sentiment': 'neutral', 'score': 0}


# =============================================================================
# LEAD RECOMMENDATION ENGINE
# =============================================================================

class LeadRecommendationEngine:
    """
    AI-powered recommendations for lead prioritization and actions
    """

    def __init__(self, db_session=None):
        self.db = db_session
        self.scoring_engine = LeadScoringEngine(db_session)
        self.analyzer = AILeadAnalyzer()

    def get_hot_leads(self, contacts: List[Dict], limit: int = 20) -> List[Dict]:
        """Get the hottest leads based on AI scoring"""
        scored_leads = []

        for contact in contacts:
            try:
                score_result = self.scoring_engine.calculate_composite_score(contact)
                scored_leads.append({
                    **contact,
                    'lead_score': score_result
                })
            except Exception as e:
                logger.error(f"Error scoring contact {contact.get('id')}: {str(e)}")

        # Sort by composite score descending
        scored_leads.sort(key=lambda x: x['lead_score']['composite_score'], reverse=True)

        return scored_leads[:limit]

    def get_daily_priorities(self, contacts: List[Dict], max_leads: int = 10) -> Dict:
        """Get prioritized list of leads to contact today"""
        hot_leads = self.get_hot_leads(contacts, limit=50)

        # Categorize by recommended action
        to_call = []
        to_email = []
        to_nurture = []

        for lead in hot_leads:
            score = lead['lead_score']['composite_score']
            has_phone = bool(lead.get('phone') or lead.get('mobile'))
            has_email = bool(lead.get('email'))

            if score >= 70 and has_phone:
                to_call.append(lead)
            elif score >= 50 and has_email:
                to_email.append(lead)
            else:
                to_nurture.append(lead)

        return {
            'date': datetime.utcnow().strftime('%Y-%m-%d'),
            'call_list': to_call[:max_leads // 2],
            'email_list': to_email[:max_leads // 2],
            'nurture_list': to_nurture[:max_leads],
            'total_hot_leads': len(hot_leads),
            'summary': {
                'high_priority': len([l for l in hot_leads if l['lead_score']['priority_rank'] == 1]),
                'medium_priority': len([l for l in hot_leads if l['lead_score']['priority_rank'] in [2, 3]]),
                'low_priority': len([l for l in hot_leads if l['lead_score']['priority_rank'] in [4, 5]])
            }
        }

    def suggest_next_action(self, contact: Dict) -> Dict:
        """Suggest the best next action for a specific lead"""
        score_result = self.scoring_engine.calculate_composite_score(contact)

        # Determine action based on score and available info
        score = score_result['composite_score']
        has_phone = bool(contact.get('phone') or contact.get('mobile'))
        has_email = bool(contact.get('email'))

        if score >= 80 and has_phone:
            action = 'call'
            reason = 'High-scoring lead with phone available'
            priority = 'urgent'
        elif score >= 70:
            action = 'call' if has_phone else 'email'
            reason = 'Strong financing signals detected'
            priority = 'high'
        elif score >= 50:
            action = 'email'
            reason = 'Good potential - needs more engagement'
            priority = 'medium'
        else:
            action = 'nurture'
            reason = 'Add to nurture campaign for long-term development'
            priority = 'low'

        # Generate personalized message suggestion
        message_suggestion = self._generate_outreach_suggestion(contact, action)

        return {
            'action': action,
            'reason': reason,
            'priority': priority,
            'lead_score': score_result,
            'message_suggestion': message_suggestion,
            'best_time_to_contact': self._suggest_contact_time(contact)
        }

    def _generate_outreach_suggestion(self, contact: Dict, action: str) -> str:
        """Generate a personalized outreach message"""
        company = contact.get('company_name', 'your company')
        industry = contact.get('industry', '')
        purpose = contact.get('funding_purpose', '')
        amount = contact.get('funding_amount_needed')

        if action == 'call':
            if purpose:
                return f"Hi, I'm reaching out about {company}'s {purpose} financing needs. Do you have a few minutes to discuss options?"
            else:
                return f"Hi, I'm calling about financing opportunities for {company}. Many businesses in {industry or 'your industry'} have found our solutions helpful."

        elif action == 'email':
            if purpose and amount:
                return f"Subject: {purpose.title()} Financing for {company}\n\nI noticed {company} is looking for ${amount:,.0f} in {purpose} financing. I'd love to share some options that might be a great fit."
            else:
                return f"Subject: Financing Options for {company}\n\nI wanted to reach out about business financing solutions that might benefit {company}."

        else:
            return f"Add to nurture sequence: Send educational content about {industry or 'business'} financing trends."

    def _suggest_contact_time(self, contact: Dict) -> str:
        """Suggest best time to contact based on location/industry"""
        state = contact.get('state', '')

        # Simple timezone estimation
        west_coast = ['CA', 'OR', 'WA', 'NV', 'AZ']
        mountain = ['CO', 'UT', 'MT', 'ID', 'NM', 'WY']

        if state in west_coast:
            return "10:00 AM - 11:00 AM PT (business hours)"
        elif state in mountain:
            return "9:00 AM - 10:00 AM MT (business hours)"
        else:
            return "9:00 AM - 10:00 AM ET (business hours)"


# =============================================================================
# SINGLETON INSTANCES
# =============================================================================

_scoring_engine = None
_lead_analyzer = None
_recommendation_engine = None

def get_scoring_engine(db_session=None) -> LeadScoringEngine:
    global _scoring_engine
    if _scoring_engine is None:
        _scoring_engine = LeadScoringEngine(db_session)
    return _scoring_engine

def get_lead_analyzer() -> AILeadAnalyzer:
    global _lead_analyzer
    if _lead_analyzer is None:
        _lead_analyzer = AILeadAnalyzer()
    return _lead_analyzer

def get_recommendation_engine(db_session=None) -> LeadRecommendationEngine:
    global _recommendation_engine
    if _recommendation_engine is None:
        _recommendation_engine = LeadRecommendationEngine(db_session)
    return _recommendation_engine
