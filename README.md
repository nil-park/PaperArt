# PaperArt

순수 Python 표준 라이브러리만으로 A4 1:1 종이 공예 전개도를 생성하는 도구다. 현재는 키캡 클리커(`clicker`), 1구 주름 솜 키캡 클리커(`pleat_clicker`), 1옥타브 종이 미니 피아노(`piano`), 둥근 26면 고양이(`poly_cat`)를 지원한다. 치수·접합부 기하학과 디자인 프리셋 데이터를 분리해서, 새 변형(variation)은 Python 코드 없이 JSON 파일이나 번들(`manifest.json` 및 아이콘 파일)로 추가할 수 있다.

## 주요 기능

- 기본 콤팩트 클리커 규격(`16×16×13.5mm`, `13×182mm` 14칸 스프링, A4 1장)과 대형 규격(`26×26×22mm`, `16×224mm` 14칸 스프링, A4 2장)을 지원하고, 실제 배치 검증 결과에 따라 1장 또는 2장으로 자동 조판한다.
- 1구 주름 솜 키캡 클리커(`26×26mm` 키캡, 4면 독립 V자 주름 `10×2mm`, `52×52×20mm` 1조각 하우징, A4 1장)를 지원하고, 주름 다리 틈과 뚜껑 회전 간섭, 탭 겹침을 자동으로 검증한다. `--with-spring` 옵션으로 윗면 덧댐판 4장(`24×24mm`)과 지그재그 연장 띠 2개(`22×11mm`, 12칸)를 같은 한 장에 추가하고, `--wall-wing` 옵션으로 4면 벽면 고정식 상향 Λ 날개(`8.5+8.5mm`, 바닥에서 `8mm` 높이의 접힘선과 바닥까지 닿는 `8mm` 풀칠 면, 테이프 복원, 바닥 구멍 `30×30mm`)를 선택할 수 있다.
- 1옥타브 종이 미니 피아노(`22mm` 피치, 흰 건반 7개·검은 건반 5개·용골 리브 3개·트레이·앞쪽 레일·상단 헤더·단일 지그재그 스프링, A4 3장)의 힌지 유격과 회전 간섭을 자동으로 검증하고 조판한다.
- 둥근 26면 고양이(`59.1×46.2×43.0mm` 가로 타원·얼굴 들림·이마→턱 테이퍼, 연결 다리 2+2개가 달린 좌우 뚜껑 2조각, 양옆 탭 없는 겉 몸통 띠 1개, 닫힌 4면체 귀 2개, 몸통 볼 옆면 앞발 그림, 곡선 말림 꼬리 1개, A4 1장, 권장 80~120g/m²)를 지원하고, 평면성·볼록성·3D와 2D 변 길이 일치·자기 교차·절단선과 접힘선 무겹침·접힌 탭 내부 포함·앞발 그림 여백을 자동으로 검증한다. `--preview` 옵션으로 외부 CDN 없는 대화형 3D 미리보기 HTML을 함께 만든다.
- 베이스 모서리 12개 완봉, 키캡 바람개비 탭, 결을 통일한 스프링(콤팩트 수직·대형 가로)을 포함하고, 키캡 4개와 스프링 띠 8개는 간격 `0` 공유 칼선으로 배치해 가위질을 줄인다.
- 자기 교차, 탭 겹침, 구멍 유격, 부품 무겹침, 스프링 압축 두께, A4 여백을 자동으로 검증한다.
- Edge headless 기반 PDF·PNG 변환과 `Samsung SL-C510W` 1:1 직인쇄(A4 세로 고정, 소프트웨어 90° 회전, 하드 마진 보정)를 지원한다.

## 실행 방법

```powershell
# 사용 가능한 클리커 스킨, 프리셋, 로컬 번들 변형 목록
python build.py clicker --list

# 기본 PoC 도안 생성 (16mm 콤팩트, A4 1장)
python build.py clicker poc_blank --pdf --png

# 공개 예시 프리셋 생성
python build.py clicker example_classic --pdf --png

# 로컬 번들 변형을 지정해 바로 인쇄 (예: presets/local/clicker/<bundle>/manifest.json)
python build.py clicker <bundle>/<variant> --print

# 여러 대상을 한 번에 PDF/PNG 생성
python build.py clicker <bundle>/orange <bundle>/teal --pdf --png

# 대형(26mm, A4 2장) 옵션으로 생성 (dist/clicker/<대상>_large에 별도 저장)
python build.py clicker example_classic --large --pdf --png
python build.py clicker <bundle>/orange --large --print

# 사용자 지정 스펙 JSON으로 생성
python build.py clicker --spec path/to/spec.json example_classic --pdf --png

# 1구 주름 솜 키캡 클리커 목록 및 도안 생성 (A4 가로 1장, dist/pleat_clicker/<대상>)
python build.py pleat_clicker --list
python build.py pleat_clicker poc_blank --pdf --png
python build.py pleat_clicker example_classic --pdf --png
python build.py pleat_clicker example_classic --with-spring --pdf --png
python build.py pleat_clicker example_classic --wall-wing --pdf --png
python build.py pleat_clicker <bundle>/<variant> --print-dry-run

# 1옥타브 종이 미니 피아노 목록 및 도안 생성 (A4 가로 3장, dist/piano/<대상>)
python build.py piano --list
python build.py piano poc_blank --pdf --png
python build.py piano example_classic --pdf --png
python build.py piano example_classic --print-dry-run

# 둥근 26면 고양이 목록 및 도안 생성 (A4 가로 1장, dist/poly_cat/<대상>)
python build.py poly_cat --list
python build.py poly_cat poc_blank --pdf --png
python build.py poly_cat example_classic --pdf --png --preview
python build.py poly_cat example_classic --print-dry-run
```

개발 환경(`uv`, Node.js/`npx`, Git Bash `make` 필요)에서는 Git Bash에서 포매팅과 검사를 실행한다.

```bash
make format   # Prettier + ruff check --fix + ruff format + pyright + pytest + anti-claudeism
make test     # 수정 없이 ruff check + ruff format --check + pyright + pytest
```

## 색상 manifest와 아이콘 번들 추가 방법

변형마다 Python 코드를 쓰지 않고 `presets/local/clicker/<bundle>/`(Git 제외) 또는 `presets/clicker/<bundle>/`(공개 가능) 아래에 `manifest.json`과 아이콘 파일을 배치한다.

```json
{
  "bundle": "mybundle",
  "defaults": {
    "style": { "show_guides_on_art": false, "bleed_mm": 1.0 },
    "spring": {
      "A": { "type": "solid", "color": "#9b44b5" },
      "B": { "type": "solid", "color": "#ab57c4" }
    }
  },
  "variants": {
    "orange": {
      "title": "Orange 4-Key",
      "base": { "top": { "type": "solid", "color": "#e87e29" } },
      "keycaps": [
        {
          "top": {
            "type": "icon",
            "bg_color": "#ffffff",
            "path": "icons/badge.svg",
            "tokens": { "color": "#e87e29" }
          },
          "wall": { "type": "solid", "color": "#cf691b" }
        }
      ]
    }
  }
}
```

- 지원 `type`: `solid`, `shaded`, `brick`, `circle_letter`, `icon`, `image`
- 아이콘 파일은 `.svg`(`{{token}}` 색상 치환 지원) 외에도 PNG, JPG, GIF처럼 `mimetypes`와 Edge가 지원하는 래스터 형식을 쓸 수 있다.
- 주의: `presets/local/`은 Git에 추적되지 않으므로 `git clean -fdx`를 실행하면 삭제된다. 별도로 백업한다.
- 기존 `presets/clicker/example_classic.json`처럼 단일 `.json` 프리셋도 계속 지원한다.
- 피아노, 1구 주름 키캡, 둥근 26면 고양이 프리셋 및 로컬 번들은 각각 `presets/piano/`·`presets/local/piano/`, `presets/pleat_clicker/`·`presets/local/pleat_clicker/`, `presets/poly_cat/`·`presets/local/poly_cat/` 아래에 같은 형식으로 배치한다.

## 인쇄 주의사항

- `build.py clicker --print`는 드라이버 회전 버그를 피하려고 A4 세로 고정, 소프트웨어 90° 회전, 하드 마진 보정으로 1:1 출력한다.
- 출력 후 도안의 **가로·세로 `50mm` 축척 확인 자**를 실제 자로 재서 일치하는지 확인한다.
