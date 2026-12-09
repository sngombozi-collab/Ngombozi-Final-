from app import app


def test_health_is_live():
    client = app.test_client()
    response = client.get('/health')
    assert response.status_code == 200
    assert response.get_json()['ok'] is True


def test_status_reports_v1_foundation():
    client = app.test_client()
    response = client.get('/api/v1/status')
    assert response.status_code == 200
    assert response.get_json()['api_version'] == 'v1'


def test_registration_rejects_short_username_without_database():
    client = app.test_client()
    response = client.post('/api/v1/register', json={
        'username': 'ab', 'password': 'password123'
    })
    assert response.status_code == 400


def test_login_requires_credentials_without_database():
    client = app.test_client()
    response = client.post('/api/login', json={})
    assert response.status_code == 400


def test_account_routes_are_registered():
    client = app.test_client()
    paths = {rule.rule for rule in app.url_map.iter_rules()}
    assert '/api/v1/register' in paths
    assert '/api/v1/login' in paths
    assert '/api/v1/notifications' in paths
    assert '/api/v1/watch-history' in paths
    assert '/api/v1/activity' in paths


def test_user_services_require_authentication():
    client = app.test_client()
    response = client.get('/api/v1/notifications')
    assert response.status_code == 401
