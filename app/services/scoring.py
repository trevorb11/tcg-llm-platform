"""
Health Scoring Service
Calculates financing readiness scores based on multiple data sources
"""

from datetime import datetime
from decimal import Decimal
import re


def calculate_health_score(contact, db):
    """
    Calculate comprehensive health/financing readiness score for a contact.

    Scoring Formula:
    - Base Score: 50 points
    - Firmographics: up to +25 points
    - UCC Analysis: up to +20 points
    - Credit Signals: up to +15 points
    - Intent Signals: up to +15 points
    - Trigger Events: up to +10 points
    - Ratings (Google, BBB): up to +5 points
    - Negative Adjustments: up to -40 points

    Final score: 0-100 scale
    """
    from app.models import Firmographic, UCCFiling, UCCSummary, BusinessCredit, IntentSignal, TriggerEvent, IndustryData

    score_breakdown = {
        'base': 50,
        'firmographics': 0,
        'ucc': 0,
        'credit': 0,
        'intent': 0,
        'triggers': 0,
        'ratings': 0,
        'adjustments': 0
    }

    notes = []

    # =========================================================================
    # FIRMOGRAPHICS SCORING (up to +25 points)
    # =========================================================================
    latest_firmo = contact.firmographics.order_by(Firmographic.data_retrieved_at.desc()).first()

    if latest_firmo:
        # Revenue scoring (up to 10 points)
        if latest_firmo.revenue_exact:
            revenue = float(latest_firmo.revenue_exact)
            if revenue >= 10000000:  # $10M+
                score_breakdown['firmographics'] += 10
                notes.append('Strong revenue ($10M+)')
            elif revenue >= 5000000:  # $5M+
                score_breakdown['firmographics'] += 8
            elif revenue >= 1000000:  # $1M+
                score_breakdown['firmographics'] += 6
            elif revenue >= 500000:  # $500K+
                score_breakdown['firmographics'] += 4
            elif revenue >= 100000:  # $100K+
                score_breakdown['firmographics'] += 2
        elif latest_firmo.revenue_range:
            # Parse revenue range
            if any(x in latest_firmo.revenue_range.lower() for x in ['10m', '10 million', '$10']):
                score_breakdown['firmographics'] += 8
            elif any(x in latest_firmo.revenue_range.lower() for x in ['5m', '5 million', '$5']):
                score_breakdown['firmographics'] += 6
            elif any(x in latest_firmo.revenue_range.lower() for x in ['1m', '1 million', '$1']):
                score_breakdown['firmographics'] += 4

        # Employee count scoring (up to 5 points)
        if latest_firmo.employee_count:
            if latest_firmo.employee_count >= 100:
                score_breakdown['firmographics'] += 5
            elif latest_firmo.employee_count >= 50:
                score_breakdown['firmographics'] += 4
            elif latest_firmo.employee_count >= 20:
                score_breakdown['firmographics'] += 3
            elif latest_firmo.employee_count >= 10:
                score_breakdown['firmographics'] += 2
            elif latest_firmo.employee_count >= 5:
                score_breakdown['firmographics'] += 1

        # Years in business scoring (up to 5 points)
        years = latest_firmo.company_age_years or latest_firmo.year_founded
        if years:
            if isinstance(years, int) and years < 100:
                # It's company age
                age = years
            else:
                # It's founding year
                age = datetime.now().year - years

            if age >= 10:
                score_breakdown['firmographics'] += 5
                notes.append('Established business (10+ years)')
            elif age >= 5:
                score_breakdown['firmographics'] += 4
            elif age >= 3:
                score_breakdown['firmographics'] += 3
            elif age >= 2:
                score_breakdown['firmographics'] += 2
            elif age >= 1:
                score_breakdown['firmographics'] += 1

        # Growth indicators (up to 5 points)
        if latest_firmo.growth_score and latest_firmo.growth_score > 50:
            score_breakdown['firmographics'] += 3
            notes.append('Growth signals detected')
        if latest_firmo.hiring_velocity and latest_firmo.hiring_velocity > 0:
            score_breakdown['firmographics'] += 2
            notes.append('Active hiring')

    # Also check contact's reported data if no firmographics
    else:
        if contact.revenue_reported:
            try:
                revenue_str = str(contact.revenue_reported).replace('$', '').replace(',', '').lower()
                if 'm' in revenue_str or 'million' in revenue_str:
                    score_breakdown['firmographics'] += 5
                elif 'k' in revenue_str:
                    score_breakdown['firmographics'] += 2
            except:
                pass

        if contact.employees_reported:
            try:
                emp = int(str(contact.employees_reported).replace('+', '').split('-')[0])
                if emp >= 50:
                    score_breakdown['firmographics'] += 4
                elif emp >= 20:
                    score_breakdown['firmographics'] += 3
                elif emp >= 10:
                    score_breakdown['firmographics'] += 2
            except:
                pass

        if contact.years_in_business_reported:
            if contact.years_in_business_reported >= 5:
                score_breakdown['firmographics'] += 4
            elif contact.years_in_business_reported >= 2:
                score_breakdown['firmographics'] += 2

    # =========================================================================
    # UCC ANALYSIS SCORING (up to +20 points)
    # =========================================================================
    ucc_summary = contact.ucc_summary

    if ucc_summary:
        # Has financing history (good sign) - up to 10 points
        if ucc_summary.total_filings and ucc_summary.total_filings > 0:
            score_breakdown['ucc'] += 5
            notes.append(f'{ucc_summary.total_filings} UCC filings found')

            # Bank relationship is positive
            if ucc_summary.has_bank_relationship:
                score_breakdown['ucc'] += 5
                notes.append('Bank relationship established')
            elif ucc_summary.has_equipment_financing:
                score_breakdown['ucc'] += 3
                notes.append('Equipment financing history')

            # Lender diversity (up to 5 points)
            if ucc_summary.lender_diversity_score:
                if ucc_summary.lender_diversity_score >= 70:
                    score_breakdown['ucc'] += 5
                elif ucc_summary.lender_diversity_score >= 50:
                    score_breakdown['ucc'] += 3
                elif ucc_summary.lender_diversity_score >= 30:
                    score_breakdown['ucc'] += 2

            # Recent activity (up to 5 points)
            if ucc_summary.days_since_last_filing:
                if ucc_summary.days_since_last_filing <= 180:
                    score_breakdown['ucc'] += 5
                    notes.append('Recent financing activity')
                elif ucc_summary.days_since_last_filing <= 365:
                    score_breakdown['ucc'] += 3
                elif ucc_summary.days_since_last_filing <= 730:
                    score_breakdown['ucc'] += 1

            # Negative: stacking risk
            if ucc_summary.stacking_risk_score and ucc_summary.stacking_risk_score >= 70:
                score_breakdown['adjustments'] -= 10
                notes.append('WARNING: High stacking risk')
            elif ucc_summary.has_alternative_lending:
                score_breakdown['adjustments'] -= 5
                notes.append('MCA/alternative lending detected')

    # =========================================================================
    # CREDIT SIGNALS SCORING (up to +15 points)
    # =========================================================================
    latest_credit = contact.business_credits.order_by(BusinessCredit.report_date.desc()).first()

    if latest_credit:
        # Primary score (up to 8 points)
        if latest_credit.primary_score:
            if latest_credit.primary_score >= 80:
                score_breakdown['credit'] += 8
                notes.append('Excellent business credit')
            elif latest_credit.primary_score >= 70:
                score_breakdown['credit'] += 6
            elif latest_credit.primary_score >= 60:
                score_breakdown['credit'] += 4
            elif latest_credit.primary_score >= 50:
                score_breakdown['credit'] += 2

        # Payment behavior (up to 4 points)
        if latest_credit.payment_trend == 'improving':
            score_breakdown['credit'] += 4
            notes.append('Improving payment trend')
        elif latest_credit.payment_trend == 'stable':
            score_breakdown['credit'] += 2

        # Trade lines (up to 3 points)
        if latest_credit.trade_lines_count:
            if latest_credit.trade_lines_count >= 10:
                score_breakdown['credit'] += 3
            elif latest_credit.trade_lines_count >= 5:
                score_breakdown['credit'] += 2
            elif latest_credit.trade_lines_count >= 2:
                score_breakdown['credit'] += 1

        # Negative: public records
        if latest_credit.bankruptcies and latest_credit.bankruptcies > 0:
            score_breakdown['adjustments'] -= 20
            notes.append('WARNING: Bankruptcy on record')
        if latest_credit.tax_liens and latest_credit.tax_liens > 0:
            score_breakdown['adjustments'] -= 10
            notes.append('WARNING: Tax liens')
        if latest_credit.judgments and latest_credit.judgments > 0:
            score_breakdown['adjustments'] -= 5
            notes.append('Judgments on record')

    # =========================================================================
    # INTENT SIGNALS SCORING (up to +15 points)
    # =========================================================================
    intent_signals = contact.intent_signals.filter(IntentSignal.is_financing_related == True).all()

    if intent_signals:
        max_surge = max((s.surge_score or 0) for s in intent_signals)

        if max_surge >= 80:
            score_breakdown['intent'] += 15
            notes.append('HIGH financing intent detected')
        elif max_surge >= 60:
            score_breakdown['intent'] += 10
            notes.append('Moderate financing intent')
        elif max_surge >= 40:
            score_breakdown['intent'] += 5
        elif max_surge >= 20:
            score_breakdown['intent'] += 2

    # Also check contact's ai_intent_score if available
    if contact.ai_intent_score and not intent_signals:
        intent = float(contact.ai_intent_score)
        if intent >= 80:
            score_breakdown['intent'] += 12
        elif intent >= 60:
            score_breakdown['intent'] += 8
        elif intent >= 40:
            score_breakdown['intent'] += 4

    # =========================================================================
    # TRIGGER EVENTS SCORING (up to +10 points)
    # =========================================================================
    recent_events = contact.trigger_events.filter(
        TriggerEvent.financing_relevance_score >= 50
    ).order_by(TriggerEvent.event_date.desc()).limit(10).all()

    if recent_events:
        max_relevance = max((e.financing_relevance_score or 0) for e in recent_events)

        if max_relevance >= 85:
            score_breakdown['triggers'] += 10
            notes.append('Strong financing trigger events')
        elif max_relevance >= 70:
            score_breakdown['triggers'] += 7
        elif max_relevance >= 50:
            score_breakdown['triggers'] += 4

        # Government contracts are strong signals
        gov_contracts = [e for e in recent_events if e.event_type == 'government_contract']
        if gov_contracts:
            score_breakdown['triggers'] += 3
            notes.append(f'{len(gov_contracts)} government contracts found')

    # =========================================================================
    # RATINGS SCORING (up to +5 points)
    # =========================================================================
    industry_data = contact.industry_data.order_by(IndustryData.data_retrieved_at.desc()).first()

    if industry_data:
        # Google rating
        if industry_data.google_rating:
            rating = float(industry_data.google_rating)
            if rating >= 4.5:
                score_breakdown['ratings'] += 3
                notes.append(f'Excellent Google rating ({rating})')
            elif rating >= 4.0:
                score_breakdown['ratings'] += 2
            elif rating >= 3.5:
                score_breakdown['ratings'] += 1
            elif rating < 2.5:
                score_breakdown['adjustments'] -= 2
                notes.append('Poor Google rating')

        # BBB rating
        if industry_data.bbb_rating:
            bbb = industry_data.bbb_rating.upper()
            if bbb in ['A+', 'A']:
                score_breakdown['ratings'] += 2
                notes.append(f'BBB Rating: {bbb}')
            elif bbb in ['A-', 'B+', 'B']:
                score_breakdown['ratings'] += 1
            elif bbb in ['D', 'D-', 'F']:
                score_breakdown['adjustments'] -= 3
                notes.append(f'Poor BBB rating: {bbb}')

    # =========================================================================
    # CALCULATE FINAL SCORE
    # =========================================================================

    # Sum all components
    raw_score = (
        score_breakdown['base'] +
        score_breakdown['firmographics'] +
        score_breakdown['ucc'] +
        score_breakdown['credit'] +
        score_breakdown['intent'] +
        score_breakdown['triggers'] +
        score_breakdown['ratings'] +
        score_breakdown['adjustments']
    )

    # Clamp to 0-100
    final_score = max(0, min(100, raw_score))

    # Determine grade
    if final_score >= 80:
        grade = 'A'
    elif final_score >= 60:
        grade = 'B'
    elif final_score >= 40:
        grade = 'C'
    elif final_score >= 20:
        grade = 'D'
    else:
        grade = 'F'

    # Update contact
    contact.ai_financing_readiness_score = Decimal(str(final_score))

    # Calculate priority rank (lower is better)
    # Based on score and intent
    priority = 100 - final_score
    if score_breakdown['intent'] >= 10:
        priority -= 10  # Boost high intent contacts
    contact.ai_priority_rank = max(1, int(priority))

    try:
        db.session.commit()
    except:
        db.session.rollback()

    return {
        'success': True,
        'contact_id': str(contact.id),
        'company_name': contact.company_name,
        'final_score': final_score,
        'health_grade': grade,
        'priority_rank': contact.ai_priority_rank,
        'breakdown': score_breakdown,
        'notes': notes
    }


def batch_calculate_scores(contacts, db):
    """Calculate scores for a batch of contacts"""
    results = []
    successful = 0
    failed = 0

    for contact in contacts:
        try:
            result = calculate_health_score(contact, db)
            results.append(result)
            if result.get('success'):
                successful += 1
            else:
                failed += 1
        except Exception as e:
            failed += 1
            results.append({
                'success': False,
                'contact_id': str(contact.id),
                'error': str(e)
            })

    return {
        'total_processed': len(contacts),
        'successful': successful,
        'failed': failed,
        'results': results
    }


def get_score_distribution(db):
    """Get distribution of scores across all contacts"""
    from app.models import Contact

    total = Contact.query.filter_by(is_deleted=False).count()

    distribution = {
        'A': Contact.query.filter(
            Contact.is_deleted == False,
            Contact.ai_financing_readiness_score >= 80
        ).count(),
        'B': Contact.query.filter(
            Contact.is_deleted == False,
            Contact.ai_financing_readiness_score >= 60,
            Contact.ai_financing_readiness_score < 80
        ).count(),
        'C': Contact.query.filter(
            Contact.is_deleted == False,
            Contact.ai_financing_readiness_score >= 40,
            Contact.ai_financing_readiness_score < 60
        ).count(),
        'D': Contact.query.filter(
            Contact.is_deleted == False,
            Contact.ai_financing_readiness_score >= 20,
            Contact.ai_financing_readiness_score < 40
        ).count(),
        'F': Contact.query.filter(
            Contact.is_deleted == False,
            Contact.ai_financing_readiness_score < 20
        ).count(),
        'unscored': Contact.query.filter(
            Contact.is_deleted == False,
            Contact.ai_financing_readiness_score.is_(None)
        ).count()
    }

    return {
        'total_contacts': total,
        'distribution': distribution,
        'percentages': {
            grade: round(count / total * 100, 1) if total > 0 else 0
            for grade, count in distribution.items()
        }
    }
