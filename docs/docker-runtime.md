# Docker Runtime

Travel Mate MVP can run locally with the API and a development Keycloak instance.

## Start

```bash
docker compose up --build
```

Services:

- API: http://localhost:8000
- Swagger UI: http://localhost:8000/docs
- Keycloak: http://localhost:8080
- Keycloak admin: `admin` / `admin`
- Demo user: `demo` / `demo`

The compose stack imports `docker/keycloak/travel-mate-realm.json` on first Keycloak startup. It creates the `travel-mate` realm, `travel-mate-api` public client, `itinerary:generate` client role, and a demo user with that role.

## Demo Token

```bash
TOKEN=$(
  curl -s -X POST "http://localhost:8080/realms/travel-mate/protocol/openid-connect/token" \
    -H "Content-Type: application/x-www-form-urlencoded" \
    -d "client_id=travel-mate-api" \
    -d "grant_type=password" \
    -d "username=demo" \
    -d "password=demo" \
  | python -c 'import json, sys; print(json.load(sys.stdin)["access_token"])'
)
```

## API Call

```bash
curl -s -X POST "http://localhost:8000/api/v1/itineraries/generate" \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "Content-Type: application/json" \
  -d '{
    "cities": [
      {
        "code": "tokyo",
        "stayDays": 3,
        "base": {
          "name": "Shibuya accommodation",
          "areaTag": "shibuya",
          "latitude": 35.658,
          "longitude": 139.7016
        }
      }
    ],
    "interests": ["food", "shopping", "culture"],
    "travelIntensity": "normal"
  }'
```
