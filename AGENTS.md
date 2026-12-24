# AGENTS.md

## 리포지토리

- 원격 저장소: https://github.com/nil-park/PaperArt

## 필독 문서

- [README.md](README.md): 전체 개요와 실행 방법을 담고 있으므로 가장 먼저 읽는다.

## 언어

- `AGENTS.md`, `README.md`, 이슈, 문서는 한국어로 쓴다.
- 커밋 메시지, PR 제목과 본문은 영어로 쓴다.

## 개발 규약

- 세션의 첫 프롬프트에서 `git ls-files --cached --others --exclude-standard`를 실행해 `.gitignore`를 반영한 최신 프로젝트 파일 목록을 확인한다.
- 런타임 코드는 Python 표준 라이브러리만 사용한다. `ruff`, `pyright`, `pytest` 같은 개발 도구는 `pyproject.toml`의 `dev` 의존성 그룹에만 추가한다.
- 디자인 변형마다 Python 파일을 추가하지 않고 JSON 프리셋이나 번들(`manifest.json`과 아이콘 파일)로 추가한다.
- 저작권·상표권에 민감한 에셋과 프리셋은 Git에서 제외되는 `presets/local/` 또는 `assets/local/`에만 두고, 추적되는 코드·문서·예시·테스트에 관련 이름이나 파일을 넣지 않는다.

## 포매팅

- Python 소스는 `ruff`로, Markdown·JSON·YAML 파일은 Prettier로 포매팅한다.
  - 파일을 고친 뒤에는 Git Bash에서 `make format`을 실행한다.
- `main`에 커밋하기 전이나 PR의 마지막 단계에서 `make format`을 한 번 실행해 포매팅 변경만 따로 커밋하지 않도록 한다.
- 수정하지 않고 검사만 하려면 `make test`를 실행한다.
- `.prettierignore`는 생성 산출물, 로컬 전용 경로, 도구 디렉터리를 제외한다. 새 출력 경로가 생기면 `.prettierignore`에 추가한다.
- 한국어 문체 검사기는 `scripts/anti-claudeism/`에 두고 `make format`에서 실행한다.
  - `anti_claudeism.py`와 `claudeism-dictionary.json`을 갱신할 때는 `claude-workflow-kit`의 부트스트랩 템플릿과 대조한다. 검사 안내는 mem4j의 `한국어 문체 교정` 스코프를 가리키게 한다.
    - 종이 도안 구조의 기본 명사인 `구멍`과 `바닥` 항목은 `claudeism-dictionary.json`에서 제외된 상태를 유지한다.
  - 검사기를 저장소 루트에서 직접 실행할 때에도 `--project-dict scripts/anti-claudeism/project-dictionary.json`을 넘긴다.
  - 에이전트가 추가한 `quote` 예외에는 `"confirmed": false`를 기록하고, 사용자가 확인한 뒤에만 `true`로 바꾼다.
- Prettier Markdown 주의 사항: 줄바꿈한 산문 줄이 `+`, `-`, `*`로 시작하면 Prettier가 그 기호를 목록 기호로 읽는다.
  - 이어지는 줄을 이 기호로 시작하지 않는다(예: 줄 앞에 `+` 대신 `및`을 쓴다).
  - 기호로 시작하면 Prettier가 하위 불릿으로 바꿔 의미가 달라진다.
