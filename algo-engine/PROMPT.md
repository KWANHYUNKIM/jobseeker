# algo-engine — 움직이는 코테 풀이 한 사이클

뷰어 `강의 노트 > 코딩테스트 > 움직이는 코테 풀이`(`/lectures/algo/<key>`)에 **주제 하나**를 끝까지 더한다.
주제 = 자료구조 하나 또는 알고리즘 하나. 다음 일감: `python algo-engine/validate.py --gaps`(state/QUEUE.md 맨 위 `- [ ]`).
본보기: 이미 끝난 9편(`/lectures/algo/bfs` … `counting`) — `algo-engine/topics/bfs`·`topics/dijkstra`·`topics/quick` 을 먼저 읽는다.

## CEO 가 정한 형식 (2026-12-03, 하나도 빼지 않는다)
1. 한 화면 작업 공간 3칸: ① 자료구조·방식·입력 고르기 ② 그림 ③ Java 코드 + ◀ 이전 / 다음 ▶ (**재생 버튼 없음**). 1512×812 화면에 스크롤 없이 다 보인다.
2. ▶ 를 누르면 그 단계에서 **실제로 지나가는 Java 줄을 한 줄씩**(장면의 `walk`) 밟고, 마지막 줄이 실행되는 순간 그림이 바뀐다 — "사진만 보여주는 게 아니라 소스코드랑 같이".
3. **초기 자료구조부터** 보여준다: 왼쪽 칸에서 저장 방식(예: 배열 vs ArrayDeque vs LinkedList, HashMap vs TreeMap)이나 입력(무작위·정렬됨·최악)을 고르면 **소스코드·그림·출력이 그 버전으로 바뀐다**. 출력은 그 Java 를 실제로 실행한 결과다(손으로 적지 않는다) — 버전마다 결과·연산 횟수가 어떻게 달라지는지가 보여야 한다.
4. 설명은 알기 쉽게: 초등학생도 따라올 눈높이, 일상 비유 먼저, 한 문장에 개념 하나, 처음 나오는 용어는 바로 쉬운 말로, `~요` 체.
5. 아래 설명에 반드시: 핵심 한 줄·비유 / **문제에 이런 말이 나오면 이 알고리즘**(keywords, `주의 — …` 항목 포함) / 어떻게 돌아가나(코드 줄 번호와 함께) / 왜 / **대표 문제 유형**(types) / **같이 쓰면 시간복잡도가 줄어드는 조합**(combos: 전 → 후) / 자료구조·입력 비교 / 시간복잡도 이야기 + n 크기별 표(1초 ≈ 1억 번, ✓ 넉넉 <0.3초 · △ 아슬아슬 ≤1초 · ✕ 초과) / 자주 하는 실수.
6. **대표 문제 깊게 보기**(problemSet): 백준·프로그래머스에서 4~6문제. 제한·통계·출처는 문제 페이지에서 읽은 사실 그대로, 요약·분석은 **직접 쓴 글**(본문·예제를 화면에 옮기지 않는다). 문제마다: 한 줄 요약·문제 속 신호·그 구조로 보면·필요한 배열/도장·크기 계산(최대 입력에서 몇 번 → 판정)·위 코드에서 바꿀 곳·자주 틀리는 곳·**검증된 Java 풀이**·원문 링크.
7. 디자인: jobseeker 밝은 화면 — 글자 크기 22/17/15/13 네 가지, 코랄(`--color-accent`)은 '지금'만, 조작(선택·다음 버튼)은 남색 #3c377a, 파랑 #0a58a8 = 기다림, 초록 #1b7a44 = 끝/확정. 상자 안에 상자 금지. 칸 밖으로 넘치거나 겹치는 글자 금지.

## 한 사이클 순서
0. **대기열이 비었으면** — 백준 알고리즘 분류(`python algo-engine/fetch_problem.py boj-tag <번호>`)와 프로그래머스 코딩테스트 연습 카테고리를 보고, 아직 없는 빈출 유형을 3~5개 골라 QUEUE.md 에 더한다(이유 한 줄).
1. **문제 조사** — `python algo-engine/fetch_problem.py boj <번호>` / `pg <번호>` 로 4~6문제의 사실을 읽는다(robots 허용 경로, 1초 간격, state/cache 저장 — 같은 페이지를 다시 받지 않는다). solved.ac 는 봇을 막으니 쓰지 않는다(우회 금지). 통계 줄은 '맞힌 사람 N · 정답 비율 x%', 날짜는 `problemSetAsOf: "YYYY-MM-DD 문제 페이지 기준"`.
2. **Java 버전** — `topics/<key>/java/` 에 같은 일을 하는 2~4개 버전(자료구조·방식·입력이 다르다). 2칸 들여쓰기, 30~40줄, 클래스 이름 = 파일 이름, 표준 입력 없이 값을 코드에 넣고 결과를 한 줄 출력. `topics/<key>/meta.json` 을 쓴다(본보기 topics/quick/meta.json): title, kicker(`코테 알고리즘 · Java`), scene(`{"type": "array"}` 처럼 그림 종류), meta(opLabels 등), options 또는 inputs(왼쪽 칸 설명), variants(`[{struct, sorted, file, label}]`), index(`{name, line, group}`).
3. **장면 생성기** — `jd-viewer/src/features/lectures/utils/gen/<key>.ts` 에 `gen<Key>Frames(...)` 를 쓴다. Java 와 **같은 순서로** 한 단계씩 돌며 장면을 남긴다: `{kind, ev, walk(그 단계에서 지나가는 줄 번호들 — 코드에서 정규식으로 찾는다, 하드코딩 금지), lines, vars, ops, cap(쉬운 문장), gloss({label, text}: 줄 뜻), state, hold}` — 형식은 `utils/frames.ts` 를 그대로 따른다. `utils/reels.ts` 의 `REELS` 에 한 줄 더한다(rail: 'options' 이 기본, first, gen, out — out(마지막 state) 이 Java 출력 글자와 같아야 한다).
4. **그림** — 배열·그래프로 되면 기존 `stages.tsx` 를 쓴다(scene.type 'array' / 그래프는 nodes·edges). 아니면 `components/stages/<Name>.tsx` 를 새로 만들고 `components/stageRegistry.ts` 의 `EXTRA_STAGES['<type>']` 에 등록한다(스택 칸 쌓기, 큐 고리, 힙 나무+배열, 해시 버킷, 격자, DP 표 …). 범례는 `meta.legend` 로 준다. 칸 밖으로 안 넘치게(`min-w-0`, 칸 수에 맞춘 grid), 1512×812·390×844 에서 확인.
5. **설명** — `topics/<key>/explain.json` = `{explain, complexity}` (본보기 topics/dfs/explain.json). steps 의 줄 번호는 첫 번째 Java 파일의 실제 줄. combos 의 복잡도·표의 숫자는 계산이 맞아야 한다. 측정한 시간은 '이 PC 에서'라고 밝힌다. 기억에만 기댄 사실은 쓰지 않거나 '일반적으로 알려진'으로 표시한다.
6. **대표 문제 풀이** — `topics/<key>/solutions/<id>/` 에 `Main.java`(백준) 또는 `Solution.java` + 예제를 돌리는 `Main.java`(프로그래머스), 그리고 `examples.json` = `[{"in": "...", "out": "..."}]`(문제 페이지 예제 — 저장소 안 검사용, 화면에 싣지 않는다). 2칸 들여쓰기, 핵심 줄에만 짧은 한국어 주석, 머리 `// 시간 O(...) · 메모리 O(...)`, 60줄 이하. 같은 소스를 explain 의 problemSet[].java 에 싣고 javaCheck '예제 모두 통과 (JDK 21 실행)'.
6-1. **왜 이 알고리즘인가**(2026-12-03 CEO: "왜 대표 문제가 이 알고리즘으로 풀어야 하는지, 문제에 어떤 말이 나와서 그랬는지, 그래서 이걸 풀었는지를 정확하게") — 문제마다 `reason` 을 단다. 본보기는 `topics/dijkstra/explain.json` 의 problemSet[].reason, 화면은 `/lectures/algo/dijkstra` 의 '왜 이 문제들은 다익스트라 문제인가'.
   - `clues` 3~6개: `said` = 문제에 실제로 나온 말을 **짧게**(한 구절, 25자 안팎 — 제한 숫자·핵심 낱말. 문장째 옮기지 않는다) → `means` = 그 말이 무엇을 뜻하고 왜 이 알고리즘 쪽으로 가는지. `fetch_problem.py` 로 읽은 원문에 그 말이 정말 있는지 확인한다(없는 말을 지어내지 않는다).
   - `notThis` 2~3개: 헷갈리기 쉬운 다른 방법과 그 문제에서 안 되는 이유(최대 입력에서 몇 번인지 숫자로).
   - `so`: 단서들을 묶은 결론 한두 문장.
   - `map`: 그 단서를 처리한 풀이 줄 — `{clue, find: ["풀이 속 글자"]}` 로 쓰고 `python algo-engine/tools/add_reason.py <key> <reasons.json>` 이 줄 번호를 계산해 넣는다(손으로 줄 번호를 적지 않는다).
   - `validate.py --gaps` 가 reason 없는 주제를 먼저 내놓으면 새 주제보다 그것부터 채운다(한 회차에 3~4주제).
6-2. **어떻게 나왔나**(2026-12-03 CEO: "그 알고리즘이 어떻게 나왔냐가 굉장히 중요하다") — `jd-viewer/public/lectures/algo/lineage.json` 의 `groups.<갈래>.items` 에 주제마다 한 칸: `key·name·year(처음 기록된 해, 출처가 말할 때만 — 모르면 null)·who·problem(앞 방법의 불편)·idea(떠올린 생각)·limit(남은 불편 → 다음 칸의 problem 이 된다)·src[{label,url}]`. 갈래의 `title`·`lead` 도 쓴다. 본보기는 `sort` 갈래(화면 `/lectures/algo/bubble` 의 '정렬은 이렇게 나왔어요').
   - items 순서 = 배우는 순서(생각의 흐름). 실제 연도 순서가 다르면 lead 에 그렇다고 밝힌다(병합 1945 < 버블 1956 처럼).
   - 누가·언제는 **WebFetch 로 읽은 출처가 그렇게 말할 때만** 쓴다(위키백과 History 절·원 논문·저자 소개). 출처가 말하지 않으면 "분명한 기록이 없어요". 기억으로 채우지 않는다.
   - 자료구조처럼 '누가 만들었나'가 흐린 갈래는 생각의 흐름(배열 → 연결 리스트 → …, 무엇이 불편해서 이 구조가 나왔나)을 중심으로 쓴다.
   - `validate.py --gaps` 가 lineage 없는 주제를 내놓으면 갈래 하나씩 채운다.
6-3. **숫자는 그림으로**(2026-12-03 CEO: "수치는 사진이나 도표로 표현해주는게 훨씬 깔끔하다") — 화면이 이미 그린다: 버전별 연산 횟수 막대(`meta.opLabels` 의 키 = 장면 `ops` 의 키, 버전마다 마지막 장면에서 센다)와 n 크기별 시간 막대(`complexity.ntable.{sparse,dense}.rows[]` — `sec`(초, 숫자)를 꼭 넣는다, 판정 icon ✓△✕). 새 숫자 묶음을 글로만 늘어놓지 말고 이 두 틀에 맞춰 넣는다. 새 그래프 모양이 필요하면 `components/charts.tsx` 에 덧붙인다(색은 dataviz 검사기 통과값: 데이터 #4f4a9e, 상태 #1b7a44·#d89200·#c01a10 + 아이콘·글자).
7. **굽기·검사** — `python algo-engine/build.py <key>` (Java 를 실제로 돌려 public/lectures/algo/<key>.json 과 index.json 을 만든다) → `python algo-engine/validate.py --only <key>` 가 RESULT: PASS(형식·Java 재실행·풀이 예제·장면 테스트 vitest) (tsc·eslint 도 여기서 같이 돈다 — 무인 루프는 npx·node 를 직접 못 부른다).
8. **눈으로 확인** — `python algo-engine/check_screen.py <key>` (뷰어 5173 이 떠 있을 때): 1512×812·390×844 에서 모든 선택지를 끝까지 넘기며 콘솔 오류·출력 불일치·칸 밖 넘침·가로 스크롤을 센다. 찍힌 스크린샷(algo-engine/state/shots/<key>_w*.png)을 Read 로 직접 본다 — 겹치거나 잘린 글자가 있으면 고치고 다시 돌린다.
9. QUEUE.md 에서 `- [x]`, LOG.md 에 한 줄(날짜 · key · 버전 수 · 문제 수 · validate 결과).

## 하지 않는 것
- **커밋·푸시하지 않는다**(사용자가 말할 때만 커밋한다). 다른 기능의 파일(features/lectures 밖, catch_capture 등)은 건드리지 않는다 — 공용 파일(AlgoReel.tsx·stages.tsx·reels.ts·stageRegistry.ts·GraphStorage.tsx)은 기존 주제를 깨지 않게 덧붙이기만 하고, 고친 뒤에는 전 주제 validate 를 돌린다.
- 문제 본문·예제·해설을 화면에 옮기지 않는다. 다른 사람 풀이를 베끼지 않는다. solved.ac 등 봇 검사 우회 금지.
- 사용자에게 묻지 않는다(무인 실행). 막히면 LOG.md 에 이유를 적고 그 주제를 `- [!]` 로 표시한 뒤 다음 주제로 간다.
