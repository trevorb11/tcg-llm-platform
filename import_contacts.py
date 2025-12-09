import os
import openpyxl
from decimal import Decimal
from datetime import datetime
from app.models import db, Contact
from flask import Flask

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db.init_app(app)

def parse_decimal(value):
    if value is None or value == '' or value == 'N/A':
        return None
    try:
        if isinstance(value, str):
            value = value.replace('$', '').replace(',', '').strip()
        return Decimal(str(value))
    except:
        return None

def parse_int(value, max_val=100):
    if value is None or value == '' or value == 'N/A':
        return None
    try:
        num = int(float(str(value)))
        return num if num <= max_val else None
    except:
        return None

def safe_str(value, max_len=255):
    if value is None:
        return None
    s = str(value).strip()
    return s[:max_len] if s else None

def parse_tags(value):
    if value is None or value == '':
        return None
    try:
        tags = [t.strip() for t in str(value).split(',') if t.strip()]
        return tags if tags else None
    except:
        return None

def import_contacts():
    print("Loading Excel file...")
    wb = openpyxl.load_workbook(
        'attached_assets/Master_All_Contacts_SCORED_1765269462127.xlsx',
        read_only=True,
        data_only=True
    )
    sheet = wb.active
    
    headers = [cell.value for cell in list(sheet.iter_rows(min_row=1, max_row=1))[0]]
    col_map = {name: idx for idx, name in enumerate(headers)}
    
    print(f"Found {sheet.max_row - 1} contacts to import")
    
    batch_size = 500
    contacts_batch = []
    total_imported = 0
    
    for row_num, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
        try:
            contact = Contact(
                ghl_contact_id=safe_str(row[col_map.get('Contact Id')], 100),
                first_name=safe_str(row[col_map.get('First Name')], 100),
                last_name=safe_str(row[col_map.get('Last Name')], 100),
                email=safe_str(row[col_map.get('Email')] or row[col_map.get('Email Address')], 255),
                phone=safe_str(row[col_map.get('Phone')], 50),
                
                company_name=safe_str(row[col_map.get('Company Name')] or row[col_map.get('Business Name')], 255),
                dba_name=safe_str(row[col_map.get('Doing Business As')], 255),
                website=safe_str(row[col_map.get('Website')], 255),
                
                address_line1=safe_str(row[col_map.get('Street address')], 255),
                city=safe_str(row[col_map.get('City_Final')] or row[col_map.get('City')], 100),
                state=safe_str(row[col_map.get('State_Final')] or row[col_map.get('State')], 50),
                
                industry=safe_str(row[col_map.get('Industry Claude')] or row[col_map.get('Industry')] or row[col_map.get('Industry Dropdown')], 100),
                
                revenue_reported=safe_str(row[col_map.get('Annual Revenue')] or row[col_map.get('Monthly Revenue')], 50),
                years_in_business_reported=parse_int(row[col_map.get('Years in Business')]),
                funding_purpose=safe_str(row[col_map.get('Purpose Of Funds')], 100),
                funding_amount_needed=parse_decimal(row[col_map.get('Amount Requested*')]),
                
                lead_source=safe_str(row[col_map.get('Source')], 100),
                
                ai_financing_readiness_score=parse_decimal(row[col_map.get('Priority_Score')]),
                ai_intent_score=parse_decimal(row[col_map.get('Funding_Intent_Score')]),
                ai_credit_estimate_score=parse_decimal(row[col_map.get('Contact_Quality_Score')]),
                
                ai_segment_tags=parse_tags(row[col_map.get('Segment_Tags')]),
                ghl_tags=parse_tags(row[col_map.get('Tags')]),
                
                status='new',
                enrichment_status='complete'
            )
            contacts_batch.append(contact)
            
            if len(contacts_batch) >= batch_size:
                db.session.bulk_save_objects(contacts_batch)
                db.session.commit()
                total_imported += len(contacts_batch)
                print(f"Imported {total_imported:,} contacts...")
                contacts_batch = []
                
        except Exception as e:
            print(f"Error on row {row_num}: {e}")
            continue
    
    if contacts_batch:
        db.session.bulk_save_objects(contacts_batch)
        db.session.commit()
        total_imported += len(contacts_batch)
    
    print(f"\nImport complete! Total contacts imported: {total_imported:,}")
    wb.close()

def import_remaining():
    print("Importing remaining contacts...")
    wb = openpyxl.load_workbook(
        'attached_assets/Master_All_Contacts_SCORED_1765269462127.xlsx',
        read_only=True,
        data_only=True
    )
    sheet = wb.active
    
    headers = [cell.value for cell in list(sheet.iter_rows(min_row=1, max_row=1))[0]]
    col_map = {name: idx for idx, name in enumerate(headers)}
    
    existing_ids = set(c.ghl_contact_id for c in Contact.query.with_entities(Contact.ghl_contact_id).all() if c.ghl_contact_id)
    print(f"Found {len(existing_ids):,} existing contacts")
    
    batch_size = 500
    contacts_batch = []
    total_imported = 0
    skipped = 0
    
    for row_num, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
        ghl_id = safe_str(row[col_map.get('Contact Id')], 100)
        if ghl_id in existing_ids:
            skipped += 1
            continue
            
        try:
            contact = Contact(
                ghl_contact_id=ghl_id,
                first_name=safe_str(row[col_map.get('First Name')], 100),
                last_name=safe_str(row[col_map.get('Last Name')], 100),
                email=safe_str(row[col_map.get('Email')] or row[col_map.get('Email Address')], 255),
                phone=safe_str(row[col_map.get('Phone')], 50),
                company_name=safe_str(row[col_map.get('Company Name')] or row[col_map.get('Business Name')], 255),
                dba_name=safe_str(row[col_map.get('Doing Business As')], 255),
                website=safe_str(row[col_map.get('Website')], 255),
                address_line1=safe_str(row[col_map.get('Street address')], 255),
                city=safe_str(row[col_map.get('City_Final')] or row[col_map.get('City')], 100),
                state=safe_str(row[col_map.get('State_Final')] or row[col_map.get('State')], 50),
                industry=safe_str(row[col_map.get('Industry Claude')] or row[col_map.get('Industry')] or row[col_map.get('Industry Dropdown')], 100),
                revenue_reported=safe_str(row[col_map.get('Annual Revenue')] or row[col_map.get('Monthly Revenue')], 50),
                years_in_business_reported=parse_int(row[col_map.get('Years in Business')]),
                funding_purpose=safe_str(row[col_map.get('Purpose Of Funds')], 100),
                funding_amount_needed=parse_decimal(row[col_map.get('Amount Requested*')]),
                lead_source=safe_str(row[col_map.get('Source')], 100),
                ai_financing_readiness_score=parse_decimal(row[col_map.get('Priority_Score')]),
                ai_intent_score=parse_decimal(row[col_map.get('Funding_Intent_Score')]),
                ai_credit_estimate_score=parse_decimal(row[col_map.get('Contact_Quality_Score')]),
                ai_segment_tags=parse_tags(row[col_map.get('Segment_Tags')]),
                ghl_tags=parse_tags(row[col_map.get('Tags')]),
                status='new',
                enrichment_status='complete'
            )
            contacts_batch.append(contact)
            existing_ids.add(ghl_id)
            
            if len(contacts_batch) >= batch_size:
                db.session.bulk_save_objects(contacts_batch)
                db.session.commit()
                total_imported += len(contacts_batch)
                print(f"Imported {total_imported:,} new contacts...")
                contacts_batch = []
                
        except Exception as e:
            print(f"Error on row {row_num}: {e}")
            db.session.rollback()
            continue
    
    if contacts_batch:
        db.session.bulk_save_objects(contacts_batch)
        db.session.commit()
        total_imported += len(contacts_batch)
    
    print(f"\nImport complete! New contacts imported: {total_imported:,}, Skipped: {skipped:,}")
    wb.close()

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        existing = Contact.query.count()
        if existing >= 183000:
            print(f"Database has {existing:,} contacts. Import complete.")
        elif existing > 0:
            print(f"Database has {existing:,} contacts. Importing remaining...")
            import_remaining()
        else:
            import_contacts()
