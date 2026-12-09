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
