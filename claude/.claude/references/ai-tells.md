# AI 티 점검 목록 (한국어 업무 글)

share-message·status-report·write 가 글을 검토·첨삭할 때 읽는다. 장르 규칙(share-message 화법, style-profile)이 이 파일보다 우선한다. 고칠 곳이 없으면 원문 그대로 둔다.

## 보존 (모든 패턴보다 우선)

- 직접 인용·수치·날짜·고유명사·영어 약어는 그대로
- 순위·비교, 인과와 상관, 계획과 약속, 시도와 결과의 구분을 유지
- 요청·마감·예외처럼 읽는 사람이 할 일을 유지
- 당위·추측을 단정으로 바꾸지 않는다. 저자 결론의 강도도 그대로
- 주장의 핵심 명사는 동의어로 바꾸지 않는다. 존댓말·반말·구어체도 그대로
- 빼기만 한다. "기록적인"·"~로 평가된다" 같은 상투구를 새로 넣지 않는다
- 신호 하나만으로는 고치지 않는다

## 실측 신호 5개

사람 글보다 AI 글에서 꾸준히 많이 나온 것 (im-not-ai humanize-scan 6신호에서 E-1 제외). `유지:` 는 고치지 않는 경우.

- C-8 "A가 아니라 B"·"~것이 아니라" 대구 2회+ → 1회만 두고 나머지는 바로 단언. 유지: 양쪽 다 정보인 정정 ("백업이 아니라 암호화 키를 잃었다")
- C-11 연결어미(-고·-며·-지만·-면서·-아서) 바로 뒤 쉼표 → 삭제. 새 쉼표를 만들지 않는다
- I-4 당위("~해야 한다")로 끝나는 문단 2개+ → 첫 번째만 두고 나머지는 당위 문장을 문단 앞·중간으로 옮김. 서법은 그대로
- E-2 같은 종결(`~한다`) 4문장+ 연속 → 종결어미만 바꿈. 유지: bullet 목록
- F-5 "~적 N" 추상 체인 3회+ → "실천적 기반" → "실천의 기반"

## 결말·과장

- 결산어 "결론적으로·따라서·요약하면" 3회+ (D-1)
- 의의 과장 "시사하는 바가 크다·주목할 만하다" (D-2)
- 결말 공식 "~할 때입니다·~시점입니다" (D-6)
- "핵심은·문제는·관건은 ~다", "이유는 단순하다" → 답을 바로 (D-8)
- "~로 이어진다"·"결국" 2회+ (D-9), 끝 도치 "~하는 이유다" (D-10)
- "한계도 분명하다·과제도 남아 있다" → 실제 과제를 바로 (D-12)

## 번역투

- "~에 있어(서)" → "~에서" (A-3)
- "강한 경쟁력을 가지고 있다" → "경쟁력이 강하다" (A-7)
- "~되어진다" → "~된다" (A-8)
- "단순한 X를 넘어 Y" → Y 를 바로 (A-21)
- "~은 명확하다·분명하다" → 명제를 바로. 앞에서 논증한 결론이면 유지 (A-22)

## 어휘

비유·직역으로 쓰면 바꾸고, 실물·굳은 관용이면 둔다.

- 손보다 → 고치다 · ~로 읽힌다 → ~로 보인다 · 까닭 → 이유 · 비로소 → 삭제
- 값어치 → 쓸모를 직접 · 품이 든다 → 손이 간다 · 짚고 가자 → 살펴보자 (유지: 맥을 짚다)
- 기둥·해자 → 과제·경쟁력 · 길·쪽(방법) → 방법
- 제약이 붙는다·질문은 남는다 → ~이 있다 · ~에서 갈린다 → ~에 달려 있다 (유지: 의견이 갈린다)
- 녹여냈다·걷어냈다 → 반영했다·없앴다 · 주범은·갈림길은 → 원인을 직접
- ~라고 할 수 있습니다 → ~이다 (유지: 실제 판단 유보) · 진행하다 남용 → 구체 동사
- 이처럼·이러한·해당 겹침 → 하나만
- 다음 걸음 → 다음 할 일 · 범위를 잠그다 → 확정하다 · (속도가) 따라온다 → 빨라진다
- 오늘(= 현재로서는) → 지금·기준 사건 (유지: 실제 날짜)
- "원하시면 ~해 드릴까요?"·"예리하십니다" → 삭제

## 답글

- 결정·답부터. 상대가 준 배경과 이미 받아들인 논리는 뺀다 (humanizer §26)
- 상대가 물은 근거, 판단을 바꿀 사실, 다음 할 일은 남긴다. 독자가 불분명하면 맥락을 남긴다

## 일부러 안 보는 것

같은 실측이 기각한 것이다. 고칠 목록에 다시 넣지 않는다.

- 문두 접속사(H-1)·메타 진입(H-3): 한 모델에서만 나온 신호
- `~를 통해`(A-2)·`~것이다`(I-1): 사람이 2배 더 쓴다
- 따옴표(J-2)·hype 어휘(D-4): 과업에 따라 방향이 뒤집힌다

## 뺀 처방과 이유

두 저장소의 실측·예문은 400~900자 논설·에세이 기준이라 Slack·스탠덥·PR 글과 부딪히는 처방은 뺐다.

- bullet 3개+ → 문단 통합 (C-2): 전역 CLAUDE.md "서술 문단 대신 bullet" 과 충돌
- 이모지 삭제 (C-5): 칼럼·리포트용. Slack 의 `:pray:` 는 화법이다
- 100자+ 장문 만들기 (E-1): style-profile 단문 우세·Slack bullet 과 충돌
- 대시: Slack 은 share-message, 블로그는 style-profile 을 따른다. 원문 대시는 둔다 (J-3)

## 출처·라이선스

ID(C-8 등)는 im-not-ai 분류, §번호는 humanizer SKILL.md 절이다. 두 저장소 내용을 골라 한국어로 고쳐 썼다.

- humanizer https://github.com/blader/humanizer (a7d8ee0): Copyright (c) 2025 Siqi Chen
- im-not-ai https://github.com/epoko77-ai/im-not-ai (2b38e63): Copyright (c) 2026 epoko77-ai

둘 다 MIT License 이며 허가 문구는 아래와 같다.

```
Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
