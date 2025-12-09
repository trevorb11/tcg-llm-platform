# AI-Powered Financing CRM

## Overview

This is an AI-powered financing CRM platform designed for enriched lead data with multiple data sources. The system provides intelligent scoring and segmentation capabilities for financing leads.

## Tech Stack

- **Backend**: Flask (Python 3.12)
- **Database**: PostgreSQL with SQLAlchemy ORM
- **Production Server**: Gunicorn

## Project Structure

```
├── main.py                 # Flask application entry point
├── app/
│   └── models/
│       └── __init__.py     # SQLAlchemy models (all database tables)
├── database/
│   └── schema.sql          # Raw SQL schema reference
├── docs/
│   └── database-erd.md     # Database entity relationship documentation
```

## Key Features

- **Lead Enrichment**: Firmographics, UCC filings, business credit, intent signals
- **AI Scoring**: Financing readiness scores, credit estimates, priority rankings
- **Smart Segmentation**: Dynamic segments based on enriched data
- **GHL Integration**: GoHighLevel sync for workflows and campaigns

## Database Models

Core tables include:
- `contacts` - Master contact/company table
- `firmographics` - Company demographic data
- `ucc_filings` - Uniform Commercial Code filings
- `ucc_summary` - Aggregated UCC analysis
- `business_credit` - Credit bureau data
- `sos_registrations` - Secretary of State data
- `intent_signals` - Buying intent signals
- `trigger_events` - Business events
- `segments` - AI-created segments
- `campaigns` - Marketing campaigns
- `users` - Platform users

## API Endpoints

- `GET /` - Dashboard homepage
- `GET /api/health` - Health check with database status
- `GET /api/contacts` - List contacts with AI scores
- `GET /api/segments` - List active segments
- `GET /api/campaigns` - List recent campaigns

## Running the Application

Development:
```bash
python main.py
```

Production:
```bash
gunicorn --bind 0.0.0.0:5000 --reuse-port main:app
```

## Environment Variables

- `DATABASE_URL` - PostgreSQL connection string (auto-configured by Replit)
- `SECRET_KEY` - Flask secret key for sessions
