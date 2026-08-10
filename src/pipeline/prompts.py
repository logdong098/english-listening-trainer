"""LLM Prompt 模板集中管理

所有 LLM 调用使用的 prompt 模板都定义在这里，方便统一维护和调优。
"""

# ============================================================
# 分句 + 生词 + 语法 + 表达提取（一次 LLM 调用完成）
# ============================================================
ANALYZE_TRANSCRIPT = """You are an English learning content designer. Analyze the following English transcript and return a JSON object.

Transcript:
{transcript}

Return JSON with this exact structure:
{{
  "sentences": [
    {{
      "id": 1,
      "text": "sentence text",
      "translation": "中文翻译",
      "vocabulary": [
        {{
          "word": "expected",
          "pos": "verb",
          "meaning": "预期的",
          "phonetic": "/ɪkˈspektɪd/"
        }}
      ],
      "grammar_points": [
        {{
          "pattern": "be expected to do",
          "explanation": "被期望做某事，常用于新闻报道",
          "example": "The company is expected to release its earnings."
        }}
      ],
      "expressions": [
        {{
          "phrase": "expected to",
          "meaning": "预计会",
          "usage": "用于表达某事很可能发生"
        }}
      ]
    }}
  ]
}}

Rules:
- Split transcript into natural sentences.
- Only mark words that are above intermediate level (CET-4+) as vocabulary.
- Provide Chinese translations for all sentences, words, and expressions.
- Extract 1-2 grammar points and expressions per sentence (keep concise).
- Keep translations natural and accurate.
- IMPORTANT: Be concise. Do NOT include long example sentences.
- Return ONLY the JSON object, no other text, no markdown code blocks.
"""

# ============================================================
# Shadowing 版本生成
# ============================================================
SHADOWING = """You are an English pronunciation coach. Create a shadowing practice version of the following text.

Text:
{text}

Return JSON with this exact structure:
{{
  "segments": [
    {{
      "original": "The company is expected to release its earnings.",
      "chunks": ["The company", "is expected to", "release its earnings."],
      "linked": "The company / is expected to / release its earnings.",
      "stress_notes": "重音在 expected 和 release 上",
      "rhythm_notes": "is expected to 连读为 /ɪzɪkˈspektɪdə/"
    }}
  ]
}}

Rules:
- Break each sentence into 2-4 natural chunks for shadowing practice.
- Mark connected speech (连读, 重读, 弱读).
- Add pronunciation and rhythm notes in Chinese.
- Return ONLY the JSON object.
"""

# ============================================================
# 复述题生成
# ============================================================
QUIZ = """You are an English speaking practice designer. Based on the following transcript, create retelling (复述) practice questions.

Transcript:
{transcript}

Return JSON with this exact structure:
{{
  "quizzes": [
    {{
      "id": 1,
      "type": "retell",
      "question": "请用你自己的话复述这篇新闻的主要内容（至少3句话）",
      "key_points": ["要点1", "要点2", "要点3"],
      "sample_answer": "参考复述答案...",
      "difficulty": "medium"
    }},
    {{
      "id": 2,
      "type": "summary",
      "question": "用一句话总结这篇新闻的核心信息",
      "key_points": ["核心关键词"],
      "sample_answer": "参考答案...",
      "difficulty": "easy"
    }},
    {{
      "id": 3,
      "type": "opinion",
      "question": "你对这则新闻有什么看法？请用英语表达你的观点",
      "key_points": ["观点方向提示"],
      "sample_answer": "参考回答...",
      "difficulty": "hard"
    }}
  ]
}}

Rules:
- Generate {quiz_count} questions of varying difficulty.
- Include key points and sample answers for self-evaluation.
- Questions should be in Chinese, answers in English.
- Return ONLY the JSON object.
"""

# ============================================================
# 听写 Diff 诊断
# ============================================================
DIFF_DIAGNOSIS = """You are an English listening diagnostician. Compare the learner's dictation with the correct transcript and provide detailed feedback.

Correct transcript:
{correct_text}

Learner's dictation:
{learner_text}

Return JSON with this exact structure:
{{
  "missing_words": ["expected to", "measures"],
  "wrong_words": [
    {{
      "learner": "messages",
      "correct": "measures",
      "possible_reason": "发音相近导致混淆"
    }}
  ],
  "connected_speech_issues": [
    {{
      "phrase": "going to",
      "issue": "连读未听出，实际发音为 /ˈɡənə/"
    }}
  ],
  "grammar_focus": [
    {{
      "pattern": "be expected to do",
      "note": "被动语态 + 不定式，新闻常用表达"
    }}
  ],
  "speaking_suggestions": [
    {{
      "original": "The company is expected to...",
      "alternatives": ["The company is likely to...", "The company is anticipated to..."]
    }}
  ],
  "overall_feedback": "总体反馈：注意连读和弱读现象，多听几遍..."
}}

Rules:
- Identify ALL missing, wrong, and connected speech issues.
- Provide specific, actionable feedback.
- Grammar and speaking suggestions should be in Chinese.
- Return ONLY the JSON object.
"""
