# ✈️ ORVEXA – AI Travel Planning and Optimisation Platform

**Discover More. Explore Further. Travel Smarter.**

ORVEXA is an AI-powered Travel Planning and Optimisation Platform that helps users create personalized travel itineraries through multi-agent collaboration, real-time web research and intelligent travel recommendations.

Built using Python, Streamlit, AutoGen and Groq AI, ORVEXA simplifies travel planning by bringing destination research, itinerary generation, budget estimation and travel recommendations together in one application.

  LIVE SERVER:
      https://orvexa-fuout54kybhagwtcv2kfje.streamlit.app/

## ✨ Features

- **🤖 Multi-Agent Collaboration:** Travel Planner and Researcher agents collaborate using AutoGen.
- **🔍 Real-Time Web Research:** Uses Tavily Search to gather relevant travel information.
- **🗓️ Personalized Itineraries:** Generates detailed day-wise travel plans.
- **🏨 Accommodation Recommendations:** Provides accommodation suggestions based on travel preferences.
- **🍽️ Food and Experience Recommendations:** Suggests restaurants, local food and activities.
- **💰 Budget Estimation:** Provides estimated group travel budgets and expense breakdowns.
- **📍 Route Exploration:** Provides Google Maps links for routes and suggested destinations.
- **📸 Destination Photos:** Helps users explore destination images.
- **📄 PDF Generation:** Downloads professionally formatted travel plans.
- **🎨 Interactive Interface:** Modern Streamlit interface with a dark-themed ORVEXA design.

## 🏗️ System Architecture

ORVEXA uses a multi-agent architecture powered by AutoGen.

### Specialized Agents

**1. Travel Planner Agent**
- Understands user travel requirements.
- Researches destinations using Tavily.
- Creates personalized travel itineraries.
- Provides budget and accommodation recommendations.

**2. Researcher Agent**
- Reviews travel information.
- Provides supplementary research.
- Improves the completeness of generated travel plans.

**Team Workflow:** The agents collaborate through a Round-Robin team workflow to generate comprehensive travel plans.

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| Python | Core programming language |
| Streamlit | Web application interface |
| AutoGen v0.4 | Multi-agent orchestration |
| Groq API | AI model integration |
| GPT-OSS-120B | Language model |
| Tavily Search | Real-time web research |
| LangChain | Search tool integration |
| ReportLab | PDF generation |
| Google Maps | Route exploration |

## 📁 Project Structure

```text
ORVEXA/
│
├── agents/
│   ├── planner.py
│   └── researcher.py
│
├── config/
│   └── settings.py
│
├── models/
│   └── openAIModel.py
│
├── teams/
│   └── travel_team.py
│
├── utils/
│   └── tools.py
│
├── app.py
├── requirements.txt
├── .gitignore
└── README.md
```

## 🚀 Installation and Setup

### 1. Clone the Repository

```bash
git clone <your-repository-url>
cd ORVEXA
```

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

Activate it on Windows:

```bash
venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure API Keys

Create a `.env` file in the project root directory.

```env
GRO

- Check the AutoGen documentation: [AutoGen Docs](https://microsoft.github.io/autogen/)
- Review Tavily API documentation: [Tavily Docs](https://docs.tavily.com/)
