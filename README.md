# ❄️ Pala Alert

**Pala Alert (Pala means frost in Hindi)** is a frost early-warning system designed to help small farmers in India protect their crops from unexpected nighttime temperature drops.

## 🌾 The Problem

One clear, cold night can damage a standing crop. Generic weather forecasts provide temperature information, but they do not explain:

- Which of a farmer's fields is most vulnerable.
- How sensitive a crop is at its current growth stage.
- Which fields should receive protection first when labour is limited.
- What protective action the farmer should consider.

As my father is also a farmer, I have some understanding of how changing temperatures can affect crop growth. This inspired me to build a system that connects weather forecasts with field-level crop risk assessment.

## 💡 What Pala Alert Does

Pala Alert converts nighttime weather forecasts into field-specific frost-risk assessments and actionable alerts.

1. **Nighttime weather monitoring:** Fetches hourly weather forecasts for each registered field using Open-Meteo.
2. **Crop-specific risk assessment:** Evaluates frost risk based on crop type, growth stage and forecast minimum temperature.
3. **Weather adjustments:** Considers cloud cover, wind speed and low-lying field conditions.
4. **Protection prioritisation:** Uses a 0/1 knapsack algorithm to prioritise fields for protection according to estimated risk, value at risk and available labour.
5. **Farmer notifications:** Sends Hindi text and voice alerts through Telegram.
6. **Farmer and field registration:** Allows farmers to register their details and add fields with their crop, location, growth stage and area.
7. **Demo mode:** Allows simulated nighttime conditions to demonstrate how the system responds to different frost-risk scenarios without changing the live weather forecast.

## 🧠 How It Works

```text
Farmer Registration
        |
        v
Field Details and Location
        |
        v
Open-Meteo Night Forecast
        |
        v
Crop and Growth-Stage Risk Assessment
        |
        v
Weather and Field Adjustments
        |
        v
Field Risk Classification
        |
        v
0/1 Knapsack Protection Planning
        |
        v
Hindi Text and Voice Alert
        |
        v
Telegram Notification
```

## 🛠️ Technology Stack

### Backend
- Python 3.12
- AWS Lambda
- Amazon API Gateway (HTTP API)
- Amazon DynamoDB
- Amazon S3
- Amazon Polly
- Amazon Translate
- Amazon EventBridge Scheduler

### Frontend
- HTML
- CSS
- JavaScript

### Weather Data
- Open-Meteo Forecast API

### Algorithms
- Crop and growth-stage-based risk classification
- 0/1 Knapsack dynamic programming for protection prioritisation

### Development Tools
- AWS SAM
- AWS CLI
- Git and GitHub
- Visual Studio Code

## ☁️ AWS Architecture

Pala Alert uses AWS services to run its backend and notification workflow.

| AWS Service | Purpose |
|---|---|
| AWS Lambda | Runs API, scheduled assessment and Telegram webhook logic |
| API Gateway | Exposes HTTP API endpoints |
| DynamoDB | Stores farmer, field and alert information |
| Amazon S3 | Stores generated voice-alert audio |
| Amazon Polly | Converts Hindi alert text into speech |
| Amazon Translate | Supports translation functionality |
| EventBridge Scheduler | Triggers scheduled nighttime assessments |

The scheduled workflow checks registered farmers' fields and evaluates their frost risk. When the notification conditions are met, the system can send Telegram alerts.

## 📱 Telegram Notifications

Farmers can link their Telegram account to their registered Pala Alert profile by opening the Pala Alert bot and sending:

```text
/start FARMER_ID
```

The system can then deliver alerts to the linked Telegram account.

Alerts are designed to include:
- Frost-risk information.
- Expected nighttime minimum temperature.
- Recommended protective actions.
- Hindi text notification.
- Hindi voice notification.

## 🧪 Demo Mode

Pala Alert includes simulated weather scenarios to demonstrate how the risk-assessment system responds to changing nighttime conditions.

The demo scenarios include:
- **SAFE:** Normal conditions.
- **WATCH:** Conditions requiring monitoring.
- **DANGER:** Simulated severe cold conditions.

A simulated assessment is separate from the live forecast.

Where enabled in the deployed API, the demo alert action can also send the simulated warning to the registered farmer's linked Telegram account.

**Note:** A simulated forecast is used for demonstration only. It must not be presented as an actual weather warning.

## 🚀 Running the Project Locally

### Prerequisites

- Python 3.12
- AWS CLI
- AWS SAM CLI
- An AWS account configured with appropriate permissions
- Git

### 1. Clone the repository

```bash
git clone https://github.com/yashika777/pala-alert
cd PalaAlert
```

### 2. Set up the Python environment

```bash
python3.12 -m venv .venv312
source .venv312/bin/activate
```

Install the development dependencies required by the project and tests.

### 3. Validate and build the AWS application

```bash
sam validate --lint
sam build
```

### 4. Deploy to AWS

Configure AWS credentials using the AWS CLI, then run:

```bash
sam deploy --guided
```

Use the deployment parameters and secret values configured for your environment. Do not commit Telegram bot tokens, webhook secrets or AWS credentials to GitHub.

### 5. Run the frontend locally

Open another terminal:

```bash
cd Frontend
python3 -m http.server 5501
```

Open the application at:

```text
http://localhost:5501
```

## 🧪 Testing

The backend includes automated tests for risk assessment, field evaluation, protection planning, notifications and API functionality.

Run the tests from the project root:

```bash
pytest
```

Telegram integration tests may require additional environment configuration and are not necessarily run as part of the default test suite.

## ⚠️ Assumptions and Limitations

- Crop temperature thresholds are starter values and require validation with farmers and local Krishi Vigyan Kendras (KVKs).
- Forecasts are estimates and can be inaccurate.
- Field-level recommendations depend on the accuracy of the registered crop, growth stage and location.
- The protection-prioritisation algorithm depends on estimated crop value and labour requirements.
- Recommendations are intended as decision-support guidance, not a replacement for professional agronomic advice.
- The current demonstration does not implement production-grade authentication and access control. It should not be used to store sensitive real-farmer information without appropriate security improvements.
- Telegram alerts require the farmer to link their Telegram account.
- Demo weather overrides are simulated and do not change actual weather conditions.

## 🤖 AI Tools Used

- Claude — AI-assisted development,Chat Gpt.

## 🙏 Credits

- Weather data: [Open-Meteo](https://open-meteo.com/)
- Cloud infrastructure: Amazon Web Services (AWS)

---

**Pala Alert — Helping farmers prepare for frost, one field at a time.**
