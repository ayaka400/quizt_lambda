import os, json, boto3
import jwt, requests
from functools import lru_cache

REGION  = os.environ['COGNITO_REGION']
POOL_ID = os.environ['COGNITO_USER_POOL_ID']
JWKS_URL = f'https://cognito-idp.{REGION}.amazonaws.com/{POOL_ID}/.well-known/jwks.json'

bedrock = boto3.client('bedrock-runtime', region_name='ap-northeast-1')

# カテゴリ定義
CATEGORIES = {
    'network':     ('ネットワーク基礎',  'TCP/IP、HTTP/HTTPS、DNS、TLS、ロードバランサーなど'),
    'os':          ('OS・Linux',          'プロセス管理、ファイルシステム、パーミッション、シェルコマンド'),
    'security':    ('セキュリティ',       '認証・認可、暗号化、主要脆弱性（OWASP）、ベストプラクティス'),
    'db':          ('データベース',       'RDB/NoSQL、インデックス、トランザクション、SQL'),
    'cloud':       ('クラウド・インフラ', 'AWS/GCP基礎、IaC、コンテナ（Docker/k8s）、CI/CD'),
    'programming': ('プログラミング基礎', 'アルゴリズム、データ構造、計算量、設計パターン'),
    'dev':         ('開発プロセス',       'Git、アジャイル・スクラム、テスト手法、コードレビュー'),
}

@lru_cache(maxsize=1)
def get_jwks():
    return requests.get(JWKS_URL, timeout=10).json()

def verify_token(token):
    jwks = get_jwks()
    header = jwt.get_unverified_header(token)
    key_data = next((k for k in jwks['keys'] if k['kid'] == header['kid']), None)
    if not key_data:
        raise ValueError('Matching key not found')
    public_key = jwt.algorithms.RSAAlgorithm.from_jwk(json.dumps(key_data))
    return jwt.decode(
        token, public_key,
        algorithms=['RS256'],
        options={'verify_aud': False}
    )

def build_prompt(category_name, category_desc, exclude_topics):
    exclude_str = '、'.join(exclude_topics) if exclude_topics else 'なし'
    return f"""あなたはITエンジニア向け学習クイズの出題者です。

【カテゴリ】{category_name}
【カテゴリ説明】{category_desc}
【形式】四択選択式
【除外トピック】{exclude_str}（これらと重複しないトピックで出題すること）

【要件】
- 実務で役立つエンジニア必須知識
- 初級〜中級レベル
- JSONのみ返すこと（前置き・説明文・コードブロック記号は不要）
- further_studyは「〇〇についても調べてみてください。」の形式で
- explanationは200〜300字

【出力形式（JSONのみ）】
{{"question":"...","choices":["...", "...", "...", "..."],"answer":"...","explanation":"...","further_study":"...","topic":"..."}}"""

def lambda_handler(event, context):
    # ── JWT検証 ──────────────────────────────────
    auth_header = (event.get('headers') or {}).get('authorization', '')
    token = auth_header.replace('Bearer ', '').replace('bearer ', '')
    if not token:
        return _error(401, 'Authorization header missing')
    try:
        verify_token(token)
    except Exception as e:
        return _error(401, f'Unauthorized: {str(e)}')

    # ── リクエスト解析 ─────────────────────────────
    try:
        body = json.loads(event.get('body') or '{}')
        category_id     = body.get('category', 'network')
        exclude_topics  = body.get('exclude_topics', [])
    except Exception:
        return _error(400, 'Invalid request body')

    if category_id not in CATEGORIES:
        return _error(400, f'Unknown category: {category_id}')

    category_name, category_desc = CATEGORIES[category_id]

    # ── Bedrock呼び出し ───────────────────────────
    prompt = build_prompt(category_name, category_desc, exclude_topics)
    try:
        response = bedrock.invoke_model(
            modelId='global.anthropic.claude-haiku-4-5-20251001-v1:0',
            body=json.dumps({
                'anthropic_version': 'bedrock-2023-05-31',
                'max_tokens': 1024,
                'messages': [{'role': 'user', 'content': prompt}]
            }),
            contentType='application/json',
            accept='application/json'
        )
        result_body = json.loads(response['body'].read())
        raw_text = result_body['content'][0]['text'].strip()

        # JSONのみ抽出（```json ... ``` が含まれる場合に対応）
        if '```' in raw_text:
            raw_text = raw_text.split('```')[1]
            if raw_text.startswith('json'):
                raw_text = raw_text[4:]
        quiz = json.loads(raw_text.strip())

    except json.JSONDecodeError as e:
        return _error(500, f'JSON parse error: {str(e)}')
    except Exception as e:
        return _error(500, f'Bedrock error: {str(e)}')

    # ── レスポンス整形 ─────────────────────────────
    return {
        'statusCode': 200,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*'
        },
        'body': json.dumps({
            'question':      quiz.get('question', ''),
            'format':        'choice',
            'choices':       quiz.get('choices', []),
            'answer':        quiz.get('answer', ''),
            'explanation':   quiz.get('explanation', ''),
            'further_study': quiz.get('further_study', ''),
            'topic':         quiz.get('topic', ''),
        }, ensure_ascii=False)
    }

def _error(status, message):
    return {
        'statusCode': status,
        'headers': {'Content-Type': 'application/json'},
        'body': json.dumps({'error': message}, ensure_ascii=False)
    }