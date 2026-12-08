"""Verify cross-module behavior in a fresh synthetic database."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract is required for the real OCR step")
def test_master_release_workflow(tmp_path):
    env = {
        **os.environ, "WELLNEXA_STATE": str(tmp_path), "WELLNEXA_TESTING": "1",
        "WELLNEXA_NO_WORKER": "1", "WELLNEXA_REQUIRE_VERIFIED_EMAIL": "1",
        "WELLNEXA_ENV": "local", "WELLNEXA_DEMO": "0", "RENDER": "",
        "DATABASE_URL": "", "SUPABASE_DB_URL": "", "POSTGRES_URL": "",
        "SUPABASE_URL": "", "SUPABASE_SERVICE_ROLE_KEY": "",
        "FRONTEND_URL": "https://master-release.example.test",
    }
    code = """
import sys
from unittest.mock import patch
sys.path.insert(0, 'tests')
from backend import email_service, food_barcode
from backend.main import app
from postgres_proposal_flows import proposal_flows, result
sent = {}
def send(to, kind, token, origin, role):
    assert kind == 'verify_email'
    assert origin == 'https://master-release.example.test'
    sent[to] = (token, role)
    return True
def verify(client, account):
    assert account['verification_email_requested'] is True
    assert account['email_verified'] is False
    assert sent[account['email']][1] == account['role']
    route = '/api/health/workspace' if account['role'] == 'patient' else '/api/doctor/profile'
    result(client.get(route), 403)
    result(client.post('/api/auth/verify-email/confirm', json={'token': sent[account['email']][0]}))
    assert result(client.get('/api/auth/me'))['email_verified'] is True
def catalog(code):
    return {'status': 1, 'product': {'code': code, 'product_name': 'Synthetic packaged food', 'serving_size': '40 g',
        'nutriments': {'energy-kcal_100g': 200, 'proteins_100g': 5, 'carbohydrates_100g': 25, 'fat_100g': 8}}}
with patch.object(email_service, 'send_account_mail', send), patch.object(food_barcode, '_read_product', catalog):
    proposal_flows(app, verify=verify, packaged_food=True)
"""
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=100)
    assert result.returncode == 0, result.stdout + result.stderr
