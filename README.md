## Live API & Architecture (ap-south-1)

- **Base URL:** https://3bbe72rgna.execute-api.ap-south-1.amazonaws.com
- **Flow:** API Gateway -> Lambda -> DynamoDB -> EventBridge -> AlertDispatcher -> SNS

### Routes
- `GET /journeys` — List registered journeys (`FogMode-JourneyHandler`)
- `POST /journeys` — Register a passenger journey (`FogMode-JourneyHandler`)
- `POST /updates` — Ingest fog/delay update, store in DynamoDB, emit event (`FogMode-IngestUpdate`)

### Quick Demo Commands
```powershell
$baseUrl = "[https://3bbe72rgna.execute-api.ap-south-1.amazonaws.com](https://3bbe72rgna.execute-api.ap-south-1.amazonaws.com)"
Invoke-RestMethod -Method Get -Uri "$baseUrl/journeys"

$journeyBody = '{"trainNo":"12627","email":"sanju09sachu04@gmail.com","origin":"SBC","destination":"NDLS"}'
Invoke-RestMethod -Method Post -Uri "$baseUrl/journeys" -ContentType "application/json" -Body $journeyBody

$updateBody = '{"trainNo":"12627","delayMinutes":45,"fogLevel":"DENSE","station":"KJM"}'
Invoke-RestMethod -Method Post -Uri "$baseUrl/updates" -ContentType "application/json" -Body $updateBody