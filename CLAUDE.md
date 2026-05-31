# Quizt - Lambda Function

## 役割
JWT検証 → プロンプト組み立て → Bedrock呼び出し → JSONレスポンス返却

## 実行環境
- Runtime: Python 3.12
- タイムアウト: 30秒
- エンドポイント: Lambda Function URL（API Gateway不使用）
- リージョン: ap-northeast-1

## 環境変数
COGNITO_USER_POOL_ID: ap-northeast-1_xxxxxxxxx
COGNITO_REGION:       ap-northeast-1

## Lambda Layer（要追加）
PyJWT, cryptography（JWTのRS256署名検証に必要）

## リクエスト形式
POST /
Headers: Authorization: Bearer {JWT}
Body: {
  "category": "network",
  "exclude_topics": ["TLS/HTTPS", "DNS"]  // 空配列可
}

## レスポンス形式（200 OK）
{
  "question":      "問題文",
  "format":        "choice",
  "choices":       ["選択肢A", "選択肢B", "選択肢C", "選択肢D"],
  "answer":        "正解テキスト（choicesのいずれか）",
  "explanation":   "解説文（200〜300字）",
  "further_study": "〇〇についても調べてみてください。",
  "topic":         "トピック名（例: TLS/HTTPS）"
}

## エラーレスポンス
401: JWTなし・無効
400: リクエスト形式エラー
500: Lambda / Bedrockエラー

## JWT検証ロジック
- JWKS URL: https://cognito-idp.{REGION}.amazonaws.com/{POOL_ID}/.well-known/jwks.json
- アルゴリズム: RS256
- JWKSはlru_cacheでキャッシュする

## カテゴリ定義
network:     ネットワーク基礎  // TCP/IP、HTTP/HTTPS、DNS、TLS、ロードバランサーなど
os:          OS・Linux        // プロセス管理、ファイルシステム、パーミッション、シェルコマンド
security:    セキュリティ      // 認証・認可、暗号化、主要脆弱性（OWASP）、ベストプラクティス
db:          データベース      // RDB/NoSQL、インデックス、トランザクション、SQL
cloud:       クラウド・インフラ // AWS/GCP基礎、IaC、コンテナ（Docker/k8s）、CI/CD
programming: プログラミング基礎 // アルゴリズム、データ構造、計算量、設計パターン
dev:         開発プロセス      // Git、アジャイル・スクラム、テスト手法、コードレビュー

## Bedrockプロンプト構造
あなたはITエンジニア向け学習クイズの出題者です。
【カテゴリ】{category_name}
【カテゴリ説明】{category_description}
【形式】四択選択式
【除外トピック】{exclude_topics}（重複しないトピックで出題すること）
【要件】
- 実務で役立つエンジニア必須知識
- 初級〜中級レベル
- JSONのみ返すこと（前置き・説明文は不要）
- further_studyは「〇〇についても調べてみてください。」の形式で
【出力形式】
{
  "question":"...",
  "choices":["...", "...", "...", "..."],
  "answer":"...",
  "explanation":"...(200-300字)",
  "further_study":"...",
  "topic":"..."
}

## 注意事項
- BedrockはJSONのみ返すようプロンプトで強制する
- further_studyは必ず「〇〇についても調べてみてください。」形式
- タイムアウトは30秒
- choicesは必ず4件
- answerはchoicesのいずれかと完全一致するテキスト
- Bedrockモデル: claude sonnet（ap-northeast-1）