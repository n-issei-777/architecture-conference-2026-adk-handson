# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""FastAPI entrypoint for Agent Runtime in Gemini platform (including Cloud Console Playground)."""

from __future__ import annotations

import os

from dotenv import load_dotenv
from fastapi import FastAPI
from google.adk.cli.fast_api import get_fast_api_app

from step2_workflow_agent.app_utils import services
from step2_workflow_agent.app_utils.reasoning_engine_adapter import (
    attach_reasoning_engine_routes,
)

load_dotenv()
raw_origins = os.getenv("ALLOW_ORIGINS", "")
allow_origins = [o.strip() for o in raw_origins.split(",") if o.strip()] or None
otel_to_cloud = os.environ.get("GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY", "").lower() in (
    "true",
    "1",
)

AGENT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

app: FastAPI = get_fast_api_app(
    agents_dir=AGENT_DIR,
    web=True,
    artifact_service_uri=services.ARTIFACT_SERVICE_URI,
    allow_origins=allow_origins,
    session_service_uri=services.SESSION_SERVICE_URI,
    otel_to_cloud=otel_to_cloud,
)
app.title = "workcation-concierge"
app.description = "Workcation & Smart Travel Concierge on ADK 2.0"

# Google Cloud コンソールのプレイグラウンド用エンドポイントを登録
attach_reasoning_engine_routes(app)
