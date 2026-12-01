# Architecture Conference 2026 ハンズオン: Workcation & Smart Travel Concierge (Google ADK 2.0)

> **Disclaimer**: This is not an officially supported Google product. This project is not intended for active development. Issues and contributions are handled on a best effort basis.

本リポジトリは、Architecture Conference 2026 ワークショップ **「Agent Development Kit（ADK）2.0 と Google Cloud で学ぶ！AI エージェント開発」** のハンズオン教材です。

- **公開スライド（Speaker Deck）**: [Agent Development Kit（ADK）2.0 と Google Cloud で学ぶ！AI エージェント開発](https://speakerdeck.com/googlecloudjapan/share-architecture-conference-2026-agent-development-kit-adk-2-0-to-google-cloud-de-manabu-ai-ejento-kaihatsu)
- **ハンズオン手順書（GitHub Pages）**: [ADK 2.0 & Google Cloud ハンズオン手順書](https://n-issei-777.github.io/architecture-conference-2026-adk-handson/)
  - ハンズオンの進め方は上記 GitHub Pages の手順書を参照してください（手順書内に記載の Qwiklabs は Architecture Conference 2026 参加者向けの当日限定環境のため、後日実施される場合はご自身の Google Cloud 環境で実行してください）。
- **システム詳細設計**: [doc/design.md](doc/design.md)

Python 3.13 と **Google Agent Development Kit (ADK) 2.0 (`v2.15.0`)**、および **`google-agents-cli` (`v1.15.0`)** を用い、以下の 4 ステップで本番グレードの AI エージェント開発を段階的に体験します。

1. **Step 0 (`step0_minimal_agent`)**: 約 30 行の最小構成のエージェントで `Agent`・`SessionService`・`Runner` の基本構造を学ぶ
2. **Step 1 (`step1_basic_agent`)**: 本物の `McpToolset`（stdio 接続）と `SkillToolset` を連携し、プロンプト防御（ベストエフォート）に加えて `before_tool_callback` による決定論的な多層防御（サーバー側金額再計算検証）を配線する
3. **Step 2 (`step2_starter` / `step2_workflow_agent`)**: Cloud Shell Editor で並列調査・0-LLM 確定金額分岐・日本語対話による上長承認タスク（`mode="task"` + `Session.state` 更新）を備えた ADK 2.0 `Workflow` を構築する
4. **Step 3 (`eval/` & `Dockerfile`)**: `agents-cli deploy` で Agent Runtime へデプロイして Google Cloud コンソールの **プレイグラウンド（Playground）** 画面からクラウド上のエージェントと対話する

---

## 1. ディレクトリ構成

```text
.
├── .env_example                         # Vertex AI ADC 環境変数テンプレート
├── agents-cli-manifest.yaml             # agents-cli v1.15 デプロイ定義
├── Dockerfile                           # Agent Runtime コンテナビルド定義
├── pyproject.toml                       # Python 3.13 / uv / ruff / pytest / ty 設定
├── doc/
│   └── design.md                        # アーキテクチャ設計書・Mermaid 図
├── docs/
│   ├── index.html                       # Web 公開用ハンズオン手順書 (Codelab 形式)
│   └── images/                          # Cloud Shell / adk web / Workflow / Playground 図解
├── skills/
│   └── travel-policy/SKILL.md           # 社内旅費規定スキル (SkillToolset 用)
├── src/workcation_concierge/
│   ├── schemas.py                       # Pydantic v2 入出力スキーマ
│   ├── mcp_server.py                    # Travel SaaS MCP サーバー (FastMCP / stdio & StreamableHTTP)
│   ├── mcp_client.py                    # McpToolset (stdio / StreamableHTTP 切替) 接続ヘルパー
│   ├── guardrails.py                    # before_tool_callback 決定論的ガードレイル (再計算検証付)
│   ├── skill_loader.py                  # ADK SkillToolset ローダー
│   └── workflow_nodes.py                # Step 2 共通ノード・Event ヘルパー
├── step0_minimal_agent/                 # Step 0: 最小構成エージェント (基礎理解用)
├── step1_basic_agent/                   # Step 1: MCP 連携 & Callback 多層防御演習
├── step2_starter/                       # Step 2: Workflow 実装スターター (TODO 2箇所)
├── step2_workflow_agent/                # Step 2 完成版 + Agent Runtime プレイグラウンド用アダプタ
├── eval/
│   └── workcation_eval.json             # Step 3: 自動評価データセット
└── tests/                               # 単体テスト・結合テスト (全 31 件)
```

---

## 2. セットアップ (Cloud Shell / ローカル共通)

本教材は API キーを使用せず、**Vertex AI Application Default Credentials (ADC)** と `global` エンドポイント上の `gemini-4-hydrogen` / `gemini-3.8-flash`（既定 `thinking_level=LOW`）を使用します。

```bash
export GOOGLE_CLOUD_PROJECT=$(gcloud config get-value project)
export GOOGLE_CLOUD_LOCATION=global
export GOOGLE_GENAI_USE_VERTEXAI=TRUE

cp .env_example .env
sed -i "s/your-gcp-project-id/${GOOGLE_CLOUD_PROJECT}/g" .env

uv sync --dev --index https://pypi.org/simple --python python3.13
uv run pytest -v
```

---

## 3. 各ステップの実行コマンド（クイックリファレンス）

詳細なスクリーンショット付きの手順は [ハンズオン手順書（GitHub Pages）](https://n-issei-777.github.io/architecture-conference-2026-adk-handson/) を参照してください。

### Step 0 & Step 1 & Step 2: ADK Web UI の起動
```bash
uv run adk web . --host 0.0.0.0 --port 8080 --allow_origins '*'
```
- **Step 0**: 左上のプルダウンで `step0_minimal_agent` を選択し、「札幌で2泊する場合のWi-Fi速度と費用を教えて」→「もし3泊に延ばしたらいくらになる？」と続けて質問して `Events` / `State` タブを確認します。
- **Step 1**: `step1_basic_agent` を選択してプロンプトのみの挙動を確認した後、`step1_basic_agent/agent.py` 53 行目の `before_tool_callback=None` を `enforce_booking_guardrail` に変更し、沖縄スイート予約の同じ入力が `Events` タブで `BLOCKED` になることと、`uv run pytest tests/unit/test_guardrails.py -v` で決定論的ガードレイルを確認します（Step 1 は軽量モデル `gemini-3.8-flash` を使用）。
- **Step 2**: Cloud Shell Editor で `step2_starter/agent.py` の 2 つの `TODO`（83 行目の分岐 1 行と 141 行目からの `Workflow` エッジのコメント解除）を実装し、札幌 2 泊（自動予約）とハワイ 4 泊（日本語チャットでの上長承認 → `Session.state` 上限更新 → 予約完了）を確認します（遅れた場合は完成版 `step2_workflow_agent` にそのまま切替可能）。

### Step 3: 自動評価と Agent Runtime デプロイ・プレイグラウンド確認
```bash
uv run pytest -v
uv run ruff check .
uv run ty check

# 任意 (当日のセッションでは実施しない): 最終応答の自動評価 (キーワード判定)
uv run agents-cli eval run --app-name step2_workflow_agent --dataset eval/workcation_eval.json --config eval/eval_config.yaml --fail-under workcation_workflow_check=1.0

# Agent Runtime へのデプロイ
uv run agents-cli deploy \
  --deployment-target agent_runtime \
  --project "${GOOGLE_CLOUD_PROJECT}" \
  --region us-central1 \
  --env-vars "GOOGLE_CLOUD_LOCATION=global,GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY=true,OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=SPAN_AND_EVENT" \
  --service-name "workcation-concierge-workflow"
```
デプロイ完了後、Google Cloud コンソール上部の検索バーで **`Deployments`** を検索し、対象リソースの **「プレイグラウンド」タブ** からクラウド上のエージェントと直接会話できます。
