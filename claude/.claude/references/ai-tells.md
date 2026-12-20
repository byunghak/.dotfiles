# AI 티 점검 목록 (한국어 업무 글)

share-message·status-report·write 가 글을 검토·첨삭할 때 읽는다. 장르 규칙(share-message 화법, style-profile)이 이 파일보다 우선한다. 고칠 곳이 없으면 원문 그대로 둔다.

## 보존 (모든 패턴보다 우선)

- 직접 인용·수치·날짜·고유명사·영어 약어는 값을 바꾸지 않는다. 설명 문장의 날짜는 아래 `## 처음 읽는 사람` 에 따라 근거 자리로 옮길 수 있다
- 순위·비교, 인과와 상관, 계획과 약속, 시도와 결과의 구분을 유지
- 요청·마감·예외처럼 읽는 사람이 할 일을 유지
- 당위·추측을 단정으로 바꾸지 않는다. 저자 결론의 강도도 그대로
- 주장의 핵심 명사는 동의어로 바꾸지 않는다. 글에서 만든 말을 풀어 쓰는 것은 동의어 교체가 아니다. 존댓말·반말·구어체도 그대로
- 꾸밈말은 빼기만 한다. "기록적인"·"~로 평가된다" 같은 상투구를 새로 넣지 않는다. 빠진 주어·동사·용어 풀이는 넣는다. 넣는 내용은 같은 글이나 근거에 있는 사실만 쓰고, 없으면 원문을 두고 `미확인` 으로 알린다
- 신호 하나만으로는 고치지 않는다. `## 처음 읽는 사람` 은 한 문장만 걸려도 고친다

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

## 처음 읽는 사람

설계·조사 설명 글(Artifact·문서·이슈·PR 본문)에 쓴다. 문장 하나만 떼어 읽어도 누가 무엇을 하는지 알 수 있어야 한다.

- 사물·추상명사가 사람처럼 움직임: "알림이 앱으로 돌아오지 않아도 주문을 지킨다" → "앱이 결제 알림을 받지 못해도 서버가 주문을 취소하지 않는다". 그 일을 하는 서비스·사람을 주어로 쓴다. 유지: 상태·수치를 말하는 문장 ("지연이 2초다", "파드가 재시작한다"), 앞 문장과 주어가 같아 생략한 문장
- 명사만 이어 붙임: 동작을 뜻하는 명사가 둘 이상 이어지면 동사로 푼다. "이미지 수신과 변환 전달" → "이미지를 어디서 받고 변환 서버에 어떻게 넘기나". 제목·표 칸도 같다. 유지: 제품·지표·필드 이름, 한 단어로 굳은 말
- 이 글에서 만든 말: 처음 나오는 자리에서 하는 일을 풀어 쓰고, 두세 번만 나오면 이름을 붙이지 않고 계속 풀어 쓴다. "청소기" → "만료된 세션을 지우는 배치(이하 청소기)". 제목·목차가 본문보다 먼저 나오면 제목에서는 풀어 쓴다. "안 A"·"2단계" 처럼 글이 붙인 이름도 정의보다 먼저 나오거나 다른 절에서 정의했으면 그 자리에서 짧게 푼다. "안 A 를 고르면" → "안 A(이미지를 앱 서버가 받음)를 고르면"
- 설명에 든 날짜·측정 기간: 무슨 일이 있었고 얼마나였는지만 남기고 날짜는 근거 절·`.src`·캡션으로 옮긴다. 유지: 마감·전환일처럼 읽는 사람이 쓸 날짜, "7일 평균"·"30초 뒤 만료" 처럼 값의 뜻을 정하는 기간, 날짜끼리 앞뒤를 견주는 문장, 스탠덥·장애 기록·변경 이력처럼 시각이 내용인 글
- 무엇에 대한 말인지 빠짐: 수치·비교·판단 문장에 어느 서비스·부품·조건 이야기인지가 없다. "지연이 40% 줄었다" → "bidder 의 입찰 계산 지연이 40% 줄었다". 그 절에서 처음 나오는 자리에 밝힌다. 절 제목이나 바로 앞 문장에 있으면 유지
- 묻지 않은 반론에 답함: 글 어디에도 나오지 않은 질문·버린 대안을 미리 막는 문장 ("~는 근거에 넣지 않았습니다"·"~로 볼 수도 있지만") → 지운다. 유지: 읽는 사람이 실제로 물은 것, 앞 절에서 다룬 대안을 고르지 않은 이유
- 풀어 써서 길어지면 문장을 나눈다. 줄 수를 맞추려고 명사로 줄이지 않는다
- 고친 뒤 원문과 견줘 가능성·조건·계획·결정·관찰한 사실이 서로 바뀌지 않았는지 본다. "차이가 기준 안에 들어와야 한다" 를 "기준 안에 들어왔다" 로 쓰지 않는다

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

## Artifact 화면 글

Artifact 는 카드 제목·짧은 bullet·표 칸·라벨로 읽힌다. 위 논설 패턴은 거의 나오지 않고(표본 15개 중 3개), 아래가 나온다. 읽는 사람은 이 페이지만 연 동료라고 보고 고친다.

- 작업 과정이 본문에 남음: `worker`·`orchestrator 회신`·`상태 파일`·`독립 검증`·`재조사`·`check:`·`점검 범위: 질문 N/N`·`/work` → 지운다. 근거의 출처(쿼리·파일·로그)와 "확인 못 한 것" 은 남긴다. 유지: 사고 경위처럼 worker·hook 이 글의 주제일 때
- 목차가 바로 아래 제목을 되풀이: 화면 한 번에 들어오는 페이지(대략 5천 자 미만)의 목차·탭 줄 → 지운다. 긴 페이지의 목차는 둔다
- 표·그림을 가리키기만 하는 문장: "아래 표는 ~이다"·"그 결과는 다음과 같다"·"세 안을 나란히 놓았다" → 지우고 제목·캡션에 기간·출처만 남긴다
- 모든 행이 같은 값인 열 (`판정: 일치` × 11) → 열을 지우고 제목이나 한 줄로 ("11가지 모두 목업과 일치")
- 같은 표지 기계적 반복: `(확인 필요)`·`미확인` 이 한 페이지에 10번 넘게 → 한 곳(확인 못 한 것 절)에 모으고 본문에는 칸 값으로만
- 결정 목록을 머리와 끝에 두 번: 요약에 결정 N개, 끝 절에 같은 N개 → 한 곳에 두고 다른 곳은 "아래 결정 N개" 한 줄
- 제목이 두 문장·50자 넘음 → 결론 한 문장, 수치는 부제나 첫 bullet 로

## 일부러 안 보는 것

같은 실측이 기각한 것이다. 고칠 목록에 다시 넣지 않는다.

- 문두 접속사(H-1)·메타 진입(H-3): 한 모델에서만 나온 신호 (Artifact 는 위 절)
- `~를 통해`(A-2)·`~것이다`(I-1): 사람이 2배 더 쓴다
- 따옴표(J-2)·hype 어휘(D-4): 과업에 따라 방향이 뒤집힌다

## 뺀 처방과 이유

두 저장소의 실측·예문은 400~900자 논설·에세이 기준이라 Slack·스탠덥·PR 글과 부딪히는 처방은 뺐다.

- bullet 3개+ → 문단 통합 (C-2): 전역 CLAUDE.md "서술 문단 대신 bullet" 과 충돌
- 이모지 삭제 (C-5): 칼럼·리포트용. Slack 의 `:pray:` 는 화법이다
- 100자+ 장문 만들기 (E-1): style-profile 단문 우세·Slack bullet 과 충돌
- 대시: Slack 은 share-message, 블로그는 style-profile 을 따른다. 원문 대시는 둔다 (J-3)

## 출처·라이선스

ID(C-8 등)는 im-not-ai 분류, §번호는 humanizer SKILL.md 절이다. 두 저장소 내용을 골라 한국어로 고쳐 썼다. "처음 읽는 사람" 절의 글이 붙인 이름 풀기와 고친 뒤 견주기는 korean-technical-writing-for-llms 의 `rubric.ko.md`·`semantic-fidelity.ko.md` 를 참고했다.

- humanizer https://github.com/blader/humanizer (a7d8ee0): Copyright (c) 2025 Siqi Chen
- im-not-ai https://github.com/epoko77-ai/im-not-ai (2b38e63): Copyright (c) 2026 epoko77-ai
- korean-technical-writing-for-llms https://github.com/JooyoungChoi14/korean-technical-writing-for-llms (ff6f35c): Copyright (c) 2026 Jooyoung Choi

셋 다 MIT License 이며 허가 문구는 아래와 같다.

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
